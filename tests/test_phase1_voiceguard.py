"""Phase 1 tests: VoiceGuard state machine, allow-list, confirmations, masking, mock bank, and SHA-256 audit hash-chain."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TEST_DB = ROOT / "tests" / "test_phase1.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["DEMO_OTP"] = "123456"

from backend.config import get_settings

get_settings.cache_clear()

from backend.db import AuditRecordModel, Base, CardModel, get_engine, get_session_factory, seed_database
from backend.main import app
from voiceguard.policy import ephemeral_store, rate_limiter


@pytest.fixture(autouse=True)
def reset_db():
    eng = get_engine()
    Base.metadata.drop_all(bind=eng)
    Base.metadata.create_all(bind=eng)
    rate_limiter.clear()
    ephemeral_store.clear()
    db = get_session_factory()()
    try:
        seed_database(db, force_reset=True)
    finally:
        db.close()
    yield


client = TestClient(app)


def _new_session(cid: str = "C001") -> str:
    r = client.post("/api/voiceguard/session", json={"customer_id": cid})
    assert r.status_code == 200
    return r.json()["session_id"]


def _verify_session(sid: str, cid: str = "C001") -> None:
    otp_r = client.post("/api/voiceguard/request-otp", json={"session_id": sid, "customer_id": cid})
    assert otp_r.status_code == 200
    otp = otp_r.json()["demo_otp"]
    ver = client.post("/api/voiceguard/verify-otp", json={"session_id": sid, "otp_code": otp})
    assert ver.status_code == 200
    assert ver.json()["verified"] is True
    assert ver.json()["auth_state"] == "VERIFIED"


def test_vaani_legacy_startup_from_app_dir():
    # Verify vaani/app/main.py imports cleanly as a script/module
    import vaani.app.main as legacy_main

    assert legacy_main.app.title == "AU Vaani + VoiceGuard prototype"


def test_auth_states_failed_locked_and_expiry():
    sid = _new_session("C002")
    client.post("/api/voiceguard/request-otp", json={"session_id": sid, "customer_id": "C002"})

    r1 = client.post("/api/voiceguard/verify-otp", json={"session_id": sid, "otp_code": "000000"}).json()
    assert r1["verified"] is False
    assert r1["auth_state"] == "FAILED"

    r2 = client.post("/api/voiceguard/verify-otp", json={"session_id": sid, "otp_code": "000000"}).json()
    assert r2["auth_state"] == "FAILED"

    r3 = client.post("/api/voiceguard/verify-otp", json={"session_id": sid, "otp_code": "000000"}).json()
    assert r3["auth_state"] == "LOCKED"

    # Correct OTP cannot unlock a LOCKED session
    r4 = client.post("/api/voiceguard/verify-otp", json={"session_id": sid, "otp_code": "123456"}).json()
    assert r4["verified"] is False
    assert r4["auth_state"] == "LOCKED"

    # Expiry invalidates VERIFIED session
    sid2 = _new_session("C003")
    _verify_session(sid2, "C003")
    exp = client.post(f"/api/voiceguard/sessions/{sid2}/expire")
    assert exp.status_code == 200
    assert exp.json()["auth_state"] == "SESSION_EXPIRED"
    assert client.get(f"/api/banking/balance?session_id={sid2}").status_code == 401


def test_cross_customer_forged_flag_and_replay_rejected():
    sid = _new_session("C001")
    _verify_session(sid, "C001")

    # Cross-customer access denied
    assert client.get(f"/api/banking/balance?session_id={sid}&customer_id=C002").status_code == 403

    # Forged client verified flag rejected & audited
    forged = client.post(
        "/api/banking/card/block?explicit_confirmed=true",
        json={"session_id": sid, "card_last4": "4821", "verified": True},
    )
    assert forged.status_code == 403

    # Missing explicit confirmation rejected
    unconfirmed = client.post(
        "/api/banking/card/block?explicit_confirmed=false",
        json={"session_id": sid, "card_last4": "4821", "block_mode": "TEMPORARY"},
    )
    assert unconfirmed.status_code == 403

    # Single-use confirmation nonce prevents replay
    nonce = ephemeral_store.issue_confirmation_nonce(sid, {"action": "banking_card_block"})
    ok_block = client.post(
        "/api/banking/card/block?explicit_confirmed=true",
        json={"session_id": sid, "card_last4": "4821", "block_mode": "TEMPORARY", "confirmation_nonce": nonce},
    )
    assert ok_block.status_code == 200
    assert ok_block.json()["new_card_status"] == "TEMP_BLOCKED"

    replay = client.post(
        "/api/banking/card/block?explicit_confirmed=true",
        json={"session_id": sid, "card_last4": "4821", "block_mode": "TEMPORARY", "confirmation_nonce": nonce},
    )
    assert replay.status_code == 403


def test_mock_bank_api_failure_and_state_unchanged():
    sid = _new_session("C001")
    _verify_session(sid, "C001")
    client.post("/api/banking/simulate-failure", json={"fail_next_banking_call": True})
    fail_resp = client.post(
        "/api/banking/card/block?explicit_confirmed=true",
        json={"session_id": sid, "card_last4": "4821", "block_mode": "PERMANENT"},
    )
    assert fail_resp.status_code == 503
    db = get_session_factory()()
    card = db.query(CardModel).filter(CardModel.customer_id == "C001", CardModel.card_last4 == "4821").first()
    assert card.status == "ACTIVE"
    db.close()


def test_audit_hash_chain_and_tamper_detection_and_no_otp_leak():
    sid = _new_session("C001")
    _verify_session(sid, "C001")
    client.get(f"/api/banking/balance?session_id={sid}")

    audit = client.get("/api/voiceguard/audit").json()
    assert audit["integrity"]["intact"] is True
    assert audit["integrity"]["total_records"] >= 3
    # Ensure secret OTP is never stored in audit records
    assert "123456" not in str(audit["records"])

    # Tamper with record in SQLite and verify tamper detection triggers
    db = get_session_factory()()
    rec = db.query(AuditRecordModel).order_by(AuditRecordModel.seq_num.desc()).first()
    rec.decision_reason = "TAMPERED_BY_ATTACKER"
    db.add(rec)
    db.commit()
    db.close()

    tampered = client.get("/api/voiceguard/verify-integrity").json()
    assert tampered["intact"] is False
    assert tampered["broken_at_seq"] is not None
