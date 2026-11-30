"""Application configuration.

Every external service is optional. With no credentials the product still runs
end-to-end in a clearly labelled offline demo mode: text turns use the
deterministic interpreter and the UI falls back to browser speech synthesis.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ROOT_DIR / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "KiranaVani"
    environment: str = "development"
    timezone: str = "Asia/Kolkata"
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'kirana.db').as_posix()}"
    auto_migrate: bool = True
    seed_demo_data: bool = True
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080"

    # Sarvam speech services (Saaras v4 + Bulbul v4 Flash).
    sarvam_api_key: str | None = None
    sarvam_base_url: str = "https://api.sarvam.ai"
    sarvam_stt_model: str = "saaras:v4"
    sarvam_stt_mode: str = "transcribe"
    sarvam_tts_model: str = "bulbul:v4-flash"
    sarvam_tts_speaker_hi: str = "ritu_hi_customer"
    sarvam_tts_speaker_te: str = "kavitha_te_conversation"
    sarvam_tts_speaker_en: str = "simran_en_customer"
    sarvam_timeout_seconds: float = 20.0
    tts_enabled: bool = True

    # Structured command interpretation. "rules" keeps everything local.
    # Any OpenAI-compatible endpoint can be used (OpenAI, Sarvam Token Factory,
    # Groq, Together, vLLM, ...). Credentials never reach the browser.
    llm_provider: str = "rules"  # rules | openai-compatible
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str | None = None
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 12.0
    llm_temperature: float = 0.0

    max_audio_bytes: int = 12 * 1024 * 1024
    demo_shop_name: str = "Sharma Kirana Store"
    log_level: str = "INFO"

    @field_validator("cors_origins")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()

    @property
    def cors_origin_list(self) -> list[str]:
        if self.cors_origins.strip() == "*":
            return ["*"]
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def stt_configured(self) -> bool:
        return bool(self.sarvam_api_key)

    @property
    def tts_configured(self) -> bool:
        return bool(self.sarvam_api_key) and self.tts_enabled

    @property
    def llm_configured(self) -> bool:
        return self.llm_provider == "openai-compatible" and bool(self.llm_api_key and self.llm_model)

    @property
    def interpreter_mode(self) -> str:
        return "llm" if self.llm_configured else "rules"

    @property
    def speech_language_codes(self) -> dict[str, str]:
        return {"hi": "hi-IN", "te": "te-IN", "en": "en-IN"}


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
