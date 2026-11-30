"""End-to-end API tests for sales, khata, proposals and reports."""

from __future__ import annotations

from app.money import QTY_SCALE
from tests.conftest import customer_by_name, product_by_name


def open_conversation(client, session_id: str, language: str = "hi") -> dict:
    response = client.post(
        "/api/conversations", json={"session_id": session_id, "language": language}
    )
    assert response.status_code == 200, response.text
    return response.json()


def say(client, conversation_id: str, text: str) -> dict:
    response = client.post(
        f"/api/conversations/{conversation_id}/turns", json={"text": text}
    )
    assert response.status_code == 200, response.text
    return response.json()


def confirm(client, proposal: dict, key: str, version: int | None = None):
    return client.post(
        f"/api/proposals/{proposal['id']}/confirm",
        json={"version": version or proposal["version"], "idempotency_key": key},
    )


def test_cash_sale_end_to_end(client):
    rice_before = product_by_name(client, "Sona Masoori Rice (loose)")
    conversation = open_conversation(client, "sale-cash")

    added = say(
        client,
        conversation["id"],
        "रमेश कुमार के बिल में दो किलो सोना मसूरी चावल और एक अमूल दूध",
    )
    assert added["intent"] == "add_items"
    assert added["state"] == "draft_editing"
    draft = added["draft"]
    assert len(draft["items"]) == 2
    assert draft["subtotal_paise"] == 15200
    assert draft["customer"]["name"] == "Ramesh Kumar"

    paid = say(client, conversation["id"], "पूरा cash मिला")
    assert paid["intent"] == "set_payment"
    assert paid["state"] == "awaiting_confirmation"
    proposal = paid["proposal"]
    assert proposal["kind"] == "sale"
    assert proposal["status"] == "pending"

    stale = confirm(client, proposal, "sale-cash-key", version=proposal["version"] + 1)
    assert stale.status_code == 409
    assert stale.json()["code"] == "stale_proposal"

    committed = confirm(client, proposal, "sale-cash-key")
    assert committed.status_code == 200, committed.text
    result = committed.json()
    assert result["status"] == "committed"
    assert result["subtotal_paise"] == 15200
    assert result["paid_paise"] == 15200
    assert result["credit_paise"] == 0
    assert result["sale_id"]

    replay = confirm(client, proposal, "sale-cash-key")
    assert replay.status_code == 200
    assert replay.json()["sale_id"] == result["sale_id"]

    by_key = client.get("/api/confirmations/sale-cash-key")
    assert by_key.status_code == 200
    assert by_key.json()["sale_id"] == result["sale_id"]

    rice_after = product_by_name(client, "Sona Masoori Rice (loose)")
    assert rice_before["stock_milli"] - rice_after["stock_milli"] == 2 * QTY_SCALE

    today = client.get("/api/reports/today").json()
    assert today["sales_paise"] == 15200
    assert today["sales_count"] == 1
    assert today["collections_paise"] == 15200
    assert today["recent_sales"][0]["customer_name"] == "Ramesh Kumar"

    resumed = open_conversation(client, "sale-cash")
    assert resumed["resumed"] is False
    assert resumed["draft"] is None
    assert resumed["state"] == "idle"


def test_khata_sale_and_later_voice_payment(client):
    ramesh = customer_by_name(client, "Ramesh Yadav")
    conversation = open_conversation(client, "sale-khata", language="hi")

    added = say(
        client,
        conversation["id"],
        "रमेश यादव के बिल में दो किलो सोना मसूरी चावल और एक अमूल दूध",
    )
    assert added["draft"]["subtotal_paise"] == 15200

    credit = say(client, conversation["id"], "पूरा उधार")
    assert credit["intent"] == "set_payment"
    proposal = credit["proposal"]
    assert proposal["kind"] == "sale"
    result = confirm(client, proposal, "khata-sale-key").json()
    assert result["credit_paise"] == 15200
    assert result["paid_paise"] == 0
    assert result["balance_after_paise"] == 15200

    after_sale = client.get(f"/api/customers/{ramesh['id']}").json()
    assert after_sale["balance_paise"] == 15200

    payment_turn = say(
        client, conversation["id"], "रमेश यादव से पचास रुपये cash मिले"
    )
    assert payment_turn["intent"] == "record_payment"
    payment_proposal = payment_turn["proposal"]
    assert payment_proposal["kind"] == "payment"
    payment = confirm(client, payment_proposal, "khata-payment-key").json()
    assert payment["amount_paise"] == 5000
    assert payment["balance_after_paise"] == 10200

    ledger = client.get(f"/api/customers/{ramesh['id']}/ledger").json()
    kinds = [entry["type"] for entry in ledger["entries"]]
    assert "sale" in kinds and "payment" in kinds

    today = client.get("/api/reports/today").json()
    assert today["sales_paise"] == 15200
    assert today["collections_paise"] == 5000
    assert today["collections_khata_paise"] == 5000
    assert today["credit_given_paise"] == 15200


def test_correction_supersedes_pending_confirmation(client):
    rice_before = product_by_name(client, "Sona Masoori Rice (loose)")
    conversation = open_conversation(client, "correction")
    say(client, conversation["id"], "दो किलो सोना मसूरी चावल")
    proposal = say(client, conversation["id"], "पूरा cash मिला")["proposal"]

    corrected = say(client, conversation["id"], "एक अमूल दूध जोड़ो")
    assert corrected["intent"] == "add_items"
    assert corrected["proposal"] is None
    assert corrected["draft"]["version"] > proposal["version"]

    rejected = confirm(client, proposal, "correction-old-key")
    assert rejected.status_code == 409
    assert rejected.json()["code"] in {"proposal_not_pending", "stale_proposal"}

    rice_after = product_by_name(client, "Sona Masoori Rice (loose)")
    assert rice_after["stock_milli"] == rice_before["stock_milli"]
    assert client.get("/api/reports/today").json()["sales_count"] == 0


def test_cancelled_proposal_has_no_side_effects(client):
    rice_before = product_by_name(client, "Sona Masoori Rice (loose)")
    conversation = open_conversation(client, "cancel-proposal")
    say(client, conversation["id"], "दो किलो सोना मसूरी चावल")
    proposal = say(client, conversation["id"], "पूरा cash मिला")["proposal"]

    cancelled = client.post(f"/api/proposals/{proposal['id']}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["cancelled"] is True

    rejected = confirm(client, proposal, "cancel-old-key")
    assert rejected.status_code == 409
    assert rejected.json()["code"] == "proposal_not_pending"

    rice_after = product_by_name(client, "Sona Masoori Rice (loose)")
    assert rice_after["stock_milli"] == rice_before["stock_milli"]
    assert client.get("/api/reports/today").json()["sales_count"] == 0


def test_idempotency_key_cannot_be_reused_for_another_proposal(client):
    conversation = open_conversation(client, "key-reuse")
    say(client, conversation["id"], "दो किलो सोना मसूरी चावल")
    sale = say(client, conversation["id"], "पूरा cash मिला")["proposal"]
    assert confirm(client, sale, "shared-key").status_code == 200

    price = say(
        client, conversation["id"], "सोना मसूरी चावल का रेट 65 रुपये करो"
    )["proposal"]
    assert price["kind"] == "price_change"
    reused = confirm(client, price, "shared-key")
    assert reused.status_code == 409
    assert reused.json()["code"] == "idempotency_key_reused"

    product = product_by_name(client, "Sona Masoori Rice (loose)")
    assert product["price_paise"] == 6200


def test_competing_confirmations_cannot_oversell(client):
    conversation_a = open_conversation(client, "oversell-a")
    say(client, conversation_a["id"], "सौ किलो सोना मसूरी चावल")
    proposal_a = say(client, conversation_a["id"], "पूरा cash मिला")["proposal"]

    conversation_b = open_conversation(client, "oversell-b")
    say(client, conversation_b["id"], "सौ किलो सोना मसूरी चावल")
    proposal_b = say(client, conversation_b["id"], "पूरा cash मिला")["proposal"]

    first = confirm(client, proposal_a, "oversell-a-key")
    assert first.status_code == 200

    second = confirm(client, proposal_b, "oversell-b-key")
    assert second.status_code == 409
    assert second.json()["code"] == "insufficient_stock"
    assert second.json()["available_milli"] == 20 * QTY_SCALE

    today = client.get("/api/reports/today").json()
    assert today["sales_count"] == 1
    assert today["sales_paise"] == 620000


def test_price_and_stock_changes_require_confirmation(client):
    conversation = open_conversation(client, "back-office")
    price = say(
        client, conversation["id"], "सोना मसूरी चावल का रेट 65 रुपये करो"
    )["proposal"]
    assert price["kind"] == "price_change"
    confirmed_price = confirm(client, price, "price-key").json()
    assert confirmed_price["new_price_paise"] == 6500
    assert product_by_name(client, "Sona Masoori Rice (loose)")["price_paise"] == 6500

    receipt = say(
        client, conversation["id"], "सोना मसूरी चावल का स्टॉक दस किलो आया"
    )["proposal"]
    assert receipt["kind"] == "stock_receipt"
    confirmed_receipt = confirm(client, receipt, "receipt-key").json()
    assert confirmed_receipt["stock_after_milli"] == 130 * QTY_SCALE

    adjust = say(
        client, conversation["id"], "सोना मसूरी चावल का स्टॉक पांच किलो सेट करो"
    )["proposal"]
    assert adjust["kind"] == "stock_adjust"
    confirmed_adjust = confirm(client, adjust, "adjust-key").json()
    assert confirmed_adjust["stock_after_milli"] == 5 * QTY_SCALE


def test_duplicate_name_asks_for_clarification_then_resolves(client):
    conversation = open_conversation(client, "duplicate-name")
    ambiguous = say(
        client, conversation["id"], "रमेश के बिल में दो किलो सोना मसूरी चावल"
    )
    assert ambiguous["clarification"] is not None
    options = ambiguous["clarification"]["options"]
    assert {option["name"] for option in options} >= {"Ramesh Kumar", "Ramesh Yadav"}

    yadav = next(option for option in options if option["name"] == "Ramesh Yadav")
    assert yadav["id"]
    resolved = say(client, conversation["id"], "रमेश यादव")
    assert resolved["draft"]["customer"]["name"] == "Ramesh Yadav"
    assert len(resolved["draft"]["items"]) == 1


def test_voice_endpoint_degrades_cleanly_without_sarvam_key(client):
    conversation = open_conversation(client, "voice-off")
    response = client.post(
        f"/api/conversations/{conversation['id']}/voice",
        files={"file": ("turn.webm", b"not really audio", "audio/webm")},
    )
    assert response.status_code == 503
    assert response.json()["code"] == "stt_unavailable"
    assert response.json()["fallback"] == "text"
