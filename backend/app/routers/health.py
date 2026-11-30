from __future__ import annotations

import platform
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import Conversation, Customer, Product, Shop
from ..services.ledger import ist_now
from .setup import demo_status

router = APIRouter(tags=["health"])


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    database = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:  # pragma: no cover - only on broken volume
        database = f"error: {type(exc).__name__}"

    shop = db.scalar(select(Shop).limit(1))
    return {
        "status": "ok" if database == "ok" else "degraded",
        "app": settings.app_name,
        "version": "1.0.0",
        "environment": settings.environment,
        "database": database,
        "shop": shop.name if shop else None,
        "server_time_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "server_time_ist": ist_now().isoformat(),
        "python": platform.python_version(),
        "services": {
            "stt": settings.stt_configured,
            "tts": settings.tts_configured,
            "llm": settings.llm_configured,
        },
        "modes": {
            "interpreter": settings.interpreter_mode,
            "speech": "sarvam" if settings.stt_configured else "text-only",
            "demo": demo_status()["demo_mode"],
        },
        "counts": {
            "products": db.scalar(select(func.count(Product.id)).where(Product.is_active.is_(True))) or 0,
            "customers": db.scalar(select(func.count(Customer.id))) or 0,
            "conversations": db.scalar(select(func.count(Conversation.id))) or 0,
        },
    }
