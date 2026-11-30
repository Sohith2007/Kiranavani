"""Product / customer matching.

Aliases are matched as whole phrases. The longest alias wins, so "fortune oil"
beats the generic "oil". A single span can legitimately map to several products
(two Fortune pack sizes); that is surfaced as ambiguity rather than guessed.

Unit compatibility is part of resolution. "2 kilo chawal" can only be loose
rice, because a 5 kg basmati pack cannot satisfy 2 kg. This is what keeps
clarification useful instead of constant.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal

from ..money import QTY_SCALE, WEIGHT_UNITS, VOLUME_UNITS, milli_to_units, qty_label, units_to_milli
from ..text import fuzzy_token_ratio, normalize, tokens


@dataclass(frozen=True)
class ProductRef:
    id: int
    name: str
    aliases: tuple[str, ...]
    is_loose: bool
    selling_unit: str
    base_unit: str
    pack_size_milli: int | None
    price_paise: int
    stock_milli: int
    low_stock_threshold_milli: int
    pack_label: str = ""
    brand: str | None = None

    @property
    def unit_label(self) -> str:
        if self.is_loose:
            return self.base_unit
        return self.selling_unit

    def stock_text(self) -> str:
        return qty_label(self.stock_milli, self.unit_label)

    def display_name(self) -> str:
        if self.pack_label and self.pack_label.lower() not in self.name.lower():
            return f"{self.name} ({self.pack_label})"
        return self.name


@dataclass(frozen=True)
class CustomerRef:
    id: int
    name: str
    detail: str | None
    aliases: tuple[str, ...]


@dataclass
class Mention:
    start: int
    end: int
    surface: str
    refs: list[ProductRef] = field(default_factory=list)


def product_refs(products) -> list[ProductRef]:
    return [
        ProductRef(
            id=p.id,
            name=p.name,
            aliases=tuple(a.alias for a in p.aliases),
            is_loose=p.is_loose,
            selling_unit=p.selling_unit,
            base_unit=p.base_unit,
            pack_size_milli=p.pack_size_milli,
            price_paise=p.price_paise,
            stock_milli=p.stock_milli,
            low_stock_threshold_milli=p.low_stock_threshold_milli,
            pack_label=p.pack_label or "",
            brand=p.brand,
        )
        for p in products
        if p.is_active
    ]


def customer_refs(customers) -> list[CustomerRef]:
    return [
        CustomerRef(
            id=c.id,
            name=c.name,
            detail=c.detail,
            aliases=tuple(a.alias for a in c.aliases),
        )
        for c in customers
    ]


def _alias_index(refs, kind: str) -> list[tuple[str, object]]:
    index: list[tuple[str, object]] = []
    for ref in refs:
        for alias in ref.aliases:
            normalized = normalize(alias)
            if normalized:
                index.append((normalized, ref))
        normalized_name = normalize(ref.name)
        if normalized_name:
            index.append((normalized_name, ref))
    # Longest first so multi-word aliases take precedence.
    index.sort(key=lambda item: len(item[0]), reverse=True)
    return index


def _find_spans(text: str, refs, kind: str) -> list[Mention]:
    index = _alias_index(refs, kind)
    raw: list[tuple[int, int, str, object]] = []
    for alias, ref in index:
        if not alias:
            continue
        pattern = re.compile(rf"(?<!\w){re.escape(alias)}(?!\w)")
        for match in pattern.finditer(text):
            raw.append((match.start(), match.end(), alias, ref))

    # Greedy longest-first, non-overlapping selection.
    raw.sort(key=lambda item: (item[1] - item[0], -item[0]), reverse=True)
    accepted: list[tuple[int, int]] = []
    for start, end, alias, ref in raw:
        if any(not (end <= s or start >= e) for s, e in accepted):
            continue
        accepted.append((start, end))

    mentions: list[Mention] = []
    for start, end in sorted(accepted):
        surface = text[start:end]
        refs_here = [ref for s, e, alias, ref in raw if s == start and e == end]
        unique: list = []
        for ref in refs_here:
            if ref not in unique:
                unique.append(ref)
        mentions.append(Mention(start=start, end=end, surface=surface, refs=unique))

    # Adjacent aliases for the same product are one mention: "Parle-G" +
    # "biscuits" or "पारले जी" + "बिस्किट" describe one item, not two.
    merged: list[Mention] = []
    for mention in mentions:
        if (
            merged
            and text[merged[-1].end : mention.start].strip() == ""
            and merged[-1].refs == mention.refs
            and mention.refs
        ):
            previous = merged[-1]
            previous.end = mention.end
            previous.surface = text[previous.start : mention.end]
        else:
            merged.append(mention)
    return merged


def product_mentions(text: str, refs: list[ProductRef]) -> list[Mention]:
    return _find_spans(normalize(text), refs, "product")


def customer_mentions(text: str, refs: list[CustomerRef]) -> list[Mention]:
    return _find_spans(normalize(text), refs, "customer")


def search_products(query: str, refs: list[ProductRef], limit: int = 8) -> list[ProductRef]:
    q = normalize(query)
    if not q:
        return []
    scored: dict[int, tuple[float, ProductRef]] = {}
    q_tokens = set(tokens(q))
    for ref in refs:
        best = 0.0
        candidates = list(ref.aliases) + [ref.name]
        for alias in candidates:
            a = normalize(alias)
            if not a:
                continue
            if a == q:
                score = 100 + len(a)
            elif f" {q} " in f" {a} ":
                score = 82 + len(a)
            elif f" {a} " in f" {q} ":
                score = 72 + len(a)
            else:
                a_tokens = set(tokens(a))
                if q_tokens and q_tokens.issubset(a_tokens):
                    score = 60 + len(a)
                elif q_tokens and a_tokens and len(q_tokens & a_tokens) / len(q_tokens | a_tokens) >= 0.5:
                    score = 45 + len(a)
                else:
                    ratio = fuzzy_token_ratio(q, a)
                    score = 40 * ratio if ratio >= 0.84 else 0
            best = max(best, score)
        if best > 0:
            scored[ref.id] = (best, ref)
    ordered = sorted(scored.values(), key=lambda pair: (-pair[0], pair[1].name))
    if not ordered:
        return []
    top = ordered[0][0]
    # Keep only close contenders; prevents a weak fuzzy hit becoming an option.
    return [ref for score, ref in ordered if score >= max(top - 12, 40)][:limit]


def search_customers(query: str, refs: list[CustomerRef], limit: int = 6) -> list[CustomerRef]:
    q = normalize(query)
    if not q:
        return []
    scored: dict[int, tuple[float, CustomerRef]] = {}
    q_tokens = set(tokens(q))
    for ref in refs:
        best = 0.0
        for alias in list(ref.aliases) + [ref.name, ref.detail or ""]:
            a = normalize(alias)
            if not a:
                continue
            if a == q:
                score = 100 + len(a)
            elif f" {q} " in f" {a} ":
                score = 82 + len(a)
            elif f" {a} " in f" {q} ":
                score = 70 + len(a)
            elif q_tokens.issubset(set(tokens(a))):
                score = 55 + len(a)
            else:
                ratio = fuzzy_token_ratio(q, a)
                score = 40 * ratio if ratio >= 0.86 else 0
            best = max(best, score)
        if best > 0:
            scored[ref.id] = (best, ref)
    ordered = sorted(scored.values(), key=lambda pair: (-pair[0], pair[1].name))
    if not ordered:
        return []
    top = ordered[0][0]
    return [ref for score, ref in ordered if score >= top - 10][:limit]


# --- Unit conversion -------------------------------------------------------

UNIT_FACTORS = {
    "kg": ("kg", QTY_SCALE),
    "g": ("kg", 1),
    "litre": ("litre", QTY_SCALE),
    "ml": ("litre", 1),
    "packet": ("count", QTY_SCALE),
    "piece": ("count", QTY_SCALE),
    "dozen": ("count", 12 * QTY_SCALE),
}


def default_unit_for(ref: ProductRef) -> str:
    return ref.unit_label


def convert_quantity(ref: ProductRef, qty: Decimal | int | float, unit: str | None) -> int | None:
    """Return quantity in the product's selling units (milli), or None if the
    requested unit/pack size cannot be expressed exactly."""
    unit = (unit or "").lower()
    if unit not in UNIT_FACTORS:
        unit = default_unit_for(ref)
    base, factor = UNIT_FACTORS[unit]
    requested_milli = units_to_milli(qty) * factor // QTY_SCALE

    if ref.is_loose:
        if base != ref.base_unit:
            return None
        if requested_milli <= 0:
            return None
        return requested_milli

    if base == "count":
        if requested_milli <= 0 or requested_milli % QTY_SCALE != 0:
            return None
        return requested_milli

    # Packaged product measured in weight/volume: convert to whole packs.
    if base != ref.base_unit or not ref.pack_size_milli:
        return None
    if requested_milli <= 0 or requested_milli % ref.pack_size_milli != 0:
        return None
    packs = requested_milli // ref.pack_size_milli
    return packs * QTY_SCALE


def unit_conflict_reason(ref: ProductRef, unit: str | None) -> str | None:
    unit = (unit or "").lower()
    if unit not in UNIT_FACTORS:
        return None
    base = UNIT_FACTORS[unit][0]
    if ref.is_loose:
        if base != ref.base_unit:
            return "unit_mismatch"
        return None
    if base == "count":
        return None
    if not ref.pack_size_milli or base != ref.base_unit:
        return "unit_mismatch"
    return None


@dataclass
class Resolution:
    status: str  # ok | ambiguous | not_found | unit_mismatch
    query: str
    product: ProductRef | None = None
    candidates: list[ProductRef] = field(default_factory=list)
    qty_milli: int = 0
    unit: str | None = None
    unit_label: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "ok" and self.product is not None


def resolve_item(
    query: str,
    qty: Decimal | int | float | None,
    unit: str | None,
    refs: list[ProductRef],
) -> Resolution:
    matches = search_products(query, refs)
    if not matches:
        return Resolution(status="not_found", query=query, unit=unit)

    quantity = qty if qty is not None and qty != "" else 1
    compatible: list[tuple[ProductRef, int]] = []
    for ref in matches:
        converted = convert_quantity(ref, quantity, unit)
        if converted is not None:
            compatible.append((ref, converted))

    if len(compatible) == 1:
        ref, qty_milli = compatible[0]
        return Resolution(
            status="ok",
            query=query,
            product=ref,
            qty_milli=qty_milli,
            unit=unit,
            unit_label=ref.unit_label,
            candidates=[ref],
        )

    if len(compatible) > 1:
        # If unit is unspecified and quantities are identical, still ambiguous.
        return Resolution(
            status="ambiguous",
            query=query,
            candidates=[ref for ref, _ in compatible],
            qty_milli=0,
            unit=unit,
        )

    # Nothing compatible: distinguish unit conflict from "not sold in that pack".
    return Resolution(
        status="unit_mismatch",
        query=query,
        candidates=matches,
        unit=unit,
    )


def describe_product_list(refs: list[ProductRef], language: str = "en") -> str:
    labels = []
    for ref in refs:
        extra = []
        if ref.pack_label:
            extra.append(ref.pack_label)
        if ref.brand and ref.brand.lower() not in ref.name.lower():
            extra.append(ref.brand)
        label = ref.name
        if ref.pack_label and ref.pack_label.lower() not in ref.name.lower():
            label = f"{ref.name} ({ref.pack_label})"
        labels.append(label)
    return ", ".join(labels)


def format_stock(ref: ProductRef, language: str = "en") -> str:
    return qty_label(ref.stock_milli, ref.unit_label)
