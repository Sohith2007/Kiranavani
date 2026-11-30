"""Sarvam speech services: Saaras v4 (STT) and Bulbul v4 Flash (TTS).

Audio is processed in memory and never persisted. Without SARVAM_API_KEY the
endpoints return a clear 503 and the UI falls back to typed turns plus browser
speech synthesis.
"""

from __future__ import annotations

import base64
import json
import logging

import httpx

from ..config import settings

logger = logging.getLogger(__name__)

LANGUAGE_CODES = {"hi": "hi-IN", "te": "te-IN", "en": "en-IN"}
SPEAKERS = {
    "hi": lambda: settings.sarvam_tts_speaker_hi,
    "te": lambda: settings.sarvam_tts_speaker_te,
    "en": lambda: settings.sarvam_tts_speaker_en,
}


class SpeechError(Exception):
    def __init__(self, message: str, *, code: str = "speech_error", status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class SpeechUnavailable(SpeechError):
    def __init__(self, message: str = "Speech service is not configured"):
        super().__init__(message, code="stt_unavailable", status_code=503)


def language_code(language: str) -> str:
    return LANGUAGE_CODES.get(language, "hi-IN")


def transcribe(
    audio: bytes,
    *,
    filename: str,
    content_type: str,
    language: str,
    keyterms: list[str] | None = None,
) -> dict:
    if not settings.sarvam_api_key:
        raise SpeechUnavailable()
    if not audio:
        raise SpeechError("Empty audio upload", code="empty_audio", status_code=400)
    if len(audio) > settings.max_audio_bytes:
        raise SpeechError("Audio file is too large", code="audio_too_large", status_code=413)

    data = {
        "model": settings.sarvam_stt_model,
        "mode": settings.sarvam_stt_mode,
        "language_code": language_code(language),
    }
    if keyterms:
        clean = [term[:64] for term in keyterms if term][:50]
        if clean:
            data["keyterms"] = json.dumps(clean, ensure_ascii=False)

    headers = {"api-subscription-key": settings.sarvam_api_key}
    try:
        with httpx.Client(timeout=settings.sarvam_timeout_seconds) as client:
            response = client.post(
                settings.sarvam_base_url.rstrip("/") + "/speech-to-text",
                headers=headers,
                data=data,
                files={"file": (filename or "turn.webm", audio, content_type or "audio/webm")},
            )
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPStatusError as exc:
        detail = exc.response.text[:300]
        logger.warning("Sarvam STT error %s: %s", exc.response.status_code, detail)
        raise SpeechError(
            "Speech recognition failed. Please try again or type the command.",
            code="stt_failed",
            status_code=502,
        ) from exc
    except httpx.HTTPError as exc:
        logger.warning("Sarvam STT network error: %s", exc)
        raise SpeechError(
            "Speech recognition service is unreachable. Please type the command.",
            code="stt_unreachable",
            status_code=502,
        ) from exc

    transcript = (payload.get("transcript") or "").strip()
    if not transcript:
        raise SpeechError(
            "I could not hear any words. Please try again.",
            code="empty_transcript",
            status_code=422,
        )
    return {
        "transcript": transcript,
        "language_code": payload.get("language_code"),
        "request_id": payload.get("request_id"),
        "provider": "sarvam",
        "model": settings.sarvam_stt_model,
    }


def synthesize(text: str, language: str) -> tuple[bytes, str]:
    if not settings.sarvam_api_key or not settings.tts_enabled:
        raise SpeechError("Speech synthesis is not configured", code="tts_unavailable", status_code=503)
    if not text.strip():
        raise SpeechError("Nothing to speak", code="empty_text", status_code=400)

    speaker = SPEAKERS.get(language, SPEAKERS["hi"])()
    payload = {
        "text": text[:2400],
        "language_code": language_code(language),
        "speaker": speaker,
        "model": settings.sarvam_tts_model,
        "enable_preprocessing": True,
        "output_audio_codec": "wav",
    }
    headers = {
        "api-subscription-key": settings.sarvam_api_key,
        "Content-Type": "application/json",
    }
    url = settings.sarvam_base_url.rstrip("/") + "/text-to-speech"
    try:
        with httpx.Client(timeout=settings.sarvam_timeout_seconds) as client:
            response = client.post(url, headers=headers, json=payload)
            if response.status_code == 400 and "speaker" in response.text.lower():
                # Model-specific default speaker as a safe fallback.
                payload["speaker"] = "shubh_enhi_ads" if settings.sarvam_tts_model == "bulbul:v4-flash" else "shubh"
                response = client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPStatusError as exc:
        logger.warning("Sarvam TTS error %s: %s", exc.response.status_code, exc.response.text[:300])
        raise SpeechError("Speech playback failed", code="tts_failed", status_code=502) from exc
    except httpx.HTTPError as exc:
        logger.warning("Sarvam TTS network error: %s", exc)
        raise SpeechError("Speech playback service is unreachable", code="tts_unreachable", status_code=502) from exc

    audios = data.get("audios") or []
    if not audios:
        raise SpeechError("Speech service returned no audio", code="tts_empty", status_code=502)
    return base64.b64decode(audios[0]), "audio/wav"


def audio_base64(audio: bytes) -> str:
    return base64.b64encode(audio).decode("ascii")
