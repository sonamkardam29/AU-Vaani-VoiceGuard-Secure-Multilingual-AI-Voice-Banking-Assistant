"""Runtime configuration for AU Vaani + VoiceGuard."""

from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    app_name: str = "AU Vaani + VoiceGuard"
    app_env: str = "development"
    host: str = "0.0.0.0"
    port: int = 8000

    database_url: str = f"sqlite:///{(ROOT_DIR / 'au_vaani.db').as_posix()}"

    # VoiceGuard Security Settings
    demo_otp: str = ""  # empty = random 6-digit OTP; set DEMO_OTP=123456 for deterministic demo
    session_ttl_seconds: int = 300
    stepup_seconds: int = 120
    max_otp_attempts: int = 3
    rate_limit_window_seconds: int = 60
    rate_limit_max_requests: int = 40

    # LLM Adapter (defaults to offline rule-based fallback; zero API key required)
    llm_provider: str = "fallback"  # fallback | gemini | openai
    llm_api_key: str = ""
    llm_model: str = ""
    llm_base_url: str = ""

    # Voice (ASR + TTS)
    asr_provider: str = "auto"  # auto | faster_whisper | openai_whisper | browser
    whisper_model_size: str = "base"
    whisper_api_key: str = ""
    tts_provider: str = "browser"  # browser | local | http
    tts_http_url: str = ""

    # RAG
    rag_backend: str = "auto"  # auto | faiss | tfidf
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000"

    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
