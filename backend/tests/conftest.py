"""Shared test fixtures.

The app reads DATABASE_URL at import time, so the test database is configured
before any application module is imported. Every test starts from a clean,
fully seeded demo shop.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
TEST_DB = BACKEND_DIR / "data" / "test_kirana.db"
if TEST_DB.exists():
    TEST_DB.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["AUTO_MIGRATE"] = "false"
os.environ["SEED_DEMO_DATA"] = "false"
os.environ["LLM_PROVIDER"] = "rules"
os.environ["SARVAM_API_KEY"] = ""
os.environ["TTS_ENABLED"] = "false"
os.environ["LOG_LEVEL"] = "WARNING"

sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402

from app import models  # noqa: E402,F401
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_demo_data  # noqa: E402


def reset_database() -> None:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_demo_data(db)


@pytest.fixture(autouse=True)
def seeded_database():
    reset_database()
    yield


@pytest.fixture()
def client(seeded_database):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def db():
    with SessionLocal() as session:
        yield session


def product_by_name(client: TestClient, name: str) -> dict:
    products = client.get("/api/products").json()["products"]
    return next(product for product in products if product["name"] == name)


def customer_by_name(client: TestClient, name: str) -> dict:
    customers = client.get("/api/customers").json()["customers"]
    return next(customer for customer in customers if customer["name"] == name)
