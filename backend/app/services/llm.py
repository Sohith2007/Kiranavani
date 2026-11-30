"""Optional structured-output LLM adapter.

The provider is a configuration value. The contract is identical everywhere:
the model returns intent + entities as JSON, and the backend still resolves
products, prices, stock and arithmetic. If the call fails, the deterministic
interpreter takes over for that turn.
"""

from __future__ import annotations

import json
import logging

import httpx
from pydantic import BaseModel, Field, ValidationError

from ..config import settings
from ..money import MoneyError, rupees_to_paise
from ..text import normalize
from .interpreter import Command, ItemCommand, PaymentCommand, interpret
from .matching import CustomerRef, ProductRef

logger = logging.getLogger(__name__)

INTENTS = [
    "add_items", "update_quantity", "remove_item", "set_customer", "set_payment",
    "checkout", "confirm", "cancel", "cancel_draft", "query_balance", "query_stock",
    "query_today", "query_low_stock", "query_history", "query_price", "record_payment",
    "change_price", "receive_stock", "adjust_stock", "help", "unknown",
]


class LLMItem(BaseModel):
    product: str = ""
    quantity: float | None = None
    unit: str | None = None


class LLMPayment(BaseModel):
    amount_rupees: float | None = None
    method: str | None = None
    full_credit: bool = False
    full_payment: bool = False


class LLMCommand(BaseModel):
    intent: str = "unknown"
    language: str | None = None
    customer: str | None = None
    items: list[LLMItem] = Field(default_factory=list)
    payment: LLMPayment | None = None
    product: str | None = None
    quantity: float | None = None
    unit: str | None = None
    price_rupees: float | None = None
    amount_rupees: float | None = None
    method: str | None = None
    confidence: float = 0.5


SYSTEM_PROMPT = """You are the command interpreter for KiranaVani, a voice billing app for Indian kirana shops.
The shopkeeper speaks Hindi, Telugu or English, often mixing English brand names.

Return ONE JSON object and nothing else. Extract intent and entities only.
Never calculate totals, never invent a product, never change stock. The backend
does pricing, stock checks and database writes.

Intent definitions:
- add_items: add one or more products to the current bill. items[] required.
- update_quantity: change the quantity of an item already on the bill.
- remove_item: remove an item from the bill.
- set_customer: set whose bill this is.
- set_payment: record how a bill is being paid (cash/UPI/credit) before checkout.
- checkout: finish the bill / ask for the total.
- confirm / cancel: confirm or cancel a pending proposal. "cancel_draft" cancels the whole bill.
- query_balance / query_history: a customer's khata balance or transactions.
- query_stock / query_price: stock or price of a product.
- query_today / query_low_stock: daily sales/collections, or low stock list.
- record_payment: money received from a customer against old khata credit.
- change_price / receive_stock / adjust_stock: catalogue or stock changes.
- help / unknown.

Entity rules:
- Use the product phrase the shopkeeper actually said, not a guessed SKU.
- quantity is a number in the stated unit. Units: kg, g, litre, ml, packet, piece, dozen.
- "do kilo" -> quantity 2, unit "kg". "ek Fortune oil" -> quantity 1, unit "packet".
- amount_rupees / price_rupees are in rupees, not paise.
- "udhaar"/"credit" -> payment.full_credit true.
- "poora cash" -> payment.method "cash", full_payment true.
- A bare "cash"/"UPI" on a bill means full payment by that method.
- If a customer is named, put the spoken name in customer.
- If the user corrects a quantity of an item already on the bill, use update_quantity.
- If the utterance is a question, prefer the query intent.
- Confidence is 0..1. Use unknown when the request is not a shop operation.

JSON shape:
{
  "intent": "add_items",
  "language": "hi|te|en",
  "customer": "Ramesh" | null,
  "items": [{"product": "chawal", "quantity": 2, "unit": "kg"}],
  "payment": {"amount_rupees": 200, "method": "cash", "full_credit": false, "full_payment": false} | null,
  "product": null,
  "quantity": null,
  "unit": null,
  "price_rupees": null,
  "amount_rupees": null,
  "method": null,
  "confidence": 0.9
}
"""


def _catalogue_block(products: list[ProductRef]) -> str:
    lines = []
    for ref in products[:60]:
        aliases = ", ".join(ref.aliases[:8])
        lines.append(
            f"- {ref.name} | aliases: {aliases} | sold by: {ref.unit_label}"
            + (f" | pack: {ref.pack_label}" if ref.pack_label else "")
        )
    return "\n".join(lines)


def _customers_block(customers: list[CustomerRef]) -> str:
    lines = []
    for ref in customers[:40]:
        detail = f" | {ref.detail}" if ref.detail else ""
        lines.append(f"- {ref.name}{detail} | aliases: {', '.join(ref.aliases[:5])}")
    return "\n".join(lines)


def _draft_block(draft_items: list[dict] | None, draft_total: int | None) -> str:
    if not draft_items:
        return "No open bill."
    lines = [
        f"- {item.get('qty_label') or item.get('qty')} {item.get('name')} at ₹{item.get('unit_price_paise', 0) / 100:.2f}"
        for item in draft_items
    ]
    total = f" Total ₹{draft_total / 100:.2f}." if draft_total is not None else ""
    return "\n".join(lines) + total


def _call_llm(messages: list[dict], *, repair: str | None = None) -> dict | None:
    url = settings.llm_base_url.rstrip("/") + "/chat/completions"
    payload: dict = {
        "model": settings.llm_model,
        "messages": messages,
        "temperature": settings.llm_temperature,
        "max_tokens": 700,
        "response_format": {"type": "json_object"},
    }
    if repair:
        payload["messages"] = messages + [
            {"role": "user", "content": f"Your previous reply was invalid: {repair}. Return only corrected JSON."}
        ]
    headers = {
        "Authorization": f"Bearer {settings.llm_api_key}",
        "Content-Type": "application/json",
    }
    try:
        with httpx.Client(timeout=settings.llm_timeout_seconds) as client:
            response = client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
        content = data["choices"][0]["message"]["content"]
        if isinstance(content, list):
            content = "".join(part.get("text", "") for part in content)
        return json.loads(content)
    except Exception as exc:  # network, auth, quota, malformed JSON
        logger.warning("LLM interpretation failed: %s", exc)
        return None


def llm_interpret(
    text: str,
    *,
    language: str,
    state: str,
    products: list[ProductRef],
    customers: list[CustomerRef],
    draft_items: list[dict] | None = None,
    draft_total: int | None = None,
) -> Command | None:
    if not settings.llm_configured:
        return None
    user_prompt = (
        f"Shop language preference: {language}. Conversation state: {state}.\n"
        f"Current bill:\n{_draft_block(draft_items, draft_total)}\n\n"
        f"Catalogue:\n{_catalogue_block(products)}\n\n"
        f"Customers:\n{_customers_block(customers)}\n\n"
        f"Shopkeeper said: {text!r}\n"
        "Return the JSON command."
    )
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]
    raw = _call_llm(messages)
    if raw is None:
        return None
    try:
        parsed = LLMCommand.model_validate(raw)
    except ValidationError as exc:
        raw = _call_llm(messages, repair=str(exc)[:500])
        if raw is None:
            return None
        try:
            parsed = LLMCommand.model_validate(raw)
        except ValidationError:
            logger.warning("LLM returned an invalid command after retry")
            return None

    intent = parsed.intent if parsed.intent in INTENTS else "unknown"
    payment = None
    if parsed.payment is not None:
        try:
            amount = (
                rupees_to_paise(parsed.payment.amount_rupees)
                if parsed.payment.amount_rupees is not None
                else None
            )
        except MoneyError:
            amount = None
        method = parsed.payment.method if parsed.payment.method in {"cash", "upi"} else None
        payment = PaymentCommand(
            amount_paise=amount,
            method=method,
            full_credit=bool(parsed.payment.full_credit),
            full_payment=bool(parsed.payment.full_payment),
        )
    try:
        price_paise = rupees_to_paise(parsed.price_rupees) if parsed.price_rupees is not None else None
        amount_paise = rupees_to_paise(parsed.amount_rupees) if parsed.amount_rupees is not None else None
    except MoneyError:
        price_paise = None
        amount_paise = None

    return Command(
        intent=intent,  # type: ignore[arg-type]
        language=parsed.language if parsed.language in {"hi", "te", "en"} else language,
        customer_query=normalize(parsed.customer) if parsed.customer else None,
        items=[
            ItemCommand(
                product_query=item.product,
                quantity=item.quantity,
                unit=item.unit,
            )
            for item in parsed.items
            if item.product
        ],
        payment=payment,
        product_query=parsed.product,
        quantity=parsed.quantity,
        unit=parsed.unit,
        price_paise=price_paise,
        amount_paise=amount_paise,
        method=parsed.method if parsed.method in {"cash", "upi"} else None,
        confidence=max(0.0, min(1.0, parsed.confidence)),
        source="llm",
        raw_text=text,
    )


def interpret_with_provider(
    text: str,
    *,
    language: str,
    state: str,
    products: list[ProductRef],
    customers: list[CustomerRef],
    draft_items: list[dict] | None = None,
    draft_total: int | None = None,
) -> Command:
    if settings.llm_configured:
        command = llm_interpret(
            text,
            language=language,
            state=state,
            products=products,
            customers=customers,
            draft_items=draft_items,
            draft_total=draft_total,
        )
        if command is not None:
            return command
    return interpret(
        text,
        language=language,
        state=state,
        draft_product_ids={item["product_id"] for item in draft_items or [] if item.get("product_id")},
        products=products,
        customers=customers,
    )
