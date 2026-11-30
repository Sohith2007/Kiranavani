from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    """Naive UTC timestamp. All persistence uses UTC; reports convert to IST."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ConversationState:
    IDLE = "idle"
    RECORDING = "recording"
    PROCESSING = "processing"
    CLARIFICATION = "clarification"
    DRAFT_EDITING = "draft_editing"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    COMMITTED = "committed"
    FAILED = "failed"

    ALL = {
        IDLE,
        RECORDING,
        PROCESSING,
        CLARIFICATION,
        DRAFT_EDITING,
        AWAITING_CONFIRMATION,
        COMMITTED,
        FAILED,
    }


class DraftStatus:
    OPEN = "open"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    COMMITTED = "committed"
    CANCELLED = "cancelled"


class ProposalStatus:
    PENDING = "pending"
    COMMITTED = "committed"
    CANCELLED = "cancelled"
    SUPERSEDED = "superseded"


class ProposalKind:
    SALE = "sale"
    PAYMENT = "payment"
    PRICE_CHANGE = "price_change"
    STOCK_RECEIPT = "stock_receipt"
    STOCK_ADJUST = "stock_adjust"


class Shop(Base):
    __tablename__ = "shops"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    address: Mapped[str | None] = mapped_column(String(240))
    phone: Mapped[str | None] = mapped_column(String(32))
    default_language: Mapped[str] = mapped_column(String(4), default="hi")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    brand: Mapped[str | None] = mapped_column(String(80))
    pack_label: Mapped[str] = mapped_column(String(40), default="")
    selling_unit: Mapped[str] = mapped_column(String(12))  # kg, litre, packet, piece
    base_unit: Mapped[str] = mapped_column(String(12), default="count")  # kg, litre, count
    pack_size_milli: Mapped[int | None] = mapped_column(Integer)  # 1000 = 1 kg / 1 L
    price_paise: Mapped[int] = mapped_column(Integer)
    opening_stock_milli: Mapped[int] = mapped_column(Integer, default=0)
    stock_milli: Mapped[int] = mapped_column(Integer, default=0)
    low_stock_threshold_milli: Mapped[int] = mapped_column(Integer, default=0)
    is_loose: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    aliases: Mapped[list["ProductAlias"]] = relationship(
        back_populates="product", cascade="all, delete-orphan", lazy="selectin"
    )

    __table_args__ = (Index("ix_products_name", "name"),)


class ProductAlias(Base):
    __tablename__ = "product_aliases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    alias: Mapped[str] = mapped_column(String(120))
    normalized: Mapped[str] = mapped_column(String(120), index=True)

    product: Mapped[Product] = relationship(back_populates="aliases")

    __table_args__ = (UniqueConstraint("product_id", "normalized", name="uq_product_alias"),)


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    detail: Mapped[str | None] = mapped_column(String(160))
    phone: Mapped[str | None] = mapped_column(String(32))
    opening_balance_paise: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    aliases: Mapped[list["CustomerAlias"]] = relationship(
        back_populates="customer", cascade="all, delete-orphan", lazy="selectin"
    )


class CustomerAlias(Base):
    __tablename__ = "customer_aliases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), index=True)
    alias: Mapped[str] = mapped_column(String(120))
    normalized: Mapped[str] = mapped_column(String(120), index=True)

    customer: Mapped[Customer] = relationship(back_populates="aliases")

    __table_args__ = (UniqueConstraint("customer_id", "normalized", name="uq_customer_alias"),)


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(64), index=True)
    language: Mapped[str] = mapped_column(String(4), default="hi")
    state: Mapped[str] = mapped_column(String(32), default=ConversationState.IDLE)
    draft_id: Mapped[int | None] = mapped_column(ForeignKey("draft_bills.id", ondelete="SET NULL"))
    pending_proposal_id: Mapped[str | None] = mapped_column(String(36))
    pending_clarification_json: Mapped[str | None] = mapped_column(Text)
    last_reply: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class DraftBill(Base):
    __tablename__ = "draft_bills"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[str] = mapped_column(String(36), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(32), default=DraftStatus.OPEN)
    version: Mapped[int] = mapped_column(Integer, default=1)
    payment_method: Mapped[str | None] = mapped_column(String(12))
    paid_paise: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    items: Mapped[list["DraftItem"]] = relationship(
        back_populates="draft", cascade="all, delete-orphan", lazy="selectin", order_by="DraftItem.id"
    )
    customer: Mapped[Customer | None] = relationship(lazy="joined")


class DraftItem(Base):
    __tablename__ = "draft_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    draft_id: Mapped[int] = mapped_column(ForeignKey("draft_bills.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    name_snapshot: Mapped[str] = mapped_column(String(160))
    qty_milli: Mapped[int] = mapped_column(Integer)
    unit_label: Mapped[str] = mapped_column(String(16))
    unit_price_paise: Mapped[int] = mapped_column(Integer)
    line_total_paise: Mapped[int] = mapped_column(Integer)

    draft: Mapped[DraftBill] = relationship(back_populates="items")
    product: Mapped[Product] = relationship(lazy="joined")

    __table_args__ = (UniqueConstraint("draft_id", "product_id", name="uq_draft_product"),)


class Proposal(Base):
    __tablename__ = "proposals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    conversation_id: Mapped[str | None] = mapped_column(String(36), index=True)
    draft_id: Mapped[int | None] = mapped_column(ForeignKey("draft_bills.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(24))
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(24), default=ProposalStatus.PENDING, index=True)
    payload_json: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text, default="")
    result_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Sale(Base):
    __tablename__ = "sales"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    conversation_id: Mapped[str | None] = mapped_column(String(36))
    proposal_id: Mapped[str] = mapped_column(String(36), unique=True)
    subtotal_paise: Mapped[int] = mapped_column(Integer)
    paid_paise: Mapped[int] = mapped_column(Integer, default=0)
    credit_paise: Mapped[int] = mapped_column(Integer, default=0)
    payment_method: Mapped[str | None] = mapped_column(String(12))
    business_date: Mapped[date] = mapped_column(Date, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

    items: Mapped[list["SaleItem"]] = relationship(
        back_populates="sale", cascade="all, delete-orphan", lazy="selectin", order_by="SaleItem.id"
    )
    customer: Mapped[Customer | None] = relationship(lazy="joined")


class SaleItem(Base):
    __tablename__ = "sale_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sale_id: Mapped[int] = mapped_column(ForeignKey("sales.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    name_snapshot: Mapped[str] = mapped_column(String(160))
    qty_milli: Mapped[int] = mapped_column(Integer)
    unit_label: Mapped[str] = mapped_column(String(16))
    unit_price_paise: Mapped[int] = mapped_column(Integer)
    line_total_paise: Mapped[int] = mapped_column(Integer)

    sale: Mapped[Sale] = relationship(back_populates="items")


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    amount_paise: Mapped[int] = mapped_column(Integer)
    method: Mapped[str] = mapped_column(String(12), default="cash")
    sale_id: Mapped[int | None] = mapped_column(ForeignKey("sales.id", ondelete="SET NULL"))
    proposal_id: Mapped[str] = mapped_column(String(36), unique=True)
    business_date: Mapped[date] = mapped_column(Date, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    note: Mapped[str | None] = mapped_column(String(240))

    customer: Mapped[Customer] = relationship(lazy="joined")


class StockMovement(Base):
    __tablename__ = "stock_movements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    qty_change_milli: Mapped[int] = mapped_column(Integer)
    balance_after_milli: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(24))  # opening, sale, receipt, adjustment
    sale_id: Mapped[int | None] = mapped_column(ForeignKey("sales.id", ondelete="SET NULL"))
    proposal_id: Mapped[str | None] = mapped_column(String(36))
    note: Mapped[str | None] = mapped_column(String(240))
    business_date: Mapped[date] = mapped_column(Date, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class Confirmation(Base):
    __tablename__ = "confirmations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    proposal_id: Mapped[str] = mapped_column(String(36), unique=True, index=True)
    proposal_version: Mapped[int] = mapped_column(Integer)
    idempotency_key: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(24))
    result_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
