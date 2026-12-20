"""Pluggable TTS interface for AU Vaani.

Modes:
- browser (default): delegates speech synthesis to Web Speech API window.speechSynthesis
- local: local Python TTS module placeholder (gTTS / pyttsx3 when configured)
- http: optional external HTTP TTS service configured via TTS_HTTP_URL
"""

from __future__ import annotations

import base64
import io
import re
from typing import Any, Dict

import httpx

from backend.config import get_settings


def _redact_if_otp_like(text: str) -> str:
    """Defense-in-depth: TTS must never speak a 6-digit OTP challenge aloud."""
    if re.search(r"\botp\b", text, re.I) and re.search(r"\b\d{6}\b", text):
        return re.sub(r"\b\d{6}\b", "[REDACTED]", text)
    return text


def get_tts_status() -> Dict[str, Any]:
    settings = get_settings()
    return {
        "provider": settings.tts_provider,
        "browser_default": settings.tts_provider == "browser",
        "http_configured": bool(settings.tts_http_url),
        "barge_in_supported": True,
    }


def synthesize_speech(text: str, language: str = "en") -> Dict[str, Any]:
    settings = get_settings()
    safe_text = _redact_if_otp_like(text)
    voice_lang = "hi-IN" if language in ("hi", "hinglish") else "en-IN"

    if settings.tts_provider == "http" and settings.tts_http_url:
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(settings.tts_http_url, json={"text": safe_text, "language": voice_lang})
                resp.raise_for_status()
                b64 = base64.b64encode(resp.content).decode("ascii")
                return {"mode": "audio_base64", "mime": "audio/mpeg", "audio_base64": b64, "lang": voice_lang, "provider": "http"}
        except Exception:
            pass

    if settings.tts_provider == "local":
        try:
            from gtts import gTTS  # type: ignore

            buf = io.BytesIO()
            tts = gTTS(text=safe_text, lang="hi" if language in ("hi", "hinglish") else "en")
            tts.write_to_fp(buf)
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return {"mode": "audio_base64", "mime": "audio/mpeg", "audio_base64": b64, "lang": voice_lang, "provider": "local_gtts"}
        except Exception:
            pass

    return {
        "mode": "browser_speech_synthesis",
        "text": safe_text,
        "lang": voice_lang,
        "provider": "browser",
    }
