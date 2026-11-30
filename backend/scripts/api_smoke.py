"""End-to-end API smoke test using FastAPI's TestClient."""

from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
DB = BACKEND_DIR / "data" / "api_smoke.db"
if DB.exists():
    DB.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{DB.as_posix()}"
os.environ["AUTO_MIGRATE"] = "false"
os.environ["SEED_DEMO_DATA"] = "true"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def main() -> None:
    with TestClient(app) as client:
        health = client.get("/api/health")
        print("health", health.status_code, health.json()["status"], health.json()["modes"])
        setup = client.get("/api/setup").json()
        print("shop", setup["shop"]["name"], "products", setup["counts"]["products"])

        conv = client.post(
            "/api/conversations", json={"session_id": "api-smoke", "language": "hi"}
        ).json()
        print("conversation", conv["id"], conv["state"])

        turn = client.post(
            f"/api/conversations/{conv['id']}/turns",
            json={"text": "रमेश कुमार के बिल में दो किलो सोना मसूरी चावल और एक अमूल दूध"},
        ).json()
        print("turn", turn["intent"], turn["state"], turn["reply_text"])
        print("draft", turn["draft"]["version"], turn["draft"]["subtotal_paise"])

        turn = client.post(
            f"/api/conversations/{conv['id']}/turns", json={"text": "पूरा cash मिला"}
        ).json()
        print("payment", turn["intent"], turn["proposal"])
        proposal = turn["proposal"]

        confirmed = client.post(
            f"/api/proposals/{proposal['id']}/confirm",
            json={"version": proposal["version"], "idempotency_key": "api-smoke-confirm-1"},
        )
        print("confirm", confirmed.status_code, confirmed.json())
        replay = client.post(
            f"/api/proposals/{proposal['id']}/confirm",
            json={"version": proposal["version"], "idempotency_key": "api-smoke-confirm-1"},
        )
        print("replay", replay.status_code, replay.json()["sale_id"] == confirmed.json()["sale_id"])

        report = client.get("/api/reports/today").json()
        print("today", report["sales_paise"], report["sales_count"], report["collections_paise"])
        print("low stock", len(report["low_stock"]))


if __name__ == "__main__":
    main()
