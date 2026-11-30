"""Money and quantity primitives.

Money is always stored as integer paise. Quantities are stored as integer
milli-units (1000 milli = 1 kg / litre / packet). This keeps every calculation
exact: no floats ever touch a balance or a line total.

Line total rule: round half up to the nearest paise.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

PAISE_PER_RUPEE = 100
QTY_SCALE = 1000

# Units understood in speech and in the setup forms.
WEIGHT_UNITS = {"kg", "g"}
VOLUME_UNITS = {"litre", "ml"}
COUNT_UNITS = {"packet", "piece", "dozen"}
ALL_UNITS = WEIGHT_UNITS | VOLUME_UNITS | COUNT_UNITS

UNIT_BASE = {
    "kg": "kg",
    "g": "kg",
    "litre": "litre",
    "ml": "litre",
    "packet": "count",
    "piece": "count",
    "dozen": "count",
}


class MoneyError(ValueError):
    """Raised when an amount or quantity is not representable."""


def to_decimal(value: object) -> Decimal:
    try:
        return Decimal(str(value).strip().replace(",", ""))
    except (InvalidOperation, AttributeError) as exc:  # pragma: no cover - defensive
        raise MoneyError(f"Invalid number: {value!r}") from exc


def rupees_to_paise(value: object) -> int:
    """Convert a rupee amount (str/int/float/Decimal) to integer paise."""
    amount = to_decimal(value)
    if amount < 0:
        raise MoneyError("Amount cannot be negative")
    paise = (amount * PAISE_PER_RUPEE).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(paise)


def paise_to_rupees(paise: int) -> Decimal:
    return (Decimal(int(paise)) / PAISE_PER_RUPEE).quantize(Decimal("0.01"))


def paise_to_rupees_float(paise: int) -> float:
    return float(paise_to_rupees(paise))


def units_to_milli(value: object) -> int:
    """Convert a quantity in selling units to integer milli-units."""
    qty = to_decimal(value)
    if qty < 0:
        raise MoneyError("Quantity cannot be negative")
    milli = (qty * QTY_SCALE).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(milli)


def milli_to_units(milli: int) -> Decimal:
    return (Decimal(int(milli)) / QTY_SCALE).normalize()


def qty_label(milli: int, unit: str) -> str:
    value = milli_to_units(milli)
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if not text:
        text = "0"
    return f"{text} {unit}"


def line_total_paise(unit_price_paise: int, qty_milli: int) -> int:
    """Exact half-up line total for price (paise/unit) x qty (milli-units)."""
    if unit_price_paise < 0 or qty_milli < 0:
        raise MoneyError("Price and quantity must be non-negative")
    return (int(unit_price_paise) * int(qty_milli) + QTY_SCALE // 2) // QTY_SCALE


def format_inr(paise: int, *, symbol: bool = True) -> str:
    """Indian digit grouping: ₹1,23,456.50."""
    sign = "-" if paise < 0 else ""
    value = abs(int(paise))
    rupees, fraction = divmod(value, 100)
    digits = str(rupees)
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups: list[str] = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        digits = ",".join(groups + [tail])
    prefix = "₹" if symbol else "Rs "
    return f"{sign}{prefix}{digits}.{fraction:02d}"


def format_qty(milli: int, unit: str, language: str = "en") -> str:
    value = milli_to_units(milli)
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if language == "hi":
        return f"{text} {unit}"
    if language == "te":
        return f"{text} {unit}"
    return f"{text} {unit}"


def pct(part: int, whole: int) -> float:
    if whole <= 0:
        return 0.0
    return round(part * 100.0 / whole, 1)
