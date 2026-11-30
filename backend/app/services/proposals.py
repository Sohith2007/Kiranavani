"""Proposal lifecycle and transactional commits.

The LLM never writes. A proposal is a frozen, versioned snapshot. Confirmation
must name that version and an idempotency key; the commit re-checks stock and
version inside one database transaction.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import (
    Confirmation,
    Conversation,
    Customer,
    DraftBill,
    Payment,
    Product,
    Proposal,
    ProposalKind,
    ProposalStatus,
    Sale,
    SaleItem,
    StockMovement,
    utcnow,
)
from ..money import format_inr, line_total_paise, qty_label
from . import replies
from .ledger import customer_balance, ist_today


class ProposalError(Exception):
    code = "proposal_error"
    status_code = 400

    def __init__(self, message: str, *, code: str | None = None, status_code: int | None = None, **extra):
        super().__init__(message)
        self.message = message
        self.extra = extra
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code


class StaleProposal(ProposalError):
    code = "stale_proposal"
    status_code = 409


class ProposalNotPending(ProposalError):
    code = "proposal_not_pending"
    status_code = 409


class StockShortage(ProposalError):
    code = "insufficient_stock"
    status_code = 409


class PaymentExceedsBalance(ProposalError):
    code = "payment_exceeds_balance"
    status_code = 409


class InvalidProposal(ProposalError):
    code = "invalid_proposal"
    status_code = 400


@dataclass
class CommitResult:
    data: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return self.data


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")


def _supersede_pending(db: Session, conversation_id: str | None, *, except_id: str | None = None) -> None:
    if not conversation_id:
        return
    statement = (
        update(Proposal)
        .where(
            Proposal.conversation_id == conversation_id,
            Proposal.status == ProposalStatus.PENDING,
        )
        .values(status=ProposalStatus.SUPERSEDED, updated_at=utcnow())
    )
    if except_id:
        statement = statement.where(Proposal.id != except_id)
    db.execute(statement)


def invalidate_pending(db: Session, conversation: Conversation | None, draft: DraftBill | None) -> None:
    """A correction invalidates every earlier confirmation."""
    if conversation is None:
        return
    _supersede_pending(db, conversation.id)
    conversation.pending_proposal_id = None
    if conversation.state == "awaiting_confirmation":
        conversation.state = "draft_editing"
    if draft is not None and draft.status == "awaiting_confirmation":
        draft.status = "open"


def create_sale_proposal(
    db: Session,
    conversation: Conversation,
    draft: DraftBill,
    *,
    paid_paise: int,
    method: str | None,
    language: str,
) -> Proposal:
    if not draft.items:
        raise InvalidProposal("The bill has no items")
    subtotal = sum(item.line_total_paise for item in draft.items)
    if paid_paise < 0 or paid_paise > subtotal:
        raise InvalidProposal("Paid amount must be between zero and the bill total")
    credit = subtotal - paid_paise
    customer = draft.customer
    if credit > 0 and customer is None:
        raise InvalidProposal("A customer is required when part of the bill goes to khata")
    if credit > 0 and paid_paise > 0 and method not in {"cash", "upi"}:
        raise InvalidProposal("A payment method is required for a partial payment")

    draft.version += 1
    draft.payment_method = method if paid_paise > 0 else None
    draft.paid_paise = paid_paise
    draft.status = "awaiting_confirmation"
    db.flush()

    items = [
        {
            "product_id": item.product_id,
            "name": item.name_snapshot,
            "qty_milli": item.qty_milli,
            "unit": item.unit_label,
            "unit_price_paise": item.unit_price_paise,
            "line_total_paise": line_total_paise(item.unit_price_paise, item.qty_milli),
        }
        for item in draft.items
    ]
    subtotal = sum(item["line_total_paise"] for item in items)
    credit = subtotal - paid_paise
    payload = {
        "language": language,
        "draft_id": draft.id,
        "draft_version": draft.version,
        "customer_id": customer.id if customer else None,
        "customer_name": customer.name if customer else None,
        "items": items,
        "subtotal_paise": subtotal,
        "paid_paise": paid_paise,
        "credit_paise": credit,
        "payment_method": method if paid_paise > 0 else None,
    }
    summary = replies.sale_proposal(
        items,
        subtotal,
        paid_paise,
        method,
        credit,
        language,
    )
    _supersede_pending(db, conversation.id)
    proposal = Proposal(
        id=str(uuid.uuid4()),
        conversation_id=conversation.id,
        draft_id=draft.id,
        kind=ProposalKind.SALE,
        version=draft.version,
        status=ProposalStatus.PENDING,
        payload_json=json.dumps(payload),
        summary=summary,
    )
    db.add(proposal)
    conversation.pending_proposal_id = proposal.id
    conversation.state = "awaiting_confirmation"
    conversation.last_reply = summary
    db.flush()
    return proposal


def _pending_draft_of(db: Session, conversation_id: str | None) -> DraftBill | None:
    if not conversation_id:
        return None
    conversation = db.get(Conversation, conversation_id)
    if conversation and conversation.draft_id:
        return db.get(DraftBill, conversation.draft_id)
    return None


def create_payment_proposal(
    db: Session,
    customer: Customer,
    amount_paise: int,
    method: str,
    *,
    conversation_id: str | None = None,
    language: str = "en",
) -> Proposal:
    if amount_paise <= 0:
        raise InvalidProposal("Payment amount must be greater than zero")
    if method not in {"cash", "upi"}:
        raise InvalidProposal("Payment method must be cash or upi")
    balance = customer_balance(db, customer.id)
    if amount_paise > balance:
        raise PaymentExceedsBalance(
            replies.payment_exceeds(balance, amount_paise, language),
            balance_paise=balance,
            attempted_paise=amount_paise,
        )
    payload = {
        "language": language,
        "customer_id": customer.id,
        "customer_name": customer.name,
        "amount_paise": amount_paise,
        "method": method,
        "balance_before_paise": balance,
    }
    summary = replies.payment_proposal(customer.name, amount_paise, method, balance - amount_paise, language)

    conversation = db.get(Conversation, conversation_id) if conversation_id else None
    if conversation is not None:
        _supersede_pending(db, conversation.id)
        conversation.pending_proposal_id = None
        draft = _pending_draft_of(db, conversation.id)
        if draft is not None and draft.status == "awaiting_confirmation":
            draft.status = "open"
        conversation.state = "awaiting_confirmation"

    proposal = Proposal(
        id=str(uuid.uuid4()),
        conversation_id=conversation_id,
        kind=ProposalKind.PAYMENT,
        version=1,
        status=ProposalStatus.PENDING,
        payload_json=json.dumps(payload),
        summary=summary,
    )
    db.add(proposal)
    if conversation is not None:
        conversation.pending_proposal_id = proposal.id
        conversation.last_reply = summary
    db.flush()
    return proposal


def create_price_proposal(
    db: Session,
    product: Product,
    new_price_paise: int,
    *,
    conversation_id: str | None = None,
    language: str = "en",
) -> Proposal:
    if new_price_paise <= 0:
        raise InvalidProposal("Price must be greater than zero")
    if new_price_paise > 10_000_000:
        raise InvalidProposal("Price looks too large")
    payload = {
        "language": language,
        "product_id": product.id,
        "product_name": product.name,
        "old_price_paise": product.price_paise,
        "new_price_paise": new_price_paise,
    }
    summary = replies.proposal_price(product.name, product.price_paise, new_price_paise, language)
    conversation = db.get(Conversation, conversation_id) if conversation_id else None
    if conversation is not None:
        _supersede_pending(db, conversation.id)
        conversation.pending_proposal_id = None
        conversation.state = "awaiting_confirmation"
    proposal = Proposal(
        id=str(uuid.uuid4()),
        conversation_id=conversation_id,
        kind=ProposalKind.PRICE_CHANGE,
        version=1,
        status=ProposalStatus.PENDING,
        payload_json=json.dumps(payload),
        summary=summary,
    )
    db.add(proposal)
    if conversation is not None:
        conversation.pending_proposal_id = proposal.id
        conversation.last_reply = summary
    db.flush()
    return proposal


def create_stock_proposal(
    db: Session,
    product: Product,
    qty_milli: int,
    kind: str,
    *,
    conversation_id: str | None = None,
    language: str = "en",
) -> Proposal:
    if kind not in {ProposalKind.STOCK_RECEIPT, ProposalKind.STOCK_ADJUST}:
        raise InvalidProposal("Unknown stock proposal kind")
    if qty_milli <= 0:
        raise InvalidProposal("Quantity must be greater than zero")
    new_stock = product.stock_milli + qty_milli if kind == ProposalKind.STOCK_RECEIPT else qty_milli
    payload = {
        "language": language,
        "product_id": product.id,
        "product_name": product.name,
        "kind": kind,
        "qty_milli": qty_milli,
        "stock_before_milli": product.stock_milli,
        "stock_after_milli": new_stock,
    }
    added_text = qty_label(qty_milli, product.selling_unit if not product.is_loose else product.base_unit)
    summary = replies.proposal_stock(
        product.name,
        added_text,
        qty_label(new_stock, product.selling_unit if not product.is_loose else product.base_unit),
        kind,
        language,
    )
    conversation = db.get(Conversation, conversation_id) if conversation_id else None
    if conversation is not None:
        _supersede_pending(db, conversation.id)
        conversation.pending_proposal_id = None
        conversation.state = "awaiting_confirmation"
    proposal = Proposal(
        id=str(uuid.uuid4()),
        conversation_id=conversation_id,
        kind=kind,
        version=1,
        status=ProposalStatus.PENDING,
        payload_json=json.dumps(payload),
        summary=summary,
    )
    db.add(proposal)
    if conversation is not None:
        conversation.pending_proposal_id = proposal.id
        conversation.last_reply = summary
    db.flush()
    return proposal


# ---------------------------------------------------------------------------
# Commit
# ---------------------------------------------------------------------------


def _commit_sale(db: Session, proposal: Proposal) -> dict:
    payload = json.loads(proposal.payload_json)
    language = payload.get("language", "en")
    draft = db.get(DraftBill, payload["draft_id"]) if payload.get("draft_id") else None
    if draft is not None and draft.version != payload["draft_version"]:
        raise StaleProposal("This bill changed after the confirmation was prepared")

    items = payload.get("items", [])
    if not items:
        raise InvalidProposal("Sale has no items")
    subtotal = 0
    for item in items:
        expected = line_total_paise(item["unit_price_paise"], item["qty_milli"])
        if expected != item["line_total_paise"]:
            raise InvalidProposal("Stored line total does not match price and quantity")
        subtotal += expected
    if subtotal != payload["subtotal_paise"]:
        raise InvalidProposal("Stored subtotal is inconsistent")
    paid = int(payload["paid_paise"])
    credit = subtotal - paid
    if paid < 0 or credit < 0:
        raise InvalidProposal("Invalid payment split")

    customer_id = payload.get("customer_id")
    if credit > 0 and not customer_id:
        raise InvalidProposal("Credit sales need a customer")

    # Atomic conditional decrements. Competing confirmations cannot oversell.
    for item in items:
        result = db.execute(
            update(Product)
            .where(Product.id == item["product_id"], Product.stock_milli >= item["qty_milli"])
            .values(stock_milli=Product.stock_milli - item["qty_milli"])
        )
        if result.rowcount != 1:
            product = db.get(Product, item["product_id"])
            available = db.scalar(select(Product.stock_milli).where(Product.id == item["product_id"])) or 0
            name = product.name if product else item["name"]
            raise StockShortage(
                replies.stock_short(
                    name,
                    qty_label(item["qty_milli"], item["unit"]),
                    qty_label(int(available), item["unit"]),
                    language,
                ),
                product_id=item["product_id"],
                requested_milli=item["qty_milli"],
                available_milli=int(available),
            )

    now = utcnow()
    sale = Sale(
        customer_id=customer_id,
        conversation_id=proposal.conversation_id,
        proposal_id=proposal.id,
        subtotal_paise=subtotal,
        paid_paise=paid,
        credit_paise=credit,
        payment_method=payload.get("payment_method"),
        business_date=ist_today(),
        created_at=now,
    )
    db.add(sale)
    db.flush()

    for item in items:
        db.add(
            SaleItem(
                sale_id=sale.id,
                product_id=item["product_id"],
                name_snapshot=item["name"],
                qty_milli=item["qty_milli"],
                unit_label=item["unit"],
                unit_price_paise=item["unit_price_paise"],
                line_total_paise=item["line_total_paise"],
            )
        )
        remaining = db.scalar(select(Product.stock_milli).where(Product.id == item["product_id"])) or 0
        db.add(
            StockMovement(
                product_id=item["product_id"],
                qty_change_milli=-item["qty_milli"],
                balance_after_milli=int(remaining),
                reason="sale",
                sale_id=sale.id,
                proposal_id=proposal.id,
                business_date=ist_today(),
                created_at=now,
            )
        )

    db.flush()
    balance_after = customer_balance(db, customer_id) if customer_id else 0
    customer_name = payload.get("customer_name")
    message = replies.sale_committed(customer_name, subtotal, credit, language)

    if draft is not None:
        draft.status = "committed"
    conversation = db.get(Conversation, proposal.conversation_id) if proposal.conversation_id else None
    if conversation is not None:
        conversation.state = "committed"
        conversation.pending_proposal_id = None
        conversation.draft_id = None
        conversation.pending_clarification_json = None
        conversation.last_reply = message

    return {
        "proposal_id": proposal.id,
        "kind": "sale",
        "status": "committed",
        "message": message,
        "sale_id": sale.id,
        "customer_id": customer_id,
        "customer_name": customer_name,
        "subtotal_paise": subtotal,
        "paid_paise": paid,
        "credit_paise": credit,
        "payment_method": payload.get("payment_method"),
        "balance_after_paise": balance_after,
        "committed_at": _iso(now),
    }


def _commit_payment(db: Session, proposal: Proposal) -> dict:
    payload = json.loads(proposal.payload_json)
    language = payload.get("language", "en")
    customer = db.get(Customer, payload["customer_id"])
    if customer is None:
        raise InvalidProposal("Customer no longer exists")
    balance_before = customer_balance(db, customer.id)
    amount = int(payload["amount_paise"])
    if amount > balance_before:
        raise PaymentExceedsBalance(
            replies.payment_exceeds(balance_before, amount, language),
            balance_paise=balance_before,
            attempted_paise=amount,
        )
    now = utcnow()
    payment = Payment(
        customer_id=customer.id,
        amount_paise=amount,
        method=payload.get("method", "cash"),
        proposal_id=proposal.id,
        business_date=ist_today(),
        created_at=now,
    )
    db.add(payment)
    db.flush()
    balance_after = customer_balance(db, customer.id)
    message = replies.payment_committed(customer.name, amount, balance_after, language)

    conversation = db.get(Conversation, proposal.conversation_id) if proposal.conversation_id else None
    if conversation is not None:
        conversation.pending_proposal_id = None
        draft = _pending_draft_of(db, conversation.id)
        conversation.state = "draft_editing" if draft is not None and draft.status == "open" else "committed"
        conversation.last_reply = message

    return {
        "proposal_id": proposal.id,
        "kind": "payment",
        "status": "committed",
        "message": message,
        "payment_id": payment.id,
        "customer_id": customer.id,
        "customer_name": customer.name,
        "amount_paise": amount,
        "method": payment.method,
        "balance_after_paise": balance_after,
        "committed_at": _iso(now),
    }


def _commit_price(db: Session, proposal: Proposal) -> dict:
    payload = json.loads(proposal.payload_json)
    language = payload.get("language", "en")
    product = db.get(Product, payload["product_id"])
    if product is None:
        raise InvalidProposal("Product no longer exists")
    product.price_paise = int(payload["new_price_paise"])
    message = replies.price_committed(product.name, product.price_paise, language)

    conversation = db.get(Conversation, proposal.conversation_id) if proposal.conversation_id else None
    if conversation is not None:
        conversation.pending_proposal_id = None
        draft = _pending_draft_of(db, conversation.id)
        conversation.state = "draft_editing" if draft is not None and draft.status == "open" else "committed"
        conversation.last_reply = message

    return {
        "proposal_id": proposal.id,
        "kind": "price_change",
        "status": "committed",
        "message": message,
        "product_id": product.id,
        "product_name": product.name,
        "new_price_paise": product.price_paise,
        "committed_at": _iso(utcnow()),
    }


def _commit_stock(db: Session, proposal: Proposal) -> dict:
    payload = json.loads(proposal.payload_json)
    language = payload.get("language", "en")
    product = db.get(Product, payload["product_id"])
    if product is None:
        raise InvalidProposal("Product no longer exists")
    kind = payload["kind"]
    unit = product.selling_unit if not product.is_loose else product.base_unit
    before = int(db.scalar(select(Product.stock_milli).where(Product.id == product.id)) or 0)
    if kind == ProposalKind.STOCK_RECEIPT:
        delta = int(payload["qty_milli"])
        db.execute(
            update(Product)
            .where(Product.id == product.id)
            .values(stock_milli=Product.stock_milli + delta)
        )
        reason = "receipt"
    else:
        target = int(payload["stock_after_milli"])
        delta = target - before
        db.execute(update(Product).where(Product.id == product.id).values(stock_milli=target))
        reason = "adjustment"
    after = int(db.scalar(select(Product.stock_milli).where(Product.id == product.id)) or 0)
    now = utcnow()
    db.add(
        StockMovement(
            product_id=product.id,
            qty_change_milli=delta,
            balance_after_milli=after,
            reason=reason,
            proposal_id=proposal.id,
            note="Voice-confirmed stock change",
            business_date=ist_today(),
            created_at=now,
        )
    )
    message = replies.stock_committed(product.name, qty_label(after, unit), language)

    conversation = db.get(Conversation, proposal.conversation_id) if proposal.conversation_id else None
    if conversation is not None:
        conversation.pending_proposal_id = None
        draft = _pending_draft_of(db, conversation.id)
        conversation.state = "draft_editing" if draft is not None and draft.status == "open" else "committed"
        conversation.last_reply = message

    return {
        "proposal_id": proposal.id,
        "kind": kind,
        "status": "committed",
        "message": message,
        "product_id": product.id,
        "product_name": product.name,
        "stock_after_milli": after,
        "stock_after_label": qty_label(after, unit),
        "committed_at": _iso(now),
    }


COMMITTERS = {
    ProposalKind.SALE: _commit_sale,
    ProposalKind.PAYMENT: _commit_payment,
    ProposalKind.PRICE_CHANGE: _commit_price,
    ProposalKind.STOCK_RECEIPT: _commit_stock,
    ProposalKind.STOCK_ADJUST: _commit_stock,
}


def confirm_proposal(
    db: Session,
    proposal_id: str,
    *,
    version: int,
    idempotency_key: str,
) -> dict:
    existing = db.scalar(select(Confirmation).where(Confirmation.idempotency_key == idempotency_key))
    if existing is not None:
        if existing.proposal_id != proposal_id:
            raise ProposalError(
                "This idempotency key was already used for a different proposal",
                code="idempotency_key_reused",
                status_code=409,
            )
        return json.loads(existing.result_json)

    proposal = db.get(Proposal, proposal_id)
    if proposal is None:
        raise ProposalError("Proposal not found", code="proposal_not_found")
    if proposal.status == ProposalStatus.COMMITTED and proposal.result_json:
        return json.loads(proposal.result_json)
    if proposal.status in {ProposalStatus.CANCELLED, ProposalStatus.SUPERSEDED}:
        raise ProposalNotPending("This proposal is no longer pending")
    if proposal.version != version:
        raise StaleProposal(
            "A newer version of this proposal exists. Refresh and confirm again.",
            current_version=proposal.version,
        )
    if proposal.status != ProposalStatus.PENDING:
        raise ProposalNotPending("This proposal is already being processed")

    claim = db.execute(
        update(Proposal)
        .where(
            Proposal.id == proposal_id,
            Proposal.version == version,
            Proposal.status == ProposalStatus.PENDING,
        )
        .values(status="committing", updated_at=utcnow())
    )
    if claim.rowcount != 1:
        db.rollback()
        fresh = db.get(Proposal, proposal_id)
        if fresh is not None and fresh.status == ProposalStatus.COMMITTED and fresh.result_json:
            return json.loads(fresh.result_json)
        raise ProposalNotPending("This proposal was already handled")

    try:
        committer = COMMITTERS.get(proposal.kind)
        if committer is None:
            raise InvalidProposal("Unknown proposal kind")
        result = committer(db, proposal)
        result["idempotency_key"] = idempotency_key
        confirmation = Confirmation(
            proposal_id=proposal.id,
            proposal_version=proposal.version,
            idempotency_key=idempotency_key,
            kind=proposal.kind,
            result_json=json.dumps(result),
        )
        db.add(confirmation)
        db.execute(
            update(Proposal)
            .where(Proposal.id == proposal.id)
            .values(
                status=ProposalStatus.COMMITTED,
                result_json=json.dumps(result),
                updated_at=utcnow(),
            )
        )
        db.commit()
        return result
    except IntegrityError:
        db.rollback()
        existing = db.scalar(select(Confirmation).where(Confirmation.idempotency_key == idempotency_key))
        if existing is not None:
            return json.loads(existing.result_json)
        fresh = db.get(Proposal, proposal_id)
        if fresh is not None and fresh.status == ProposalStatus.COMMITTED and fresh.result_json:
            return json.loads(fresh.result_json)
        raise ProposalError("Confirmation conflicted with another request", code="conflict")
    except Exception:
        db.rollback()
        raise


def cancel_proposal(db: Session, proposal_id: str) -> dict:
    proposal = db.get(Proposal, proposal_id)
    if proposal is None:
        raise ProposalError("Proposal not found", code="proposal_not_found")
    if proposal.status == ProposalStatus.COMMITTED:
        raise ProposalNotPending("Committed proposals cannot be cancelled")
    if proposal.status == ProposalStatus.PENDING:
        proposal.status = ProposalStatus.CANCELLED
        proposal.updated_at = utcnow()
        conversation = db.get(Conversation, proposal.conversation_id) if proposal.conversation_id else None
        if conversation is not None:
            conversation.pending_proposal_id = None
            draft = _pending_draft_of(db, conversation.id)
            if draft is not None and draft.status == "awaiting_confirmation":
                draft.status = "open"
            conversation.state = "draft_editing" if draft is not None and draft.status == "open" else "idle"
            language = json.loads(proposal.payload_json).get("language", "en")
            conversation.last_reply = replies.cancelled(language)
        db.commit()
    return {
        "proposal_id": proposal.id,
        "status": proposal.status,
        "cancelled": True,
    }


def confirmation_by_key(db: Session, key: str) -> dict | None:
    confirmation = db.scalar(select(Confirmation).where(Confirmation.idempotency_key == key))
    if confirmation is None:
        return None
    return json.loads(confirmation.result_json)
