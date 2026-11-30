from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import TTSRequest
from ..services.speech import synthesize

router = APIRouter(prefix="/speech", tags=["speech"])


@router.post("/tts")
def text_to_speech(payload: TTSRequest, db: Session = Depends(get_db)) -> Response:
    """Sarvam Bulbul playback. The browser falls back to speechSynthesis on 503."""
    audio, media_type = synthesize(payload.text, payload.language)
    return Response(
        content=audio,
        media_type=media_type,
        headers={"Cache-Control": "no-store"},
    )
