"""Server ASR adapter supporting faster-whisper, OpenAI Whisper API, and browser fallback."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any, Dict, Optional

import httpx

from backend.config import get_settings

try:
    from faster_whisper import WhisperModel  # type: ignore
except Exception:
    WhisperModel = None

_model_cache: Optional[Any] = None


def get_asr_status() -> Dict[str, Any]:
    settings = get_settings()
    if settings.asr_provider in ("auto", "faster_whisper") and WhisperModel is not None:
        return {"active_backend": "faster_whisper", "server_asr_available": True, "languages": ["hi", "en", "hinglish"]}
    if settings.asr_provider == "openai_whisper" and settings.whisper_api_key:
        return {"active_backend": "openai_whisper", "server_asr_available": True, "languages": ["hi", "en", "hinglish"]}
    return {
        "active_backend": "browser_speech_recognition",
        "server_asr_available": False,
        "languages": ["hi-IN", "en-IN"],
        "note": "faster-whisper not installed; using browser Web Speech API with text fallback.",
    }


def transcribe_audio_bytes(audio_bytes: bytes, filename: str = "audio.webm", language_hint: Optional[str] = None) -> Dict[str, Any]:
    settings = get_settings()
    status = get_asr_status()

    if status["active_backend"] == "faster_whisper" and WhisperModel is not None:
        global _model_cache
        if _model_cache is None:
            _model_cache = WhisperModel(settings.whisper_model_size, device="cpu", compute_type="int8")
        with tempfile.NamedTemporaryFile(suffix=Path(filename).suffix or ".webm", delete=True) as tmp:
            tmp.write(audio_bytes)
            tmp.flush()
            lang_arg = "hi" if language_hint == "hi" else ("en" if language_hint == "en" else None)
            segments, info = _model_cache.transcribe(tmp.name, language=lang_arg, vad_filter=True)
            text = " ".join(seg.text.strip() for seg in segments).strip()
            return {"text": text, "language": info.language, "backend": "faster_whisper", "fallback_used": False}

    if status["active_backend"] == "openai_whisper" and settings.whisper_api_key:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {settings.whisper_api_key}"},
                files={"file": (filename, audio_bytes)},
                data={"model": "whisper-1"},
            )
            resp.raise_for_status()
            return {"text": resp.json().get("text", ""), "language": language_hint or "auto", "backend": "openai_whisper", "fallback_used": False}

    return {
        "text": "",
        "language": language_hint or "auto",
        "backend": "browser_speech_recognition",
        "fallback_used": True,
        "message": "Server faster-whisper model unavailable; use browser SpeechRecognition or text input.",
    }
