"""Phase 3 tests: Voice capabilities, ASR fallback, TTS OTP redaction, and WebSocket barge-in."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TEST_DB = ROOT / "tests" / "test_phase3.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"

from backend.config import get_settings

get_settings.cache_clear()

from backend.db import Base, get_engine, get_session_factory, seed_database
from backend.main import app


@pytest.fixture(autouse=True)
def reset_db():
    eng = get_engine()
    Base.metadata.drop_all(bind=eng)
    Base.metadata.create_all(bind=eng)
    db = get_session_factory()()
    try:
        seed_database(db, force_reset=True)
    finally:
        db.close()
    yield


client = TestClient(app)


def test_voice_capabilities_and_tts_otp_redaction():
    caps = client.get("/api/voice/capabilities")
    assert caps.status_code == 200
    assert caps.json()["barge_in"] is True

    tts = client.post("/api/voice/synthesize", json={"text": "Your OTP is 123456", "language": "en"})
    assert tts.status_code == 200
    data = tts.json()
    assert "123456" not in data.get("text", "")
    assert "[REDACTED]" in data.get("text", "")


def test_voice_transcribe_graceful_fallback():
    resp = client.post("/api/voice/transcribe", files={"file": ("sample.webm", b"dummy", "audio/webm")})
    assert resp.status_code == 200
    assert "backend" in resp.json()


def test_voice_websocket_utterance_and_barge_in():
    sid = client.post("/api/assistant/session", json={"customer_id": "C001"}).json()["session_id"]
    with client.websocket_connect(f"/ws/voice/{sid}") as ws:
        ws.send_json({"type": "barge_in"})
        stop_msg = ws.receive_json()
        assert stop_msg["type"] == "tts_stop"

        ws.send_json({"type": "utterance", "text": "FD ki interest rate kya hai?"})
        st = ws.receive_json()
        assert st["type"] == "stage"
        st2 = ws.receive_json()
        assert st2["type"] == "stage"
        resp = ws.receive_json()
        assert resp["type"] == "response"
        assert resp["payload"]["intent"] == "fd_rates"
