"""Conversation orchestration: interpret -> validate -> propose -> confirm."""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    Conversation,
    ConversationState,
    Customer,
    DraftBill,
    DraftItem,
    Product,
    Proposal,
    utcnow,
)
from ..money import (
    QTY_SCALE,
    format_inr,
    format_qty,
    line_total_paise,
    qty_label,
)
from ..text import normalize
from . import replies
from .catalog import (
    draft_snapshot,
    draft_subtotal,
    get_or_create_draft,
    get_pending_proposal,
    load_customer_refs,
    load_product_refs,
    proposal_snapshot,
    resolve_customer,
    resolve_product,
    upsert_draft_item,
)
from .interpreter import Command, PaymentCommand, interpret
from .ledger import customer_balance, format_ledger_line, ledger_entries
from .llm import interpret_with_provider
from .matching import (
    CustomerRef,
    ProductRef,
    customer_mentions,
    product_mentions,
    search_customers,
    search_products,
)
from .proposals import (
    InvalidProposal,
    PaymentExceedsBalance,
    ProposalError,
    StockShortage,
    cancel_proposal,
    confirm_proposal,
    create_payment_proposal,
    create_price_proposal,
    create_sale_proposal,
    create_stock_proposal,
    invalidate_pending,
)
from .reports import today_report


def create_conversation(db: Session, session_id: str, language: str = "hi") -> Conversation:
    conversation = Conversation(
        id=str(uuid.uuid4()),
        session_id=session_id or "anonymous",
        language=language if language in {"hi", "te", "en"} else "hi",
        state=ConversationState.IDLE,
        last_reply=replies.greeting(language if language in {"hi", "te", "en"} else "hi"),
    )
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


def conversation_snapshot(db: Session, conversation: Conversation) -> dict:
    draft = db.get(DraftBill, conversation.draft_id) if conversation.draft_id else None
    proposal = (
        db.get(Proposal, conversation.pending_proposal_id)
        if conversation.pending_proposal_id
        else None
    )
    clarification = _load_clarification(conversation)
    public_clarification = None
    if clarification:
        public_clarification = {
            "kind": clarification.get("kind"),
            "query": clarification.get("query"),
            "options": clarification.get("options", []),
        }
    return {
        "id": conversation.id,
        "session_id": conversation.session_id,
        "language": conversation.language,
        "state": conversation.state,
        "last_reply": conversation.last_reply,
        "draft": draft_snapshot(draft, proposal),
        "proposal": proposal_snapshot(proposal),
        "clarification": public_clarification,
        "updated_at": (conversation.updated_at or utcnow()).isoformat() + "Z",
    }


def _load_clarification(conversation: Conversation) -> dict | None:
    if not conversation.pending_clarification_json:
        return None
    try:
        return json.loads(conversation.pending_clarification_json)
    except json.JSONDecodeError:  # pragma: no cover - defensive
        return None


def _save_clarification(conversation: Conversation, payload: dict) -> None:
    conversation.pending_clarification_json = json.dumps(payload)
    conversation.state = ConversationState.CLARIFICATION


def _clear_clarification(conversation: Conversation) -> None:
    conversation.pending_clarification_json = None


def _reply(
    db: Session,
    conversation: Conversation,
    text: str,
    *,
    state: str | None = None,
    intent: str = "unknown",
    committed: dict | None = None,
    source: str = "rules",
) -> dict:
    conversation.last_reply = text
    if state:
        conversation.state = state
    conversation.updated_at = utcnow()
    db.commit()
    draft = db.get(DraftBill, conversation.draft_id) if conversation.draft_id else None
    proposal = (
        db.get(Proposal, conversation.pending_proposal_id)
        if conversation.pending_proposal_id
        else None
    )
    clarification = _load_clarification(conversation)
    return {
        "reply_text": text,
        "intent": intent,
        "interpreter": source,
        "state": conversation.state,
        "draft": draft_snapshot(draft, proposal),
        "proposal": proposal_snapshot(proposal),
        "clarification": (
            {
                "kind": clarification.get("kind"),
                "query": clarification.get("query"),
                "options": clarification.get("options", []),
            }
            if clarification
            else None
        ),
        "committed": committed,
    }


def _product_options(ids: list[int], db: Session) -> list[dict]:
    options = []
    for product_id in ids:
        product = db.get(Product, product_id)
        if product is None:
            continue
        options.append(
            {
                "id": product.id,
                "name": product.name,
                "label": f"{product.name}" + (f" ({product.pack_label})" if product.pack_label and product.pack_label.lower() not in product.name.lower() else ""),
                "detail": format_inr(product.price_paise),
            }
        )
    return options


def _customer_options(ids: list[int], db: Session) -> list[dict]:
    options = []
    for customer_id in ids:
        customer = db.get(Customer, customer_id)
        if customer is None:
            continue
        options.append(
            {
                "id": customer.id,
                "name": customer.name,
                "label": customer.name,
                "detail": customer.detail or "",
            }
        )
    return options


def _product_ref(db: Session, product_id: int) -> ProductRef | None:
    product = db.get(Product, product_id)
    if product is None:
        return None
    return next((ref for ref in load_product_refs(db) if ref.id == product_id), None)


def _customer_ref(db: Session, customer_id: int) -> CustomerRef | None:
    return next((ref for ref in load_customer_refs(db) if ref.id == customer_id), None)


def _resolve_product_or_clarify(
    db: Session,
    conversation: Conversation,
    command: Command,
    item_index: int,
    query: str,
    qty,
    unit,
    language: str,
) -> tuple[ProductRef | None, int | None, dict | None]:
    resolution = resolve_product(db, query, qty, unit)
    if resolution.status == "ambiguous":
        ids = [ref.id for ref in resolution.candidates]
        options = _product_options(ids, db)
        text = replies.clarify_product(query, [opt["label"] for opt in options], language)
        _save_clarification(
            conversation,
            {
                "kind": "product",
                "query": query,
                "candidate_ids": ids,
                "options": options,
                "command": command.model_dump(mode="json"),
                "item_index": item_index,
            },
        )
        return None, None, {"reply": text, "intent": "clarification", "state": ConversationState.CLARIFICATION}
    if resolution.status == "not_found":
        return None, None, {
            "reply": replies.item_not_found(query, language),
            "intent": command.intent,
            "state": ConversationState.DRAFT_EDITING if conversation.draft_id else conversation.state,
        }
    if resolution.status == "unit_mismatch":
        names = [ref.display_name() for ref in resolution.candidates[:4]]
        text = replies.clarify_product(query, names, language)
        ids = [ref.id for ref in resolution.candidates[:4]]
        _save_clarification(
            conversation,
            {
                "kind": "product",
                "query": query,
                "candidate_ids": ids,
                "options": _product_options(ids, db),
                "command": command.model_dump(mode="json"),
                "item_index": item_index,
            },
        )
        return None, None, {"reply": text, "intent": "clarification", "state": ConversationState.CLARIFICATION}
    return resolution.product, resolution.qty_milli, None


def _resolve_customer_or_clarify(
    db: Session,
    conversation: Conversation,
    command: Command,
    query: str,
    language: str,
    *,
    extra: dict | None = None,
) -> tuple[Customer | None, dict | None]:
    status, customer, candidates = resolve_customer(db, query)
    if status == "ok":
        return customer, None
    if status == "ambiguous":
        ids = [ref.id for ref in candidates]
        options = _customer_options(ids, db)
        payload = {
            "kind": "customer",
            "query": query,
            "candidate_ids": ids,
            "options": options,
            "command": command.model_dump(mode="json"),
        }
        if extra:
            payload.update(extra)
        _save_clarification(conversation, payload)
        return None, {
            "reply": replies.clarify_customer(query, [opt["label"] for opt in options], language),
            "intent": "clarification",
            "state": ConversationState.CLARIFICATION,
        }
    return None, {
        "reply": replies.customer_not_found(query, language),
        "intent": command.intent,
        "state": ConversationState.DRAFT_EDITING if conversation.draft_id else conversation.state,
    }


def _draft_item_for_query(db: Session, draft: DraftBill, query: str) -> tuple[DraftItem | None, list[ProductRef], bool]:
    """Resolve a query against the current bill. Returns (item, candidates, ambiguous)."""
    refs = [ref for ref in load_product_refs(db) if any(item.product_id == ref.id for item in draft.items)]
    matches = search_products(query, refs)
    if not matches:
        return None, [], False
    matching_items = [item for item in draft.items if item.product_id in {ref.id for ref in matches}]
    if len(matching_items) == 1:
        return matching_items[0], [ref for ref in refs if ref.id == matching_items[0].product_id], False
    return None, [ref for ref in refs if ref.id in {item.product_id for item in matching_items}], True


# ---------------------------------------------------------------------------
# Apply a command
# ---------------------------------------------------------------------------


def apply_command(
    db: Session,
    conversation: Conversation,
    command: Command,
    language: str | None = None,
) -> dict:
    lang = language or conversation.language
    intent = command.intent
    draft = db.get(DraftBill, conversation.draft_id) if conversation.draft_id else None

    if intent == "confirm":
        proposal = get_pending_proposal(db, conversation)
        if proposal is None:
            return _reply(db, conversation, replies.no_pending(lang), intent=intent)
        try:
            result = confirm_proposal(
                db,
                proposal.id,
                version=proposal.version,
                idempotency_key=f"voice:{conversation.id}:{proposal.id}:{proposal.version}",
            )
            db.expire_all()
            conversation = db.get(Conversation, conversation.id)
            return _reply(
                db,
                conversation,
                result.get("message", replies.no_pending(lang)),
                state=conversation.state,
                intent=intent,
                committed=result,
            )
        except StockShortage as exc:
            invalidate_pending(db, conversation, draft)
            db.commit()
            return _reply(
                db,
                conversation,
                exc.message,
                state=ConversationState.DRAFT_EDITING,
                intent=intent,
            )
        except PaymentExceedsBalance as exc:
            invalidate_pending(db, conversation, draft)
            db.commit()
            return _reply(
                db,
                conversation,
                exc.message,
                state=ConversationState.DRAFT_EDITING,
                intent=intent,
            )
        except ProposalError as exc:
            db.rollback()
            conversation = db.get(Conversation, conversation.id)
            draft = db.get(DraftBill, conversation.draft_id) if conversation.draft_id else None
            invalidate_pending(db, conversation, draft)
            db.commit()
            return _reply(
                db,
                conversation,
                exc.message,
                state=ConversationState.DRAFT_EDITING if draft is not None and draft.status == "open" else ConversationState.IDLE,
                intent=intent,
            )

    if intent == "cancel":
        proposal = get_pending_proposal(db, conversation)
        if proposal is not None:
            cancel_proposal(db, proposal.id)
            db.expire_all()
            conversation = db.get(Conversation, conversation.id)
            return _reply(
                db,
                conversation,
                replies.cancelled(lang),
                state=conversation.state,
                intent=intent,
            )
        if draft is not None and draft.status != "committed":
            return _cancel_draft(db, conversation, lang, intent)
        return _reply(db, conversation, replies.nothing_to_cancel(lang), intent=intent)

    if intent == "cancel_draft":
        return _cancel_draft(db, conversation, lang, intent)

    if intent == "add_items":
        return _apply_add_items(db, conversation, command, lang)

    if intent == "update_quantity":
        return _apply_update_quantity(db, conversation, command, lang)

    if intent == "remove_item":
        return _apply_remove_item(db, conversation, command, lang)

    if intent == "set_customer":
        if not command.customer_query:
            return _reply(db, conversation, replies.ask_customer(lang), intent=intent)
        customer, error = _resolve_customer_or_clarify(
            db, conversation, command, command.customer_query, lang
        )
        if error:
            return _reply(db, conversation, error["reply"], state=error["state"], intent=intent)
        draft = get_or_create_draft(db, conversation)
        if draft.customer_id != customer.id:
            draft.customer_id = customer.id
            draft.version += 1
            invalidate_pending(db, conversation, draft)
        return _reply(
            db,
            conversation,
            replies.customer_set(customer.name, lang),
            state=ConversationState.DRAFT_EDITING,
            intent=intent,
        )

    if intent == "set_payment":
        return _apply_payment(db, conversation, command, lang)

    if intent == "checkout":
        if draft is None or not draft.items:
            return _reply(db, conversation, replies.empty_bill(lang), intent=intent)
        if draft.paid_paise is not None and draft.payment_method:
            return _build_sale_proposal(
                db,
                conversation,
                draft,
                draft.paid_paise,
                draft.payment_method,
                lang,
                intent,
            )
        if draft.customer_id is None:
            _save_clarification(
                conversation,
                {"kind": "sale_customer", "query": "", "options": [], "amount_paise": None, "method": None},
            )
            return _reply(db, conversation, replies.ask_customer(lang), state=ConversationState.CLARIFICATION, intent=intent)
        return _reply(
            db,
            conversation,
            replies.ask_payment(draft_subtotal(draft), lang),
            state=ConversationState.DRAFT_EDITING,
            intent=intent,
        )

    if intent == "record_payment":
        return _apply_record_payment(db, conversation, command, lang)

    if intent == "change_price":
        return _apply_change_price(db, conversation, command, lang)

    if intent == "receive_stock":
        return _apply_stock(db, conversation, command, lang, adjust=False)

    if intent == "adjust_stock":
        return _apply_stock(db, conversation, command, lang, adjust=True)

    if intent == "query_balance":
        return _apply_query_balance(db, conversation, command, lang, history=False)

    if intent == "query_history":
        return _apply_query_balance(db, conversation, command, lang, history=True)

    if intent == "query_price":
        return _apply_query_price(db, conversation, command, lang)

    if intent == "query_stock":
        return _apply_query_stock(db, conversation, command, lang)

    if intent == "query_low_stock":
        low = today_report(db)["low_stock"]
        if not low:
            return _reply(db, conversation, replies.no_low_stock(lang), intent=intent)
        parts = [f"{item['name']} — {item['stock_label']}" for item in low]
        return _reply(db, conversation, replies.low_stock(parts, lang), intent=intent)

    if intent == "query_today":
        report = today_report(db)
        return _reply(
            db,
            conversation,
            replies.today_summary(
                report["sales_paise"],
                report["sales_count"],
                report["collections_paise"],
                report["outstanding_paise"],
                lang,
            ),
            intent=intent,
        )

    if intent == "help":
        return _reply(db, conversation, replies.help_text(lang), intent=intent)

    if intent == "unknown":
        return _reply(db, conversation, replies.not_understood(lang), intent=intent)

    return _reply(db, conversation, replies.not_understood(lang), intent=intent)


def _cancel_draft(db: Session, conversation: Conversation, lang: str, intent: str) -> dict:
    draft = db.get(DraftBill, conversation.draft_id) if conversation.draft_id else None
    if draft is None:
        return _reply(db, conversation, replies.nothing_to_cancel(lang), intent=intent)
    if draft.status == "committed":
        return _reply(db, conversation, replies.nothing_to_cancel(lang), intent=intent)
    invalidate_pending(db, conversation, draft)
    draft.status = "cancelled"
    conversation.draft_id = None
    conversation.state = ConversationState.IDLE
    conversation.pending_proposal_id = None
    _clear_clarification(conversation)
    return _reply(db, conversation, replies.draft_cancelled(lang), state=ConversationState.IDLE, intent=intent)


def _apply_add_items(db: Session, conversation: Conversation, command: Command, lang: str) -> dict:
    if not command.items:
        return _reply(db, conversation, replies.ask_product(lang), intent=command.intent)
    draft = db.get(DraftBill, conversation.draft_id) if conversation.draft_id else None

    customer = None
    if command.customer_query:
        customer, error = _resolve_customer_or_clarify(
            db, conversation, command, command.customer_query, lang
        )
        if error:
            return _reply(db, conversation, error["reply"], state=error["state"], intent=command.intent)

    resolved: list[tuple[ProductRef, int, str, str]] = []
    for index, item in enumerate(command.items):
        product, qty_milli, error = _resolve_product_or_clarify(
            db,
            conversation,
            command,
            index,
            item.product_query,
            item.quantity,
            item.unit,
            lang,
        )
        if error:
            return _reply(
                db,
                conversation,
                error["reply"],
                state=error["state"],
                intent=command.intent,
            )
        assert product is not None and qty_milli is not None
        existing = next(
            (draft_item for draft_item in (draft.items if draft else []) if draft_item.product_id == product.id),
            None,
        )
        needed = qty_milli + (existing.qty_milli if existing else 0)
        if needed > product.stock_milli:
            return _reply(
                db,
                conversation,
                replies.stock_short(
                    product.display_name(),
                    qty_label(needed, product.unit_label),
                    qty_label(product.stock_milli, product.unit_label),
                    lang,
                ),
                state=ConversationState.DRAFT_EDITING if draft else conversation.state,
                intent=command.intent,
            )
        resolved.append((product, qty_milli, product.unit_label, item.product_query))

    draft = get_or_create_draft(db, conversation)
    if customer is not None and draft.customer_id != customer.id:
        draft.customer_id = customer.id
    for product, qty_milli, _unit, _query in resolved:
        upsert_draft_item(db, draft, product, qty_milli, mode="add")
    draft.version += 1
    draft.status = "open"
    invalidate_pending(db, conversation, draft)
    db.flush()

    total = draft_subtotal(draft)
    parts = [
        f"{qty_label(qty_milli, unit)} {product.display_name()} — {format_inr(line_total_paise(product.price_paise, qty_milli))}"
        for product, qty_milli, unit, _query in resolved
    ]
    customer_name = draft.customer.name if draft.customer else None
    return _reply(
        db,
        conversation,
        replies.added(parts, total, customer_name, lang),
        state=ConversationState.DRAFT_EDITING,
        intent=command.intent,
    )


def _apply_update_quantity(db: Session, conversation: Conversation, command: Command, lang: str) -> dict:
    draft = db.get(DraftBill, conversation.draft_id) if conversation.draft_id else None
    if draft is None or not draft.items:
        return _reply(db, conversation, replies.no_draft(lang), intent=command.intent)
    item_cmd = command.items[0] if command.items else None
    query = item_cmd.product_query if item_cmd else (command.product_query or "")
    qty = item_cmd.quantity if item_cmd else command.quantity
    unit = item_cmd.unit if item_cmd else command.unit
    if not query:
        return _reply(db, conversation, replies.ask_product(lang), intent=command.intent)
    item, candidates, ambiguous = _draft_item_for_query(db, draft, query)
    if ambiguous:
        ids = [ref.id for ref in candidates]
        options = _product_options(ids, db)
        _save_clarification(
            conversation,
            {
                "kind": "draft_product",
                "query": query,
                "candidate_ids": ids,
                "options": options,
                "command": command.model_dump(mode="json"),
                "purpose": "update_quantity",
            },
        )
        return _reply(
            db,
            conversation,
            replies.clarify_product(query, [opt["label"] for opt in options], lang),
            state=ConversationState.CLARIFICATION,
            intent=command.intent,
        )
    if item is None:
        return _reply(db, conversation, replies.item_not_in_bill(query, lang), intent=command.intent)
    if qty is None:
        return _reply(db, conversation, replies.ask_quantity(item.name_snapshot, lang), intent=command.intent)

    product = db.get(Product, item.product_id)
    product_ref = next((ref for ref in load_product_refs(db) if ref.id == item.product_id), None)
    if product_ref is None or product is None:
        return _reply(db, conversation, replies.item_not_found(query, lang), intent=command.intent)
    resolution = resolve_product(db, product.name, qty, unit)
    if resolution.status != "ok" or resolution.product is None or resolution.product.id != product.id:
        return _reply(
            db,
            conversation,
            replies.unit_mismatch(product.name, lang),
            intent=command.intent,
        )
    if resolution.qty_milli <= 0:
        return _reply(db, conversation, replies.quantity_missing(lang), intent=command.intent)
    if resolution.qty_milli > product_ref.stock_milli:
        return _reply(
            db,
            conversation,
            replies.stock_short(
                product.name,
                qty_label(resolution.qty_milli, product_ref.unit_label),
                qty_label(product_ref.stock_milli, product_ref.unit_label),
                lang,
            ),
            intent=command.intent,
        )
    item.qty_milli = resolution.qty_milli
    item.line_total_paise = line_total_paise(item.unit_price_paise, item.qty_milli)
    draft.version += 1
    draft.status = "open"
    invalidate_pending(db, conversation, draft)
    db.flush()
    label = f"{qty_label(item.qty_milli, item.unit_label)} {item.name_snapshot}"
    return _reply(
        db,
        conversation,
        replies.updated(label, draft_subtotal(draft), lang),
        state=ConversationState.DRAFT_EDITING,
        intent=command.intent,
    )


def _apply_remove_item(db: Session, conversation: Conversation, command: Command, lang: str) -> dict:
    draft = db.get(DraftBill, conversation.draft_id) if conversation.draft_id else None
    if draft is None or not draft.items:
        return _reply(db, conversation, replies.no_draft(lang), intent=command.intent)
    queries = [item.product_query for item in command.items if item.product_query]
    if not queries and command.product_query:
        queries = [command.product_query]
    if not queries:
        return _reply(db, conversation, replies.ask_product(lang), intent=command.intent)
    removed: list[str] = []
    for query in queries:
        item, candidates, ambiguous = _draft_item_for_query(db, draft, query)
        if ambiguous:
            ids = [ref.id for ref in candidates]
            options = _product_options(ids, db)
            _save_clarification(
                conversation,
                {
                    "kind": "draft_product",
                    "query": query,
                    "candidate_ids": ids,
                    "options": options,
                    "command": command.model_dump(mode="json"),
                    "purpose": "remove_item",
                },
            )
            return _reply(
                db,
                conversation,
                replies.clarify_product(query, [opt["label"] for opt in options], lang),
                state=ConversationState.CLARIFICATION,
                intent=command.intent,
            )
        if item is None:
            continue
        removed.append(f"{qty_label(item.qty_milli, item.unit_label)} {item.name_snapshot}")
        draft.items.remove(item)
        db.delete(item)
    if not removed:
        return _reply(
            db,
            conversation,
            replies.item_not_in_bill(queries[0], lang),
            intent=command.intent,
        )
    draft.version += 1
    draft.status = "open"
    invalidate_pending(db, conversation, draft)
    db.flush()
    return _reply(
        db,
        conversation,
        replies.removed(", ".join(removed), draft_subtotal(draft), lang),
        state=ConversationState.DRAFT_EDITING,
        intent=command.intent,
    )


def _payment_split(payment: PaymentCommand, subtotal: int) -> tuple[int | None, str | None]:
    if payment.full_credit:
        return 0, None
    if payment.amount_paise is not None:
        return int(payment.amount_paise), payment.method
    if payment.full_payment or payment.method is not None:
        return subtotal, payment.method
    return None, None


def _apply_payment(db: Session, conversation: Conversation, command: Command, lang: str) -> dict:
    draft = db.get(DraftBill, conversation.draft_id) if conversation.draft_id else None
    if draft is None or not draft.items:
        return _reply(db, conversation, replies.empty_bill(lang), intent=command.intent)
    payment = command.payment or PaymentCommand()
    subtotal = draft_subtotal(draft)
    paid, method = _payment_split(payment, subtotal)
    if paid is None:
        return _reply(db, conversation, replies.ask_payment(subtotal, lang), intent=command.intent)
    if paid > subtotal:
        return _reply(
            db,
            conversation,
            replies.payment_exceeds_bill(subtotal, paid, lang),
            intent=command.intent,
        )
    if paid > 0 and method is None:
        _save_clarification(
            conversation,
            {
                "kind": "sale_payment_method",
                "query": "",
                "options": [],
                "amount_paise": paid,
                "subtotal_paise": subtotal,
            },
        )
        return _reply(
            db,
            conversation,
            replies.ask_method(lang),
            state=ConversationState.CLARIFICATION,
            intent=command.intent,
        )
    if paid < subtotal and draft.customer_id is None:
        _save_clarification(
            conversation,
            {
                "kind": "sale_customer",
                "query": "",
                "options": [],
                "amount_paise": paid,
                "method": method,
            },
        )
        return _reply(
            db,
            conversation,
            replies.ask_customer(lang),
            state=ConversationState.CLARIFICATION,
            intent=command.intent,
        )
    return _build_sale_proposal(db, conversation, draft, paid, method, lang, command.intent)


def _build_sale_proposal(
    db: Session,
    conversation: Conversation,
    draft: DraftBill,
    paid: int,
    method: str | None,
    lang: str,
    intent: str,
) -> dict:
    try:
        proposal = create_sale_proposal(
            db,
            conversation,
            draft,
            paid_paise=paid,
            method=method,
            language=lang,
        )
    except InvalidProposal as exc:
        return _reply(db, conversation, exc.message, intent=intent)
    _clear_clarification(conversation)
    return _reply(
        db,
        conversation,
        proposal.summary,
        state=ConversationState.AWAITING_CONFIRMATION,
        intent=intent,
    )


def _apply_record_payment(db: Session, conversation: Conversation, command: Command, lang: str) -> dict:
    draft = db.get(DraftBill, conversation.draft_id) if conversation.draft_id else None
    customer = None
    if command.customer_query:
        customer, error = _resolve_customer_or_clarify(
            db, conversation, command, command.customer_query, lang
        )
        if error:
            return _reply(db, conversation, error["reply"], state=error["state"], intent=command.intent)
    elif draft is not None and draft.customer_id:
        customer = db.get(Customer, draft.customer_id)
    if customer is None:
        _save_clarification(
            conversation,
            {
                "kind": "khata_customer",
                "query": "",
                "options": [],
                "amount_paise": command.amount_paise,
                "method": command.method,
            },
        )
        return _reply(
            db,
            conversation,
            replies.ask_payment_customer(lang),
            state=ConversationState.CLARIFICATION,
            intent=command.intent,
        )
    if command.amount_paise is None:
        _save_clarification(
            conversation,
            {
                "kind": "khata_amount",
                "query": "",
                "options": [],
                "customer_id": customer.id,
                "customer_name": customer.name,
                "method": command.method,
            },
        )
        return _reply(
            db,
            conversation,
            replies.payment_needs_amount(customer.name, lang),
            state=ConversationState.CLARIFICATION,
            intent=command.intent,
        )
    method = command.method
    if method is None:
        _save_clarification(
            conversation,
            {
                "kind": "khata_method",
                "query": "",
                "options": [],
                "customer_id": customer.id,
                "amount_paise": command.amount_paise,
            },
        )
        return _reply(
            db,
            conversation,
            replies.ask_method(lang),
            state=ConversationState.CLARIFICATION,
            intent=command.intent,
        )
    balance = customer_balance(db, customer.id)
    if command.amount_paise > balance:
        return _reply(
            db,
            conversation,
            replies.payment_exceeds(balance, command.amount_paise, lang),
            state=ConversationState.DRAFT_EDITING if draft else conversation.state,
            intent=command.intent,
        )
    try:
        proposal = create_payment_proposal(
            db,
            customer,
            command.amount_paise,
            method,
            conversation_id=conversation.id,
            language=lang,
        )
    except PaymentExceedsBalance as exc:
        return _reply(db, conversation, exc.message, intent=command.intent)
    _clear_clarification(conversation)
    return _reply(
        db,
        conversation,
        proposal.summary,
        state=ConversationState.AWAITING_CONFIRMATION,
        intent=command.intent,
    )


def _apply_change_price(db: Session, conversation: Conversation, command: Command, lang: str) -> dict:
    if not command.product_query:
        return _reply(db, conversation, replies.ask_product(lang), intent=command.intent)
    resolution = resolve_product(
        db, command.product_query, command.quantity or 1, command.unit
    )
    if resolution.status == "ambiguous":
        ids = [ref.id for ref in resolution.candidates]
        options = _product_options(ids, db)
        _save_clarification(
            conversation,
            {
                "kind": "product",
                "query": command.product_query,
                "candidate_ids": ids,
                "options": options,
                "command": command.model_dump(mode="json"),
                "item_index": 0,
                "purpose": "change_price",
            },
        )
        return _reply(
            db,
            conversation,
            replies.clarify_product(command.product_query, [opt["label"] for opt in options], lang),
            state=ConversationState.CLARIFICATION,
            intent=command.intent,
        )
    if resolution.status == "not_found" or resolution.product is None:
        return _reply(
            db,
            conversation,
            replies.item_not_found(command.product_query, lang),
            intent=command.intent,
        )
    if command.price_paise is None:
        return _reply(db, conversation, replies.ask_price(lang), intent=command.intent)
    product = db.get(Product, resolution.product.id)
    try:
        proposal = create_price_proposal(
            db,
            product,
            command.price_paise,
            conversation_id=conversation.id,
            language=lang,
        )
    except InvalidProposal as exc:
        return _reply(db, conversation, exc.message, intent=command.intent)
    _clear_clarification(conversation)
    return _reply(
        db,
        conversation,
        proposal.summary,
        state=ConversationState.AWAITING_CONFIRMATION,
        intent=command.intent,
    )


def _apply_stock(
    db: Session, conversation: Conversation, command: Command, lang: str, *, adjust: bool
) -> dict:
    if not command.product_query:
        return _reply(db, conversation, replies.ask_product(lang), intent=command.intent)
    resolution = resolve_product(db, command.product_query, command.quantity or 1, command.unit)
    if resolution.status == "ambiguous":
        ids = [ref.id for ref in resolution.candidates]
        options = _product_options(ids, db)
        _save_clarification(
            conversation,
            {
                "kind": "product",
                "query": command.product_query,
                "candidate_ids": ids,
                "options": options,
                "command": command.model_dump(mode="json"),
                "item_index": 0,
                "purpose": "stock",
            },
        )
        return _reply(
            db,
            conversation,
            replies.clarify_product(command.product_query, [opt["label"] for opt in options], lang),
            state=ConversationState.CLARIFICATION,
            intent=command.intent,
        )
    if resolution.status != "ok" or resolution.product is None:
        return _reply(
            db,
            conversation,
            replies.item_not_found(command.product_query, lang),
            intent=command.intent,
        )
    if resolution.qty_milli <= 0:
        return _reply(db, conversation, replies.quantity_missing(lang), intent=command.intent)
    product = db.get(Product, resolution.product.id)
    kind = "stock_adjust" if adjust else "stock_receipt"
    try:
        proposal = create_stock_proposal(
            db,
            product,
            resolution.qty_milli,
            kind,
            conversation_id=conversation.id,
            language=lang,
        )
    except InvalidProposal as exc:
        return _reply(db, conversation, exc.message, intent=command.intent)
    _clear_clarification(conversation)
    return _reply(
        db,
        conversation,
        proposal.summary,
        state=ConversationState.AWAITING_CONFIRMATION,
        intent=command.intent,
    )


def _apply_query_balance(
    db: Session, conversation: Conversation, command: Command, lang: str, *, history: bool
) -> dict:
    draft = db.get(DraftBill, conversation.draft_id) if conversation.draft_id else None
    customer = None
    if command.customer_query:
        customer, error = _resolve_customer_or_clarify(
            db, conversation, command, command.customer_query, lang
        )
        if error:
            return _reply(db, conversation, error["reply"], state=error["state"], intent=command.intent)
    elif draft is not None and draft.customer_id:
        customer = db.get(Customer, draft.customer_id)
    if customer is None:
        _save_clarification(
            conversation,
            {
                "kind": "balance_customer",
                "query": "",
                "options": [],
                "command": command.model_dump(mode="json"),
            },
        )
        return _reply(
            db,
            conversation,
            replies.ask_balance_customer(lang),
            state=ConversationState.CLARIFICATION,
            intent=command.intent,
        )
    balance = customer_balance(db, customer.id)
    if not history:
        text = replies.balance(customer.name, balance, lang) if balance else replies.zero_balance(customer.name, lang)
        return _reply(db, conversation, text, intent=command.intent)
    entries = ledger_entries(db, customer.id)
    if not entries:
        text = replies.no_history(customer.name, lang)
        return _reply(db, conversation, text, intent=command.intent)
    recent = list(reversed(entries[-3:]))
    parts = [format_ledger_line(entry, lang) for entry in recent]
    return _reply(
        db,
        conversation,
        replies.history(customer.name, balance, parts, lang),
        intent=command.intent,
    )


def _apply_query_price(db: Session, conversation: Conversation, command: Command, lang: str) -> dict:
    if not command.product_query:
        _save_clarification(
            conversation,
            {"kind": "stock_product", "query": "", "options": [], "command": command.model_dump(mode="json")},
        )
        return _reply(
            db,
            conversation,
            replies.ask_product(lang),
            state=ConversationState.CLARIFICATION,
            intent=command.intent,
        )
    resolution = resolve_product(
        db, command.product_query, command.quantity or 1, command.unit
    )
    if resolution.status == "ambiguous":
        ids = [ref.id for ref in resolution.candidates]
        options = _product_options(ids, db)
        _save_clarification(
            conversation,
            {
                "kind": "product",
                "query": command.product_query,
                "candidate_ids": ids,
                "options": options,
                "command": command.model_dump(mode="json"),
                "item_index": 0,
                "purpose": "query_price",
            },
        )
        return _reply(
            db,
            conversation,
            replies.clarify_product(command.product_query, [opt["label"] for opt in options], lang),
            state=ConversationState.CLARIFICATION,
            intent=command.intent,
        )
    if resolution.status != "ok" or resolution.product is None:
        return _reply(
            db,
            conversation,
            replies.item_not_found(command.product_query, lang),
            intent=command.intent,
        )
    ref = resolution.product
    return _reply(
        db,
        conversation,
        replies.price(ref.display_name(), ref.price_paise, lang),
        intent=command.intent,
    )


def _apply_query_stock(db: Session, conversation: Conversation, command: Command, lang: str) -> dict:
    if not command.product_query:
        _save_clarification(
            conversation,
            {"kind": "stock_product", "query": "", "options": [], "command": command.model_dump(mode="json")},
        )
        return _reply(
            db,
            conversation,
            replies.ask_product(lang),
            state=ConversationState.CLARIFICATION,
            intent=command.intent,
        )
    resolution = resolve_product(
        db, command.product_query, command.quantity or 1, command.unit
    )
    if resolution.status == "ambiguous":
        ids = [ref.id for ref in resolution.candidates]
        options = _product_options(ids, db)
        _save_clarification(
            conversation,
            {
                "kind": "product",
                "query": command.product_query,
                "candidate_ids": ids,
                "options": options,
                "command": command.model_dump(mode="json"),
                "item_index": 0,
                "purpose": "query_stock",
            },
        )
        return _reply(
            db,
            conversation,
            replies.clarify_product(command.product_query, [opt["label"] for opt in options], lang),
            state=ConversationState.CLARIFICATION,
            intent=command.intent,
        )
    if resolution.status != "ok" or resolution.product is None:
        return _reply(
            db,
            conversation,
            replies.item_not_found(command.product_query, lang),
            intent=command.intent,
        )
    ref = resolution.product
    low = ref.stock_milli <= ref.low_stock_threshold_milli
    return _reply(
        db,
        conversation,
        replies.stock(ref.display_name(), qty_label(ref.stock_milli, ref.unit_label), low, lang),
        intent=command.intent,
    )


# ---------------------------------------------------------------------------
# Clarification resolution
# ---------------------------------------------------------------------------


def _pick_candidate(text: str, candidates, kind: str):
    norm = normalize(text)
    if not norm:
        return None
    tokens_list = norm.split()
    ordinals = {
        "first": 0, "pehla": 0, "pehli": 0, "pahla": 0, "modati": 0, "modatti": 0, "1": 0, "1st": 0,
        "second": 1, "doosra": 1, "dusra": 1, "dusri": 1, "rendu": 1, "2": 1, "2nd": 1,
        "third": 2, "teesra": 2, "tisra": 2, "moodu": 2, "3": 2, "3rd": 2,
    }
    for token in tokens_list:
        if token in ordinals and ordinals[token] < len(candidates):
            return candidates[ordinals[token]]
    if kind == "product":
        matches = search_products(norm, candidates)
    else:
        matches = search_customers(norm, candidates)
    if len(matches) == 1:
        return matches[0]
    return None


def _strong_topic_switch(norm: str) -> bool:
    from .interpreter import HISTORY_WORDS, LOW_STOCK_WORDS, TODAY_WORDS, _has

    return _has(norm, TODAY_WORDS) or _has(norm, LOW_STOCK_WORDS) or _has(norm, HISTORY_WORDS)


def _resolve_clarification(
    db: Session, conversation: Conversation, pending: dict, text: str, lang: str
) -> dict | None:
    kind = pending.get("kind")
    norm = normalize(text)
    if norm in {"cancel", "radd", "nahi", "nahin", "वद्दु", "रद्द", "నహి", "వద్దు", "कैंसिल"}:
        _clear_clarification(conversation)
        conversation.state = ConversationState.DRAFT_EDITING if conversation.draft_id else ConversationState.IDLE
        return _reply(db, conversation, replies.cancelled(lang), state=conversation.state, intent="cancel")

    # A clear new request should not be swallowed by an old clarification.
    from .interpreter import parse_amount_paise

    if _strong_topic_switch(norm) and kind not in {"sale_customer", "balance_customer"}:
        _clear_clarification(conversation)
        return None
    if kind in {"product", "draft_product", "stock_product"}:
        if customer_mentions(norm, load_customer_refs(db)) and _strong_topic_switch(norm):
            _clear_clarification(conversation)
            return None
    elif kind in {"khata_amount", "khata_method", "sale_payment_method"}:
        new_products = product_mentions(norm, load_product_refs(db))
        new_amount = parse_amount_paise(text)
        new_customers = [
            ref
            for mention in customer_mentions(norm, load_customer_refs(db))
            for ref in mention.refs
        ]
        pending_customer = pending.get("customer_id")
        different_customer = bool(new_customers) and all(
            ref.id != pending_customer for ref in new_customers
        )
        if new_products or (different_customer and new_amount is not None):
            _clear_clarification(conversation)
            return None

    if kind in {"product", "draft_product", "stock_product"}:
        ids = pending.get("candidate_ids", [])
        candidates = [ref for ref in load_product_refs(db) if ref.id in ids]
        pick = _pick_candidate(text, candidates, "product")
        if pick is None:
            options = _product_options(ids, db)
            _save_clarification(conversation, pending)
            return _reply(
                db,
                conversation,
                replies.clarify_product(pending.get("query", ""), [opt["label"] for opt in options], lang),
                state=ConversationState.CLARIFICATION,
                intent="clarification",
            )
        command = Command.model_validate(pending["command"])
        purpose = pending.get("purpose")
        if kind == "product":
            index = pending.get("item_index", 0)
            if index < len(command.items):
                command.items[index].product_query = pick.name
            else:
                command.product_query = pick.name
        elif kind == "draft_product":
            command.items[0].product_query = pick.name
        else:
            command.product_query = pick.name
        _clear_clarification(conversation)
        return apply_command(db, conversation, command, lang)

    if kind in {"customer", "sale_customer", "balance_customer", "khata_customer"}:
        ids = pending.get("candidate_ids", [])
        if ids:
            candidates = [ref for ref in load_customer_refs(db) if ref.id in ids]
            pick = _pick_candidate(text, candidates, "customer")
            if pick is None:
                options = _customer_options(ids, db)
                _save_clarification(conversation, pending)
                return _reply(
                    db,
                    conversation,
                    replies.clarify_customer(
                        pending.get("query", ""), [opt["label"] for opt in options], lang
                    ),
                    state=ConversationState.CLARIFICATION,
                    intent="clarification",
                )
        else:
            matches = search_customers(norm, load_customer_refs(db))
            if len(matches) == 1:
                pick = matches[0]
            elif len(matches) > 1:
                new_ids = [ref.id for ref in matches]
                options = _customer_options(new_ids, db)
                pending = dict(pending)
                pending["candidate_ids"] = new_ids
                pending["options"] = options
                pending["query"] = text
                _save_clarification(conversation, pending)
                return _reply(
                    db,
                    conversation,
                    replies.clarify_customer(text, [opt["label"] for opt in options], lang),
                    state=ConversationState.CLARIFICATION,
                    intent="clarification",
                )
            else:
                _save_clarification(conversation, pending)
                return _reply(
                    db,
                    conversation,
                    replies.customer_not_found(text, lang),
                    state=ConversationState.CLARIFICATION,
                    intent="clarification",
                )
        if kind == "customer":
            command = Command.model_validate(pending["command"])
            command.customer_query = pick.name
            _clear_clarification(conversation)
            return apply_command(db, conversation, command, lang)
        if kind == "balance_customer":
            command = Command.model_validate(pending["command"])
            command.customer_query = pick.name
            _clear_clarification(conversation)
            return apply_command(db, conversation, command, lang)
        if kind == "khata_customer":
            customer = db.get(Customer, pick.id)
            amount = pending.get("amount_paise")
            method = pending.get("method")
            _clear_clarification(conversation)
            if amount is None:
                _save_clarification(
                    conversation,
                    {
                        "kind": "khata_amount",
                        "query": "",
                        "options": [],
                        "customer_id": customer.id,
                        "customer_name": customer.name,
                        "method": method,
                    },
                )
                return _reply(
                    db,
                    conversation,
                    replies.payment_needs_amount(customer.name, lang),
                    state=ConversationState.CLARIFICATION,
                    intent="record_payment",
                )
            return _create_khata_payment(db, conversation, customer, amount, method, lang)
        # sale_customer: attach customer to the draft and rebuild the proposal.
        draft = db.get(DraftBill, conversation.draft_id) if conversation.draft_id else None
        if draft is None:
            _clear_clarification(conversation)
            return _reply(db, conversation, replies.no_draft(lang), intent="clarification")
        draft.customer_id = pick.id
        amount = pending.get("amount_paise")
        method = pending.get("method")
        _clear_clarification(conversation)
        if amount is None:
            return _reply(
                db,
                conversation,
                replies.ask_payment(draft_subtotal(draft), lang),
                state=ConversationState.DRAFT_EDITING,
                intent="checkout",
            )
        return _build_sale_proposal(db, conversation, draft, int(amount), method, lang, "set_payment")

    if kind == "sale_payment_method":
        method = _detect_method(norm)
        if method is None:
            _save_clarification(conversation, pending)
            return _reply(
                db,
                conversation,
                replies.ask_method(lang),
                state=ConversationState.CLARIFICATION,
                intent="clarification",
            )
        draft = db.get(DraftBill, conversation.draft_id) if conversation.draft_id else None
        if draft is None:
            _clear_clarification(conversation)
            return _reply(db, conversation, replies.no_draft(lang), intent="clarification")
        amount = pending.get("amount_paise")
        if amount is None:
            amount = draft_subtotal(draft)
        _clear_clarification(conversation)
        if draft.customer_id is None and int(amount) < draft_subtotal(draft):
            _save_clarification(
                conversation,
                {"kind": "sale_customer", "query": "", "options": [], "amount_paise": int(amount), "method": method},
            )
            return _reply(
                db,
                conversation,
                replies.ask_customer(lang),
                state=ConversationState.CLARIFICATION,
                intent="set_payment",
            )
        return _build_sale_proposal(db, conversation, draft, int(amount), method, lang, "set_payment")

    if kind == "khata_method":
        method = _detect_method(norm)
        if method is None:
            _save_clarification(conversation, pending)
            return _reply(
                db,
                conversation,
                replies.ask_method(lang),
                state=ConversationState.CLARIFICATION,
                intent="clarification",
            )
        customer = db.get(Customer, pending.get("customer_id"))
        _clear_clarification(conversation)
        if customer is None:
            return _reply(db, conversation, replies.ask_payment_customer(lang), intent="record_payment")
        return _create_khata_payment(
            db, conversation, customer, int(pending.get("amount_paise") or 0), method, lang
        )

    if kind == "khata_amount":
        from .interpreter import parse_amount_paise

        amount = parse_amount_paise(text)
        customer = db.get(Customer, pending.get("customer_id"))
        customer_name = pending.get("customer_name") or (customer.name if customer else "customer")
        if amount is None:
            _save_clarification(conversation, pending)
            return _reply(
                db,
                conversation,
                replies.payment_needs_amount(customer_name, lang),
                state=ConversationState.CLARIFICATION,
                intent="clarification",
            )
        method = pending.get("method") or _detect_method(norm)
        _clear_clarification(conversation)
        if customer is None:
            return _reply(db, conversation, replies.ask_payment_customer(lang), intent="record_payment")
        return _create_khata_payment(db, conversation, customer, amount, method, lang)

    _clear_clarification(conversation)
    return None


def _create_khata_payment(
    db: Session,
    conversation: Conversation,
    customer: Customer,
    amount: int,
    method: str | None,
    lang: str,
) -> dict:
    if method is None:
        _save_clarification(
            conversation,
            {
                "kind": "khata_method",
                "query": "",
                "options": [],
                "customer_id": customer.id,
                "amount_paise": amount,
            },
        )
        return _reply(
            db,
            conversation,
            replies.ask_method(lang),
            state=ConversationState.CLARIFICATION,
            intent="record_payment",
        )
    balance = customer_balance(db, customer.id)
    if amount > balance:
        return _reply(
            db,
            conversation,
            replies.payment_exceeds(balance, amount, lang),
            intent="record_payment",
        )
    if amount <= 0:
        return _reply(db, conversation, replies.payment_needs_amount(customer.name, lang), intent="record_payment")
    try:
        proposal = create_payment_proposal(
            db, customer, amount, method, conversation_id=conversation.id, language=lang
        )
    except PaymentExceedsBalance as exc:
        return _reply(db, conversation, exc.message, intent="record_payment")
    return _reply(
        db,
        conversation,
        proposal.summary,
        state=ConversationState.AWAITING_CONFIRMATION,
        intent="record_payment",
    )


def _detect_method(norm: str) -> str | None:
    from .interpreter import CASH_WORDS, UPI_WORDS

    padded = f" {norm} "
    if any(f" {word} " in padded for word in CASH_WORDS):
        return "cash"
    if any(f" {word} " in padded for word in UPI_WORDS):
        return "upi"
    return None


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def _restore_state(
    db: Session, conversation: Conversation, result: dict, prior_state: str
) -> dict:
    """Read-only turns must not destroy a pending confirmation."""
    if result.get("state") == ConversationState.PROCESSING:
        restored = prior_state if prior_state != ConversationState.PROCESSING else ConversationState.IDLE
        if restored == ConversationState.CLARIFICATION and not conversation.pending_clarification_json:
            restored = ConversationState.DRAFT_EDITING if conversation.draft_id else ConversationState.IDLE
        conversation.state = restored
        conversation.updated_at = utcnow()
        db.commit()
        result["state"] = restored
    return result


def handle_turn(
    db: Session,
    conversation: Conversation,
    text: str,
    *,
    source: str = "text",
    stt: dict | None = None,
) -> dict:
    started = time.perf_counter()
    prior_state = conversation.state
    language = conversation.language
    conversation.state = ConversationState.PROCESSING
    conversation.updated_at = utcnow()
    db.flush()

    try:
        pending = _load_clarification(conversation)
        if pending:
            resolved = _resolve_clarification(db, conversation, pending, text, language)
            if resolved is not None:
                resolved = _restore_state(db, conversation, resolved, prior_state)
                resolved["transcript"] = text
                resolved["latency_ms"] = round((time.perf_counter() - started) * 1000)
                resolved["stt"] = stt
                return resolved

        products = load_product_refs(db)
        customers = load_customer_refs(db)
        draft = db.get(DraftBill, conversation.draft_id) if conversation.draft_id else None
        draft_ids = {item.product_id for item in draft.items} if draft else set()
        draft_items = (
            [
                {
                    "product_id": item.product_id,
                    "name": item.name_snapshot,
                    "qty_label": qty_label(item.qty_milli, item.unit_label),
                    "unit_price_paise": item.unit_price_paise,
                }
                for item in draft.items
            ]
            if draft
            else []
        )
        command = interpret_with_provider(
            text,
            language=language,
            state=prior_state,
            products=products,
            customers=customers,
            draft_items=draft_items,
            draft_total=draft_subtotal(draft) if draft else None,
        )
        result = apply_command(db, conversation, command, language)
        result = _restore_state(db, conversation, result, prior_state)
        result["transcript"] = text
        result["latency_ms"] = round((time.perf_counter() - started) * 1000)
        result["stt"] = stt
        result["interpreter"] = command.source
        return result
    except Exception:
        db.rollback()
        conversation = db.get(Conversation, conversation.id)
        conversation.state = ConversationState.FAILED
        conversation.last_reply = replies.commit_failed(language)
        db.commit()
        return {
            "reply_text": replies.commit_failed(language),
            "intent": "error",
            "interpreter": "rules",
            "state": ConversationState.FAILED,
            "draft": conversation_snapshot(db, conversation)["draft"],
            "proposal": conversation_snapshot(db, conversation)["proposal"],
            "clarification": None,
            "committed": None,
            "transcript": text,
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "stt": stt,
        }


def reset_draft(db: Session, conversation: Conversation) -> dict:
    return _cancel_draft(db, conversation, conversation.language, "cancel_draft")


def cancel_pending(db: Session, conversation: Conversation) -> dict:
    proposal = get_pending_proposal(db, conversation)
    if proposal is None:
        return _reply(db, conversation, replies.no_pending(conversation.language), intent="cancel")
    cancel_proposal(db, proposal.id)
    db.expire_all()
    conversation = db.get(Conversation, conversation.id)
    return _reply(
        db,
        conversation,
        replies.cancelled(conversation.language),
        state=conversation.state,
        intent="cancel",
    )
