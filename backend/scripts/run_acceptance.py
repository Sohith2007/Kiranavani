"""Run the 45 acceptance scenarios and report intent/entity accuracy.

Usage (from backend/):
    ..\\.venv\\Scripts\\python.exe scripts\\run_acceptance.py
    ..\\.venv\\Scripts\\python.exe scripts\\run_acceptance.py --json ..\\samples\\acceptance_report.json

The rules interpreter is the offline source of truth, so this measures the same
path used without any API credentials. Exits non-zero if any language falls
below the 90% acceptance threshold.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.db import Base  # noqa: E402
from app.models import Customer  # noqa: E402
from app.seed import seed_demo_data  # noqa: E402
from app.services.catalog import load_customer_refs, load_product_refs  # noqa: E402
from app.services.interpreter import interpret  # noqa: E402
from app.services.matching import resolve_item, search_customers, search_products  # noqa: E402
from app.text import normalize  # noqa: E402

THRESHOLD = 90.0


def _product_id(name: str, products) -> int:
    target = normalize(name)
    for ref in products:
        if normalize(ref.name) == target:
            return ref.id
    matches = search_products(name, products)
    if len(matches) == 1:
        return matches[0].id
    raise KeyError(f"Expected product not found or ambiguous: {name}")


def _customer_name(query: str | None, customers) -> str | None:
    if not query:
        return None
    matches = search_customers(query, customers)
    if len(matches) == 1:
        return matches[0].name
    return None


def _check_items(expected_items, command, products) -> list[str]:
    errors: list[str] = []
    actual_items = command.items
    if len(actual_items) != len(expected_items):
        errors.append(f"expected {len(expected_items)} item(s), got {len(actual_items)}")
    for index, expected in enumerate(expected_items):
        if index >= len(actual_items):
            break
        actual = actual_items[index]
        expected_id = _product_id(expected["product"], products)
        resolution = resolve_item(actual.product_query, actual.quantity, actual.unit, products)
        if resolution.status != "ok" or resolution.product is None:
            errors.append(f"item {index + 1} unresolved: {actual.product_query!r} ({resolution.status})")
        elif resolution.product.id != expected_id:
            errors.append(
                f"item {index + 1} product {resolution.product.name!r} != {expected['product']!r}"
            )
        if "quantity" in expected:
            actual_qty = actual.quantity if actual.quantity is not None else Decimal(1)
            if Decimal(str(actual_qty)) != Decimal(str(expected["quantity"])):
                errors.append(
                    f"item {index + 1} qty {actual_qty} != {expected['quantity']}"
                )
        if "unit" in expected and (actual.unit or "") != expected["unit"]:
            errors.append(f"item {index + 1} unit {actual.unit!r} != {expected['unit']!r}")
    return errors


def _check_scenario(scenario: dict, products, customers) -> tuple[bool, list[str]]:
    language = scenario["language"]
    draft_ids = {
        _product_id(name, products) for name in scenario.get("draft_products", [])
    }
    command = interpret(
        scenario["text"],
        language=language,
        state="draft_editing" if draft_ids else "idle",
        draft_product_ids=draft_ids,
        products=products,
        customers=customers,
    )
    errors: list[str] = []
    intent_ok = command.intent == scenario["intent"]
    if not intent_ok:
        errors.append(f"intent {command.intent!r} != {scenario['intent']!r}")

    expect = scenario.get("expect", {})
    if "customer" in expect:
        actual = _customer_name(command.customer_query, customers)
        if actual != expect["customer"]:
            errors.append(f"customer {actual!r} != {expect['customer']!r}")
    if "items" in expect:
        errors.extend(_check_items(expect["items"], command, products))
    if "product" in expect:
        expected_id = _product_id(expect["product"], products)
        resolution = resolve_item(
            command.product_query or "",
            command.quantity if command.quantity is not None else 1,
            command.unit,
            products,
        )
        if resolution.status != "ok" or resolution.product is None:
            errors.append(f"product unresolved: {command.product_query!r} ({resolution.status})")
        elif resolution.product.id != expected_id:
            errors.append(f"product {resolution.product.name!r} != {expect['product']!r}")
        if "quantity" in expect:
            actual_qty = command.quantity if command.quantity is not None else Decimal(1)
            if Decimal(str(actual_qty)) != Decimal(str(expect["quantity"])):
                errors.append(f"quantity {actual_qty} != {expect['quantity']}")
        if "unit" in expect and (command.unit or "") != expect["unit"]:
            errors.append(f"unit {command.unit!r} != {expect['unit']!r}")
    if "amount_paise" in expect and command.amount_paise != expect["amount_paise"]:
        errors.append(f"amount {command.amount_paise} != {expect['amount_paise']}")
    if "method" in expect and command.method != expect["method"]:
        errors.append(f"method {command.method!r} != {expect['method']!r}")
    if "price_paise" in expect and command.price_paise != expect["price_paise"]:
        errors.append(f"price {command.price_paise} != {expect['price_paise']}")
    if "payment" in expect:
        payment = command.payment
        if payment is None:
            errors.append("payment missing")
        else:
            for key, value in expect["payment"].items():
                actual = getattr(payment, key, None)
                if actual != value:
                    errors.append(f"payment.{key} {actual!r} != {value!r}")

    return intent_ok and not errors, errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--json",
        default=str(ROOT_DIR / "samples" / "acceptance_report.json"),
        help="Where to write the machine-readable report",
    )
    args = parser.parse_args()

    scenarios_path = ROOT_DIR / "samples" / "acceptance_scenarios.json"
    data = json.loads(scenarios_path.read_text(encoding="utf-8"))
    scenarios = data["scenarios"]

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    with Session() as db:
        seed_demo_data(db)
        products = load_product_refs(db)
        customers = load_customer_refs(db)

    stats: dict[str, dict[str, int]] = defaultdict(
        lambda: {"total": 0, "intent_ok": 0, "entity_ok": 0, "both_ok": 0}
    )
    failures = []
    results = []
    for scenario in scenarios:
        language = scenario["language"]
        draft_ids = {
            _product_id(name, products) for name in scenario.get("draft_products", [])
        }
        command = interpret(
            scenario["text"],
            language=language,
            state="draft_editing" if draft_ids else "idle",
            draft_product_ids=draft_ids,
            products=products,
            customers=customers,
        )
        intent_ok = command.intent == scenario["intent"]
        ok, errors = _check_scenario(scenario, products, customers)
        entity_ok = not errors
        stats[language]["total"] += 1
        stats[language]["intent_ok"] += int(intent_ok)
        stats[language]["entity_ok"] += int(entity_ok)
        stats[language]["both_ok"] += int(ok)
        results.append(
            {
                "id": scenario["id"],
                "language": language,
                "intent_ok": intent_ok,
                "entity_ok": entity_ok,
                "actual_intent": command.intent,
                "errors": errors,
            }
        )
        if not ok:
            failures.append((scenario, command, errors))

    print(f"KiranaVani acceptance: {len(scenarios)} scenarios\n")
    report = {"threshold_percent": THRESHOLD, "languages": {}, "results": results}
    overall = {"total": 0, "intent_ok": 0, "entity_ok": 0, "both_ok": 0}
    for language in ("hi", "te", "en"):
        row = stats[language]
        overall["total"] += row["total"]
        for key in ("intent_ok", "entity_ok", "both_ok"):
            overall[key] += row[key]
        intent_pct = 100.0 * row["intent_ok"] / row["total"] if row["total"] else 0.0
        entity_pct = 100.0 * row["entity_ok"] / row["total"] if row["total"] else 0.0
        both_pct = 100.0 * row["both_ok"] / row["total"] if row["total"] else 0.0
        print(
            f"  {language}: intent {row['intent_ok']}/{row['total']} ({intent_pct:.1f}%) | "
            f"entities {row['entity_ok']}/{row['total']} ({entity_pct:.1f}%) | "
            f"both {row['both_ok']}/{row['total']} ({both_pct:.1f}%)"
        )
        report["languages"][language] = {
            "total": row["total"],
            "intent_correct": row["intent_ok"],
            "intent_accuracy_percent": round(intent_pct, 1),
            "entity_correct": row["entity_ok"],
            "entity_accuracy_percent": round(entity_pct, 1),
            "both_correct": row["both_ok"],
            "both_accuracy_percent": round(both_pct, 1),
        }
    overall_intent = 100.0 * overall["intent_ok"] / overall["total"]
    overall_entity = 100.0 * overall["entity_ok"] / overall["total"]
    overall_both = 100.0 * overall["both_ok"] / overall["total"]
    print(
        f"  all: intent {overall_intent:.1f}% | entities {overall_entity:.1f}% | "
        f"both {overall_both:.1f}%"
    )
    report["overall"] = {
        "total": overall["total"],
        "intent_accuracy_percent": round(overall_intent, 1),
        "entity_accuracy_percent": round(overall_entity, 1),
        "both_accuracy_percent": round(overall_both, 1),
    }

    if failures:
        print("\nFailures:")
        for scenario, command, errors in failures:
            print(f"  {scenario['id']} [{scenario['language']}] {scenario['text']}")
            print(f"    actual intent: {command.intent}")
            for error in errors:
                print(f"    - {error}")

    Path(args.json).parent.mkdir(parents=True, exist_ok=True)
    Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nReport written to {args.json}")

    failed_languages = [
        language
        for language, row in stats.items()
        if row["total"]
        and (
            100.0 * row["intent_ok"] / row["total"] < THRESHOLD
            or 100.0 * row["entity_ok"] / row["total"] < THRESHOLD
        )
    ]
    return 1 if failed_languages else 0


if __name__ == "__main__":
    raise SystemExit(main())
