"""Catalogue, customer and draft helpers shared by voice and REST paths."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Customer, DraftBill, DraftItem, Product, Proposal
from ..money import line_total_paise, qty_label
from .matching import (
    CustomerRef,
    ProductRef,
    Resolution,
    customer_refs,
    product_refs,
    resolve_item,
    search_customers,
)


def load_products(db: Session) -> list[Product]:
    return list(db.scalars(select(Product).where(Product.is_active.is_(True)).order_by(Product.name)))


def load_product_refs(db: Session) -> list[ProductRef]:
    return product_refs(load_products(db))


def load_customer_refs(db: Session) -> list[CustomerRef]:
    customers = list(db.scalars(select(Customer).order_by(Customer.name)))
    return customer_refs(customers)


def resolve_product(
    db: Session, query: str | None, quantity: Decimal | int | float | None, unit: str | None
) -> Resolution:
    refs = load_product_refs(db)
    if not query:
        return Resolution(status="not_found", query="", unit=unit)
    return resolve_item(query, quantity, unit, refs)


def resolve_customer(db: Session, query: str | None):
    """Return (status, customer, candidates). status: ok | ambiguous | not_found."""
    if not query:
        return "not_found", None, []
    refs = load_customer_refs(db)
    matches = search_customers(query, refs)
    if not matches:
        return "not_found", None, []
    if len(matches) == 1:
        customer = db.get(Customer, matches[0].id)
        return "ok", customer, matches
    return "ambiguous", None, matches


def get_or_create_draft(db: Session, conversation) -> DraftBill:
    if conversation.draft_id:
        draft = db.get(DraftBill, conversation.draft_id)
        if draft is not None and draft.status in {"open", "awaiting_confirmation"}:
            return draft
    draft = DraftBill(conversation_id=conversation.id, status="open", version=1)
    db.add(draft)
    db.flush()
    conversation.draft_id = draft.id
    return draft


def draft_subtotal(draft: DraftBill) -> int:
    return sum(item.line_total_paise for item in draft.items)


def draft_snapshot(draft: DraftBill | None, proposal: Proposal | None = None) -> dict | None:
    if draft is None:
        return None
    subtotal = draft_subtotal(draft)
    paid = draft.paid_paise if draft.paid_paise is not None else 0
    customer = draft.customer
    return {
        "id": draft.id,
        "status": draft.status,
        "version": draft.version,
        "customer": (
            {"id": customer.id, "name": customer.name, "detail": customer.detail} if customer else None
        ),
        "items": [
            {
                "id": item.id,
                "product_id": item.product_id,
                "name": item.name_snapshot,
                "qty_milli": item.qty_milli,
                "qty": float(Decimal(item.qty_milli) / 1000),
                "qty_label": qty_label(item.qty_milli, item.unit_label),
                "unit": item.unit_label,
                "unit_price_paise": item.unit_price_paise,
                "line_total_paise": item.line_total_paise,
            }
            for item in draft.items
        ],
        "subtotal_paise": subtotal,
        "paid_paise": paid,
        "credit_paise": max(subtotal - paid, 0),
        "payment_method": draft.payment_method,
        "proposal": (
            {
                "id": proposal.id,
                "kind": proposal.kind,
                "version": proposal.version,
                "status": proposal.status,
                "summary": proposal.summary,
            }
            if proposal is not None
            else None
        ),
    }


def proposal_snapshot(proposal: Proposal | None) -> dict | None:
    if proposal is None:
        return None
    return {
        "id": proposal.id,
        "kind": proposal.kind,
        "version": proposal.version,
        "status": proposal.status,
        "summary": proposal.summary,
    }


def upsert_draft_item(
    db: Session,
    draft: DraftBill,
    product: ProductRef,
    qty_milli: int,
    *,
    mode: str = "add",
) -> DraftItem:
    existing = next((item for item in draft.items if item.product_id == product.id), None)
    if existing is not None:
        if mode == "add":
            existing.qty_milli += qty_milli
        else:
            existing.qty_milli = qty_milli
        existing.unit_price_paise = product.price_paise
        existing.line_total_paise = line_total_paise(product.price_paise, existing.qty_milli)
        return existing
    item = DraftItem(
        draft_id=draft.id,
        product_id=product.id,
        name_snapshot=product.display_name(),
        qty_milli=qty_milli,
        unit_label=product.unit_label,
        unit_price_paise=product.price_paise,
        line_total_paise=line_total_paise(product.price_paise, qty_milli),
    )
    db.add(item)
    db.flush()
    draft.items.append(item)
    return item


def recalc_item(item: DraftItem) -> None:
    item.line_total_paise = line_total_paise(item.unit_price_paise, item.qty_milli)


def get_pending_proposal(db: Session, conversation) -> Proposal | None:
    if not conversation.pending_proposal_id:
        return None
    proposal = db.get(Proposal, conversation.pending_proposal_id)
    if proposal is not None and proposal.status == "pending":
        return proposal
    return None
