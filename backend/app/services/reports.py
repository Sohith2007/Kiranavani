from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Payment, Product, Sale, SaleItem
from ..money import qty_label
from .ledger import business_date_for, ist_today, total_outstanding


def product_snapshot(product: Product) -> dict:
    unit = product.selling_unit if not product.is_loose else product.base_unit
    return {
        "id": product.id,
        "name": product.name,
        "brand": product.brand,
        "pack_label": product.pack_label,
        "selling_unit": product.selling_unit,
        "base_unit": product.base_unit,
        "pack_size_milli": product.pack_size_milli,
        "price_paise": product.price_paise,
        "stock_milli": product.stock_milli,
        "stock": float(product.stock_milli) / 1000,
        "stock_label": qty_label(product.stock_milli, unit),
        "opening_stock_milli": product.opening_stock_milli,
        "low_stock_threshold_milli": product.low_stock_threshold_milli,
        "is_loose": product.is_loose,
        "is_low_stock": product.stock_milli <= product.low_stock_threshold_milli,
        "aliases": [alias.alias for alias in product.aliases],
    }


def sale_snapshot(sale: Sale) -> dict:
    return {
        "id": sale.id,
        "customer_id": sale.customer_id,
        "customer_name": sale.customer.name if sale.customer else None,
        "subtotal_paise": sale.subtotal_paise,
        "paid_paise": sale.paid_paise,
        "credit_paise": sale.credit_paise,
        "payment_method": sale.payment_method,
        "created_at": sale.created_at.replace(tzinfo=None).isoformat() + "Z",
        "business_date": sale.business_date.isoformat(),
        "items": [
            {
                "product_id": item.product_id,
                "name": item.name_snapshot,
                "qty_milli": item.qty_milli,
                "qty_label": qty_label(item.qty_milli, item.unit_label),
                "unit_price_paise": item.unit_price_paise,
                "line_total_paise": item.line_total_paise,
            }
            for item in sale.items
        ],
    }


def low_stock_products(db: Session) -> list[Product]:
    return list(
        db.scalars(
            select(Product)
            .where(Product.is_active.is_(True), Product.stock_milli <= Product.low_stock_threshold_milli)
            .order_by(Product.stock_milli)
        )
    )


def today_report(db: Session, day: date | None = None) -> dict:
    day = day or ist_today()
    sales = list(
        db.scalars(select(Sale).where(Sale.business_date == day).order_by(Sale.created_at.desc()))
    )
    payments = list(
        db.scalars(select(Payment).where(Payment.business_date == day).order_by(Payment.created_at.desc()))
    )
    sales_total = sum(sale.subtotal_paise for sale in sales)
    paid_at_sale = sum(sale.paid_paise for sale in sales)
    khata_collected = sum(payment.amount_paise for payment in payments)
    units_sold = db.scalar(
        select(func.coalesce(func.sum(SaleItem.qty_milli), 0))
        .join(Sale, Sale.id == SaleItem.sale_id)
        .where(Sale.business_date == day)
    ) or 0
    low = low_stock_products(db)
    top_rows = db.execute(
        select(
            SaleItem.name_snapshot,
            func.sum(SaleItem.qty_milli),
            func.sum(SaleItem.line_total_paise),
        )
        .join(Sale, Sale.id == SaleItem.sale_id)
        .where(Sale.business_date == day)
        .group_by(SaleItem.name_snapshot)
        .order_by(func.sum(SaleItem.line_total_paise).desc())
        .limit(5)
    ).all()
    method_rows = db.execute(
        select(
            func.coalesce(Sale.payment_method, "credit"),
            func.sum(Sale.paid_paise),
            func.count(Sale.id),
        )
        .where(Sale.business_date == day)
        .group_by(func.coalesce(Sale.payment_method, "credit"))
    ).all()
    return {
        "date": day.isoformat(),
        "timezone": "Asia/Kolkata",
        "sales_paise": sales_total,
        "sales_count": len(sales),
        "collections_paise": paid_at_sale + khata_collected,
        "collections_at_sale_paise": paid_at_sale,
        "collections_khata_paise": khata_collected,
        "credit_given_paise": sum(sale.credit_paise for sale in sales),
        "outstanding_paise": total_outstanding(db),
        "units_sold_milli": int(units_sold),
        "low_stock": [product_snapshot(product) for product in low],
        "top_items": [
            {
                "name": row[0],
                "qty_milli": int(row[1] or 0),
                "sales_paise": int(row[2] or 0),
            }
            for row in top_rows
        ],
        "payment_breakdown": [
            {"method": row[0], "paid_paise": int(row[1] or 0), "sales_count": int(row[2] or 0)}
            for row in method_rows
        ],
        "recent_sales": [sale_snapshot(sale) for sale in sales[:10]],
        "payments": [
            {
                "id": payment.id,
                "customer_id": payment.customer_id,
                "customer_name": payment.customer.name if payment.customer else None,
                "amount_paise": payment.amount_paise,
                "method": payment.method,
                "created_at": payment.created_at.isoformat() + "Z",
            }
            for payment in payments[:10]
        ],
    }


def range_summary(db: Session, days: int = 7) -> list[dict]:
    """Daily sales and collections for the Today screen chart."""
    days = max(1, min(days, 31))
    end = ist_today()
    start = end - timedelta(days=days - 1)
    sales_rows = db.execute(
        select(
            Sale.business_date,
            func.sum(Sale.subtotal_paise),
            func.count(Sale.id),
            func.sum(Sale.paid_paise),
            func.sum(Sale.credit_paise),
        )
        .where(Sale.business_date >= start, Sale.business_date <= end)
        .group_by(Sale.business_date)
    ).all()
    payment_rows = db.execute(
        select(Payment.business_date, func.sum(Payment.amount_paise))
        .where(Payment.business_date >= start, Payment.business_date <= end)
        .group_by(Payment.business_date)
    ).all()
    sales_map = {row[0]: row for row in sales_rows}
    payment_map = {row[0]: int(row[1] or 0) for row in payment_rows}
    series = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        row = sales_map.get(day)
        sales_total = int(row[1] or 0) if row else 0
        count = int(row[2] or 0) if row else 0
        paid_at_sale = int(row[3] or 0) if row else 0
        credit = int(row[4] or 0) if row else 0
        khata = payment_map.get(day, 0)
        series.append(
            {
                "date": day.isoformat(),
                "sales_paise": sales_total,
                "sales_count": count,
                "collections_paise": paid_at_sale + khata,
                "credit_given_paise": credit,
            }
        )
    return series


def customer_summary(db: Session, customer) -> dict:
    from .ledger import customer_balance

    return {
        "id": customer.id,
        "name": customer.name,
        "detail": customer.detail,
        "phone": customer.phone,
        "opening_balance_paise": customer.opening_balance_paise,
        "balance_paise": customer_balance(db, customer.id),
        "aliases": [alias.alias for alias in customer.aliases],
    }
