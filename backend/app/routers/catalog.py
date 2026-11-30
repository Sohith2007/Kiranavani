from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import (
    Customer,
    CustomerAlias,
    Payment,
    Product,
    ProductAlias,
    StockMovement,
    utcnow,
)
from ..money import QTY_SCALE, format_inr, line_total_paise, qty_label
from ..schemas import (
    CustomerCreate,
    CustomerUpdate,
    ManualPayment,
    ProductCreate,
    ProductUpdate,
    StockChange,
)
from ..services.catalog import load_customer_refs, load_product_refs, resolve_customer
from ..services.ledger import customer_balance, ist_today, ledger_entries
from ..services.proposals import (
    ProposalError,
    cancel_proposal,
    confirmation_by_key,
    confirm_proposal,
    create_payment_proposal,
)
from ..services.reports import customer_summary, product_snapshot
from ..text import normalize

router = APIRouter(tags=["catalogue"])


def _aliases(values: list[str]) -> list[tuple[str, str]]:
    seen: set[str] = set()
    result: list[tuple[str, str]] = []
    for value in values:
        normalized = normalize(value)
        if normalized and normalized not in seen:
            seen.add(normalized)
            result.append((value.strip(), normalized))
    return result


def _validate_units(
    *,
    is_loose: bool,
    selling_unit: str,
    base_unit: str,
    pack_size_milli: int | None,
) -> None:
    if is_loose:
        if base_unit not in {"kg", "litre"}:
            raise HTTPException(status_code=400, detail="Loose products must be sold by kg or litre")
        if selling_unit != base_unit:
            raise HTTPException(status_code=400, detail="A loose product's selling unit must match its base unit")
        return
    if base_unit == "count":
        if selling_unit not in {"packet", "piece"}:
            raise HTTPException(status_code=400, detail="Count products are sold by packet or piece")
        return
    if selling_unit != "packet":
        raise HTTPException(status_code=400, detail="Weight/volume packs are sold as packets")
    if not pack_size_milli:
        raise HTTPException(status_code=400, detail="A packaged product needs pack_size_milli")


def _set_aliases(db: Session, product: Product, aliases: list[str]) -> None:
    for existing in list(product.aliases):
        db.delete(existing)
    db.flush()
    for alias, normalized in _aliases(aliases):
        db.add(ProductAlias(product_id=product.id, alias=alias, normalized=normalized))


def _set_customer_aliases(db: Session, customer: Customer, aliases: list[str]) -> None:
    for existing in list(customer.aliases):
        db.delete(existing)
    db.flush()
    for alias, normalized in _aliases(aliases):
        db.add(CustomerAlias(customer_id=customer.id, alias=alias, normalized=normalized))


def _movement_snapshot(movement: StockMovement) -> dict:
    return {
        "id": movement.id,
        "product_id": movement.product_id,
        "qty_change_milli": movement.qty_change_milli,
        "qty_change": movement.qty_change_milli / QTY_SCALE,
        "balance_after_milli": movement.balance_after_milli,
        "balance_after": movement.balance_after_milli / QTY_SCALE,
        "reason": movement.reason,
        "note": movement.note,
        "sale_id": movement.sale_id,
        "proposal_id": movement.proposal_id,
        "business_date": movement.business_date.isoformat(),
        "created_at": movement.created_at.isoformat() + "Z",
    }


# ---------------------------------------------------------------------------
# Products
# ---------------------------------------------------------------------------


@router.get("/products")
def list_products(
    db: Session = Depends(get_db),
    query: str | None = Query(default=None, max_length=120),
    low_stock: bool = False,
    include_inactive: bool = False,
) -> dict:
    statement = select(Product).order_by(Product.name)
    if not include_inactive:
        statement = statement.where(Product.is_active.is_(True))
    if low_stock:
        statement = statement.where(Product.stock_milli <= Product.low_stock_threshold_milli)
    products = list(db.scalars(statement))
    if query:
        q = normalize(query)
        products = [
            product
            for product in products
            if q in normalize(product.name)
            or any(q in normalize(alias.alias) for alias in product.aliases)
        ]
    return {"products": [product_snapshot(product) for product in products]}


@router.get("/products/{product_id}")
def get_product(product_id: int, db: Session = Depends(get_db)) -> dict:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product_snapshot(product)


@router.post("/products", status_code=201)
def create_product(payload: ProductCreate, db: Session = Depends(get_db)) -> dict:
    _validate_units(
        is_loose=payload.is_loose,
        selling_unit=payload.selling_unit,
        base_unit=payload.base_unit,
        pack_size_milli=payload.pack_size_milli,
    )
    product = Product(
        name=payload.name.strip(),
        brand=(payload.brand or "").strip() or None,
        pack_label=payload.pack_label.strip(),
        selling_unit=payload.selling_unit,
        base_unit=payload.base_unit,
        pack_size_milli=payload.pack_size_milli,
        price_paise=payload.price_paise,
        opening_stock_milli=payload.stock_milli,
        stock_milli=payload.stock_milli,
        low_stock_threshold_milli=payload.low_stock_threshold_milli,
        is_loose=payload.is_loose,
        is_active=True,
    )
    db.add(product)
    db.flush()
    _set_aliases(db, product, payload.aliases)
    if payload.stock_milli:
        db.add(
            StockMovement(
                product_id=product.id,
                qty_change_milli=payload.stock_milli,
                balance_after_milli=payload.stock_milli,
                reason="opening",
                note="Created in Setup",
                business_date=ist_today(),
            )
        )
    db.commit()
    db.refresh(product)
    return product_snapshot(product)


@router.patch("/products/{product_id}")
def update_product(product_id: int, payload: ProductUpdate, db: Session = Depends(get_db)) -> dict:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    data = payload.model_dump(exclude_unset=True)
    aliases = data.pop("aliases", None)
    for key, value in data.items():
        setattr(product, key, value)
    _validate_units(
        is_loose=product.is_loose,
        selling_unit=product.selling_unit,
        base_unit=product.base_unit,
        pack_size_milli=product.pack_size_milli,
    )
    if aliases is not None:
        _set_aliases(db, product, aliases)
    db.commit()
    db.refresh(product)
    return product_snapshot(product)


@router.delete("/products/{product_id}")
def deactivate_product(product_id: int, db: Session = Depends(get_db)) -> dict:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    product.is_active = False
    db.commit()
    return {"id": product.id, "is_active": False, "message": "Product deactivated"}


@router.post("/products/{product_id}/stock")
def change_stock(product_id: int, payload: StockChange, db: Session = Depends(get_db)) -> dict:
    """Trusted Setup action. Voice stock changes still go through a proposal."""
    if payload.mode == "receive" and payload.qty_milli == 0:
        raise HTTPException(status_code=422, detail="Received quantity must be greater than zero")
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    before = product.stock_milli
    target = before + payload.qty_milli if payload.mode == "receive" else payload.qty_milli
    delta = target - before
    if target < 0:
        raise HTTPException(status_code=400, detail="Stock cannot be negative")
    if delta:
        product.stock_milli = target
        db.add(
            StockMovement(
                product_id=product.id,
                qty_change_milli=delta,
                balance_after_milli=target,
                reason="receipt" if payload.mode == "receive" else "adjustment",
                note=payload.note or "Setup stock edit",
                business_date=ist_today(),
            )
        )
        db.commit()
        db.refresh(product)
    return {
        "product": product_snapshot(product),
        "delta_milli": delta,
        "message": "Stock updated" if delta else "Stock unchanged",
    }


@router.get("/products/{product_id}/movements")
def product_movements(
    product_id: int, db: Session = Depends(get_db), limit: int = Query(default=50, ge=1, le=200)
) -> dict:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    movements = list(
        db.scalars(
            select(StockMovement)
            .where(StockMovement.product_id == product_id)
            .order_by(StockMovement.created_at.desc(), StockMovement.id.desc())
            .limit(limit)
        )
    )
    return {"product": product_snapshot(product), "movements": [_movement_snapshot(m) for m in movements]}


# ---------------------------------------------------------------------------
# Customers and khata
# ---------------------------------------------------------------------------


@router.get("/customers")
def list_customers(
    db: Session = Depends(get_db), query: str | None = Query(default=None, max_length=120)
) -> dict:
    customers = list(db.scalars(select(Customer).order_by(Customer.name)))
    if query:
        status, customer, _ = resolve_customer(db, query)
        customers = [customer] if status == "ok" and customer is not None else (
            list(db.scalars(select(Customer).where(Customer.name.ilike(f"%{query}%"))))
        )
    return {"customers": [customer_summary(db, customer) for customer in customers]}


@router.get("/customers/{customer_id}")
def get_customer(customer_id: int, db: Session = Depends(get_db)) -> dict:
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer_summary(db, customer)


@router.post("/customers", status_code=201)
def create_customer(payload: CustomerCreate, db: Session = Depends(get_db)) -> dict:
    customer = Customer(
        name=payload.name.strip(),
        detail=(payload.detail or "").strip() or None,
        phone=(payload.phone or "").strip() or None,
        opening_balance_paise=payload.opening_balance_paise,
    )
    db.add(customer)
    db.flush()
    _set_customer_aliases(db, customer, payload.aliases)
    db.commit()
    db.refresh(customer)
    return customer_summary(db, customer)


@router.patch("/customers/{customer_id}")
def update_customer(
    customer_id: int, payload: CustomerUpdate, db: Session = Depends(get_db)
) -> dict:
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    data = payload.model_dump(exclude_unset=True)
    aliases = data.pop("aliases", None)
    for key, value in data.items():
        setattr(customer, key, value)
    if aliases is not None:
        _set_customer_aliases(db, customer, aliases)
    db.commit()
    db.refresh(customer)
    return customer_summary(db, customer)


@router.get("/customers/{customer_id}/ledger")
def customer_ledger(customer_id: int, db: Session = Depends(get_db)) -> dict:
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    entries = ledger_entries(db, customer_id)
    return {
        "customer": customer_summary(db, customer),
        "entries": [
            {
                **entry,
                "created_at": entry["created_at"].isoformat() + "Z",
                "business_date": entry["created_at"].date().isoformat(),
            }
            for entry in reversed(entries)
        ],
    }


@router.post("/customers/{customer_id}/payments")
def record_payment(
    customer_id: int, payload: ManualPayment, db: Session = Depends(get_db)
) -> dict:
    """Trusted Khata screen action.

    It still creates and immediately confirms a payment proposal so every
    ledger write has the same audit trail and idempotency guarantee as voice.
    """
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")

    key = payload.idempotency_key or f"manual-payment:{uuid.uuid4()}"
    existing = confirmation_by_key(db, key)
    if existing is not None:
        if existing.get("customer_id") != customer_id:
            raise HTTPException(status_code=409, detail="Idempotency key belongs to another payment")
        return {**existing, "replayed": True}

    balance = customer_balance(db, customer_id)
    if payload.amount_paise > balance:
        raise HTTPException(
            status_code=409,
            detail=f"Only {format_inr(balance)} is outstanding",
        )

    proposal = create_payment_proposal(
        db,
        customer,
        payload.amount_paise,
        payload.method,
        conversation_id=None,
        language="en",
    )
    try:
        result = confirm_proposal(
            db, proposal.id, version=proposal.version, idempotency_key=key
        )
    except ProposalError:
        db.rollback()
        try:
            cancel_proposal(db, proposal.id)
        except ProposalError:
            pass
        raise
    if payload.note:
        payment = db.scalar(select(Payment).where(Payment.proposal_id == proposal.id))
        if payment is not None:
            payment.note = payload.note
            db.commit()
    result["replayed"] = False
    return result


@router.get("/customers/{customer_id}/payments")
def list_payments(
    customer_id: int, db: Session = Depends(get_db), limit: int = Query(default=50, ge=1, le=200)
) -> dict:
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    payments = list(
        db.scalars(
            select(Payment)
            .where(Payment.customer_id == customer_id)
            .order_by(Payment.created_at.desc(), Payment.id.desc())
            .limit(limit)
        )
    )
    return {
        "customer": customer_summary(db, customer),
        "payments": [
            {
                "id": payment.id,
                "amount_paise": payment.amount_paise,
                "method": payment.method,
                "note": payment.note,
                "business_date": payment.business_date.isoformat(),
                "created_at": payment.created_at.isoformat() + "Z",
            }
            for payment in payments
        ],
    }
