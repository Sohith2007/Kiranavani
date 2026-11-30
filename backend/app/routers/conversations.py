from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import Conversation, ConversationState
from ..schemas import ConversationCreate, ConversationUpdate, TextTurn
from ..services.catalog import load_products
from ..services.conversations import (
    cancel_pending,
    conversation_snapshot,
    create_conversation,
    handle_turn,
    reset_draft,
)
from ..services.speech import SpeechError, transcribe

router = APIRouter(prefix="/conversations", tags=["conversations"])


def _get_conversation(db: Session, conversation_id: str) -> Conversation:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conversation


def _turn_payload(conversation: Conversation, result: dict) -> dict:
    payload = dict(result)
    payload["conversation_id"] = conversation.id
    payload["language"] = conversation.language
    return payload


@router.post("")
def open_conversation(payload: ConversationCreate, db: Session = Depends(get_db)) -> dict:
    """Resume the session's active checkout, or start a new one.

    One active checkout conversation per browser session is enforced here: a
    committed or failed conversation is closed, and the next POST starts fresh.
    """
    existing = db.scalar(
        select(Conversation)
        .where(Conversation.session_id == payload.session_id)
        .order_by(Conversation.updated_at.desc(), Conversation.created_at.desc())
        .limit(1)
    )
    if existing is not None and existing.state not in {
        ConversationState.COMMITTED,
        ConversationState.FAILED,
    }:
        if existing.language != payload.language:
            existing.language = payload.language
            db.commit()
            db.refresh(existing)
        snapshot = conversation_snapshot(db, existing)
        snapshot["resumed"] = True
        return snapshot

    conversation = create_conversation(db, payload.session_id, payload.language)
    snapshot = conversation_snapshot(db, conversation)
    snapshot["resumed"] = False
    return snapshot


@router.get("/by-session/{session_id}")
def conversation_by_session(session_id: str, db: Session = Depends(get_db)) -> dict:
    conversation = db.scalar(
        select(Conversation)
        .where(Conversation.session_id == session_id)
        .order_by(Conversation.updated_at.desc(), Conversation.created_at.desc())
        .limit(1)
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="No conversation for this session")
    return conversation_snapshot(db, conversation)


@router.get("/{conversation_id}")
def get_conversation(conversation_id: str, db: Session = Depends(get_db)) -> dict:
    return conversation_snapshot(db, _get_conversation(db, conversation_id))


@router.patch("/{conversation_id}")
def update_conversation(
    conversation_id: str, payload: ConversationUpdate, db: Session = Depends(get_db)
) -> dict:
    conversation = _get_conversation(db, conversation_id)
    conversation.language = payload.language
    db.commit()
    db.refresh(conversation)
    return conversation_snapshot(db, conversation)


@router.post("/{conversation_id}/turns")
def text_turn(
    conversation_id: str, payload: TextTurn, db: Session = Depends(get_db)
) -> dict:
    conversation = _get_conversation(db, conversation_id)
    result = handle_turn(db, conversation, payload.text, source="text")
    conversation = _get_conversation(db, conversation_id)
    return _turn_payload(conversation, result)


@router.post("/{conversation_id}/voice")
def voice_turn(
    conversation_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> dict:
    conversation = _get_conversation(db, conversation_id)
    audio = file.file.read(settings.max_audio_bytes + 1)
    if len(audio) > settings.max_audio_bytes:
        raise HTTPException(status_code=413, detail="Audio file is too large")

    keyterms: list[str] = []
    for product in load_products(db):
        keyterms.append(product.name)
        keyterms.extend(alias.alias for alias in product.aliases)
        if len(keyterms) >= 50:
            break
    stt = transcribe(
        audio,
        filename=file.filename or "turn.webm",
        content_type=file.content_type or "audio/webm",
        language=conversation.language,
        keyterms=keyterms[:50],
    )
    result = handle_turn(db, conversation, stt["transcript"], source="voice", stt=stt)
    conversation = _get_conversation(db, conversation_id)
    return _turn_payload(conversation, result)


@router.post("/{conversation_id}/reset")
def reset_conversation(conversation_id: str, db: Session = Depends(get_db)) -> dict:
    conversation = _get_conversation(db, conversation_id)
    result = reset_draft(db, conversation)
    conversation = _get_conversation(db, conversation_id)
    return _turn_payload(conversation, result)


@router.post("/{conversation_id}/cancel-proposal")
def cancel_conversation_proposal(
    conversation_id: str, db: Session = Depends(get_db)
) -> dict:
    conversation = _get_conversation(db, conversation_id)
    result = cancel_pending(db, conversation)
    conversation = _get_conversation(db, conversation_id)
    return _turn_payload(conversation, result)
