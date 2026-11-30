from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..demo import SAMPLE_NOTES, SAMPLE_TURNS
from ..models import Customer, Product, Sale, Shop
from ..schemas import ShopUpdate
from ..services.ledger import ist_today

router = APIRouter(prefix="/setup", tags=["setup"])

LANGUAGES = [
    {"code": "hi", "label": "हिन्दी", "english": "Hindi"},
    {"code": "te", "label": "తెలుగు", "english": "Telugu"},
    {"code": "en", "label": "English", "english": "English"},
]


def demo_status() -> dict:
    reasons = []
    if not settings.stt_configured:
        reasons.append("SARVAM_API_KEY is not set: microphone input is off, typed turns still work")
    if not settings.llm_configured:
        reasons.append("LLM_PROVIDER=rules: the built-in multilingual interpreter is used")
    return {
        "demo_mode": bool(reasons),
        "reasons": reasons,
        "interpreter": settings.interpreter_mode,
        "stt": settings.stt_configured,
        "tts": settings.tts_configured,
        "llm": settings.llm_configured,
    }


def get_shop(db: Session) -> Shop:
    shop = db.scalar(select(Shop).limit(1))
    if shop is None:
        shop = Shop(name=settings.demo_shop_name, default_language="hi")
        db.add(shop)
        db.commit()
        db.refresh(shop)
    return shop


def shop_snapshot(shop: Shop) -> dict:
    return {
        "id": shop.id,
        "name": shop.name,
        "address": shop.address,
        "phone": shop.phone,
        "default_language": shop.default_language,
        "timezone": settings.timezone,
        "currency": "INR",
    }


@router.get("")
def setup_overview(db: Session = Depends(get_db)) -> dict:
    shop = get_shop(db)
    today = ist_today()
    return {
        "shop": shop_snapshot(shop),
        "languages": LANGUAGES,
        "services": demo_status(),
        "sample_turns": SAMPLE_TURNS,
        "sample_note": SAMPLE_NOTES,
        "counts": {
            "products": db.scalar(select(func.count(Product.id)).where(Product.is_active.is_(True))) or 0,
            "customers": db.scalar(select(func.count(Customer.id))) or 0,
            "sales_today": db.scalar(select(func.count(Sale.id)).where(Sale.business_date == today)) or 0,
        },
        "money": {"currency": "INR", "stored_as": "integer paise"},
        "limits": {
            "one_shop": True,
            "one_active_checkout_per_session": True,
            "max_audio_bytes": settings.max_audio_bytes,
        },
    }


@router.patch("/shop")
def update_shop(payload: ShopUpdate, db: Session = Depends(get_db)) -> dict:
    shop = get_shop(db)
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(shop, key, value)
    if not shop.name:
        raise HTTPException(status_code=400, detail="Shop name cannot be empty")
    db.commit()
    db.refresh(shop)
    return {"shop": shop_snapshot(shop), "message": "Shop settings saved"}


@router.get("/samples")
def sample_interactions() -> dict:
    return {
        "samples": SAMPLE_TURNS,
        "notes": SAMPLE_NOTES,
        "services": demo_status(),
        "how_to": (
            "Open Sell, type one of these samples and press Send. Every commit asks for an explicit "
            "confirmation first. With SARVAM_API_KEY set, the same turns work through push-to-talk."
        ),
    }
