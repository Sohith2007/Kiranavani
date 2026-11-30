from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Customer, StockMovement
from ..services.ledger import customer_balance
from ..services.reports import customer_summary, range_summary, today_report

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/today")
def today(db: Session = Depends(get_db), day: date | None = None) -> dict:
    return today_report(db, day)


@router.get("/range")
def range_report(db: Session = Depends(get_db), days: int = Query(default=7, ge=1, le=31)) -> dict:
    series = range_summary(db, days)
    return {
        "days": days,
        "series": series,
        "sales_paise": sum(row["sales_paise"] for row in series),
        "collections_paise": sum(row["collections_paise"] for row in series),
        "sales_count": sum(row["sales_count"] for row in series),
    }


@router.get("/outstanding")
def outstanding(db: Session = Depends(get_db)) -> dict:
    rows = []
    for customer in db.scalars(select(Customer).order_by(Customer.name)):
        balance = customer_balance(db, customer.id)
        if balance > 0:
            rows.append({**customer_summary(db, customer), "balance_paise": balance})
    rows.sort(key=lambda row: row["balance_paise"], reverse=True)
    return {"customers": rows, "total_paise": sum(row["balance_paise"] for row in rows)}


@router.get("/stock-movements")
def stock_movements(
    db: Session = Depends(get_db),
    product_id: int | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> dict:
    statement = select(StockMovement).order_by(
        StockMovement.created_at.desc(), StockMovement.id.desc()
    )
    if product_id is not None:
        statement = statement.where(StockMovement.product_id == product_id)
    movements = list(db.scalars(statement.limit(limit)))
    return {
        "movements": [
            {
                "id": movement.id,
                "product_id": movement.product_id,
                "qty_change_milli": movement.qty_change_milli,
                "balance_after_milli": movement.balance_after_milli,
                "reason": movement.reason,
                "sale_id": movement.sale_id,
                "proposal_id": movement.proposal_id,
                "business_date": movement.business_date.isoformat(),
                "created_at": movement.created_at.isoformat() + "Z",
            }
            for movement in movements
        ]
    }
