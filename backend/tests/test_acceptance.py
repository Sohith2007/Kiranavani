"""The PRD acceptance gate: 15 scenarios per language, >= 90% accuracy.

The same deterministic interpreter used in offline demo mode is exercised here,
so this test fails the build if a language regresses.
"""

from __future__ import annotations

import importlib.util
import json
from collections import defaultdict
from pathlib import Path

from app.services.catalog import load_customer_refs, load_product_refs

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
SCENARIOS = ROOT_DIR / "samples" / "acceptance_scenarios.json"
THRESHOLD = 90.0


def _load_runner():
    spec = importlib.util.spec_from_file_location(
        "run_acceptance", BACKEND_DIR / "scripts" / "run_acceptance.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_acceptance_scenarios_meet_threshold(db):
    runner = _load_runner()
    data = json.loads(SCENARIOS.read_text(encoding="utf-8"))
    scenarios = data["scenarios"]
    assert len(scenarios) == 45

    products = load_product_refs(db)
    customers = load_customer_refs(db)
    stats = defaultdict(lambda: {"total": 0, "intent": 0, "entity": 0, "both": 0})
    failures = []

    for scenario in scenarios:
        language = scenario["language"]
        ok, errors = runner._check_scenario(scenario, products, customers)
        command = runner.interpret(
            scenario["text"],
            language=language,
            state="draft_editing" if scenario.get("draft_products") else "idle",
            draft_product_ids={
                runner._product_id(name, products)
                for name in scenario.get("draft_products", [])
            },
            products=products,
            customers=customers,
        )
        stats[language]["total"] += 1
        stats[language]["intent"] += int(command.intent == scenario["intent"])
        stats[language]["entity"] += int(not errors)
        stats[language]["both"] += int(ok)
        if not ok:
            failures.append((scenario["id"], command.intent, errors))

    assert not failures, failures
    for language in ("hi", "te", "en"):
        row = stats[language]
        assert row["total"] == 15
        assert 100.0 * row["intent"] / row["total"] >= THRESHOLD
        assert 100.0 * row["entity"] / row["total"] >= THRESHOLD
        assert 100.0 * row["both"] / row["total"] >= THRESHOLD
