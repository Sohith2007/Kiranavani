"""Balances, ledgers and IST business dates.

Balance = opening credit + credit from confirmed sales - recorded payments.
A payment never creates a stock movement; a sale always does.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Customer, Payment, Sale, SaleItem
from ..money import format_inr, qty_label

try:  # pragma: no cover - depends on platform tz database
    from zoneinfo import ZoneInfo

    IST = ZoneInfo("Asia/Kolkata")
except Exception:  # pragma: no cover
    IST = timezone(timedelta(hours=5, minutes=30), name="IST")


def ist_now() -> datetime:
    return datetime.now(IST)


def ist_today() -> date:
    return ist_now().date()


def business_date_for(utc_naive: datetime) -> date:
    return utc_naive.replace(tzinfo=timezone.utc).astimezone(IST).date()


def customer_balance(db: Session, customer_id: int) -> int:
    customer = db.get(Customer, customer_id)
    if customer is None:
        return 0
    credit = db.scalar(
        select(func.coalesce(func.sum(Sale.credit_paise), 0)).where(Sale.customer_id == customer_id)
    ) or 0
    paid = db.scalar(
        select(func.coalesce(func.sum(Payment.amount_paise), 0)).where(Payment.customer_id == customer_id)
    ) or 0
    return int(customer.opening_balance_paise) + int(credit) - int(paid)


def total_outstanding(db: Session) -> int:
    opening = db.scalar(select(func.coalesce(func.sum(Customer.opening_balance_paise), 0))) or 0
    credit = db.scalar(select(func.coalesce(func.sum(Sale.credit_paise), 0))) or 0
    paid = db.scalar(select(func.coalesce(func.sum(Payment.amount_paise), 0))) or 0
    return int(opening) + int(credit) - int(paid)


def ledger_entries(db: Session, customer_id: int) -> list[dict]:
    customer = db.get(Customer, customer_id)
    if customer is None:
        return []
    sales = list(
        db.scalars(
            select(Sale)
            .where(Sale.customer_id == customer_id)
            .order_by(Sale.created_at, Sale.id)
        )
    )
    payments = list(
        db.scalars(
            select(Payment)
            .where(Payment.customer_id == customer_id)
            .order_by(Payment.created_at, Payment.id)
        )
    )

    events: list[tuple[datetime, int, str, dict]] = []
    for sale in sales:
        item_names = ", ".join(
            f"{qty_label(item.qty_milli, item.unit_label)} {item.name_snapshot}" for item in sale.items
        )
        events.append(
            (
                sale.created_at,
                sale.id,
                "sale",
                {
                    "type": "sale",
                    "id": sale.id,
                    "created_at": sale.created_at,
                    "description": item_names,
                    "total_paise": sale.subtotal_paise,
                    "paid_paise": sale.paid_paise,
                    "amount_paise": sale.credit_paise,
                    "method": sale.payment_method,
                    "direction": "debit" if sale.credit_paise else "none",
                },
            )
        )
    for payment in payments:
        events.append(
            (
                payment.created_at,
                payment.id,
                "payment",
                {
                    "type": "payment",
                    "id": payment.id,
                    "created_at": payment.created_at,
                    "description": "Khata payment",
                    "total_paise": payment.amount_paise,
                    "paid_paise": payment.amount_paise,
                    "amount_paise": payment.amount_paise,
                    "method": payment.method,
                    "direction": "credit",
                },
            )
        )

    events.sort(key=lambda item: (item[0], 0 if item[2] == "sale" else 1, item[1]))
    balance = int(customer.opening_balance_paise)
    entries: list[dict] = []
    if balance:
        entries.append(
            {
                "type": "opening",
                "id": None,
                "created_at": customer.created_at,
                "description": "Opening balance",
                "total_paise": balance,
                "paid_paise": 0,
                "amount_paise": balance,
                "method": None,
                "direction": "debit",
                "balance_after_paise": balance,
            }
        )
    for _created, _id, kind, payload in events:
        if kind == "sale":
            balance += int(payload["amount_paise"])
        else:
            balance -= int(payload["amount_paise"])
        payload = dict(payload)
        payload["balance_after_paise"] = balance
        entries.append(payload)
    return entries


def format_ledger_line(entry: dict, language: str = "en") -> str:
    amount = format_inr(int(entry["amount_paise"]))
    if entry["type"] == "opening":
        return f"Opening {amount}"
    if entry["type"] == "sale":
        date_text = business_date_for(entry["created_at"]).strftime("%d/%m")
        if language == "hi":
            return f"{date_text} बिल #{entry['id']} {amount}"
        if language == "te":
            return f"{date_text} బిల్లు #{entry['id']} {amount}"
        return f"{date_text} sale #{entry['id']} {amount}"
    date_text = business_date_for(entry["created_at"]).strftime("%d/%m")
    method = entry.get("method") or "cash"
    if language == "hi":
        return f"{date_text} जमा {amount} {method}"
    if language == "te":
        return f"{date_text} జమ {amount} {method}"
    return f"{date_text} payment {amount} {method}"
