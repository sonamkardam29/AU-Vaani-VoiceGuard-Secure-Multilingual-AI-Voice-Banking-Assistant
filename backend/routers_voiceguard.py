"""VoiceGuard Security Center, Session, Simulated OTP & Audit Integrity REST Router."""

from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.db import AuditRecordModel, CustomerModel, SessionModel, TelemetryEventModel, get_db
from voiceguard.audit_chain import verify_audit_chain
from voiceguard.policy import (
    ACTION_ALLOW_LIST,
    expire_session_now,
    get_stepup_remaining,
    get_ttl_remaining,
    refresh_session_expiry,
    reject_forged_client_flags,
    request_demo_otp,
    verify_demo_otp,
)

router = APIRouter(prefix="/api/voiceguard", tags=["VoiceGuard"])


class CreateSessionRequest(BaseModel):
    customer_id: Optional[str] = "C001"
    preferred_language: str = "auto"


class OtpRequest(BaseModel):
    session_id: str
    customer_id: str


class OtpVerifyRequest(BaseModel):
    session_id: str
    otp_code: str


@router.post("/session")
def create_session(req: CreateSessionRequest, db: Session = Depends(get_db)):
    cid = req.customer_id or "C001"
    if not db.query(CustomerModel).filter(CustomerModel.id == cid).first():
        raise HTTPException(status_code=404, detail=f"Unknown customer: {cid}")
    sid = f"VG-{uuid.uuid4().hex[:10].upper()}"
    lang = "en" if req.preferred_language == "auto" else req.preferred_language
    s = SessionModel(session_id=sid, customer_id=cid, detected_language=lang, auth_state="UNVERIFIED")
    db.add(s)
    db.commit()
    db.refresh(s)
    return {
        "session_id": s.session_id,
        "customer_id": s.customer_id,
        "auth_state": s.auth_state,
        "detected_language": s.detected_language,
        "ttl_remaining_seconds": 0,
        "stepup_remaining_seconds": 0,
    }


@router.get("/session/{session_id}")
def get_session_state(session_id: str, db: Session = Depends(get_db)):
    s = db.query(SessionModel).filter(SessionModel.session_id == session_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    s = refresh_session_expiry(db, s)
    return {
        "session_id": s.session_id,
        "customer_id": s.customer_id,
        "auth_state": s.auth_state,
        "otp_attempts": s.otp_attempts,
        "detected_language": s.detected_language,
        "active_intent": s.active_intent,
        "ttl_remaining_seconds": get_ttl_remaining(s),
        "stepup_remaining_seconds": get_stepup_remaining(s),
        "locked_reason": s.locked_reason,
    }


@router.post("/request-otp")
async def api_request_otp(req: OtpRequest, request: Request, db: Session = Depends(get_db)):
    raw = await request.json()
    s = db.query(SessionModel).filter(SessionModel.session_id == req.session_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    forged = reject_forged_client_flags(db, s, raw)
    if forged:
        raise HTTPException(status_code=403, detail=forged)
    if not db.query(CustomerModel).filter(CustomerModel.id == req.customer_id).first():
        raise HTTPException(status_code=404, detail="Customer not found")

    code, s = request_demo_otp(db, s, req.customer_id)
    if code is None:
        raise HTTPException(status_code=423, detail="Session is locked due to repeated failed attempts.")
    return {
        "session_id": s.session_id,
        "customer_id": s.customer_id,
        "auth_state": s.auth_state,
        "demo_otp": code,
        "note": "Simulated OTP shown ONLY on the separate demo screen. Never spoken, logged, or sent to LLM.",
    }


@router.post("/verify-otp")
async def api_verify_otp(req: OtpVerifyRequest, request: Request, db: Session = Depends(get_db)):
    raw = await request.json()
    s = db.query(SessionModel).filter(SessionModel.session_id == req.session_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    forged = reject_forged_client_flags(db, s, raw)
    if forged:
        raise HTTPException(status_code=403, detail=forged)

    ok, msg, s = verify_demo_otp(db, s, req.otp_code)
    return {
        "verified": ok,
        "message": msg,
        "session_id": s.session_id,
        "customer_id": s.customer_id,
        "auth_state": s.auth_state,
        "otp_attempts": s.otp_attempts,
        "ttl_remaining_seconds": get_ttl_remaining(s),
        "stepup_remaining_seconds": get_stepup_remaining(s),
    }


@router.post("/sessions/{session_id}/expire")
def api_expire_session(session_id: str, db: Session = Depends(get_db)):
    s = db.query(SessionModel).filter(SessionModel.session_id == session_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    s = expire_session_now(db, s)
    return {"session_id": s.session_id, "auth_state": s.auth_state}


@router.get("/policies")
def list_allow_listed_policies():
    return {
        "policies": [
            {
                "action_name": p.action_name,
                "permission_level": p.permission_level,
                "requires_auth": p.requires_auth,
                "requires_stepup": p.requires_stepup,
                "requires_confirmation": p.requires_confirmation,
                "description": p.description,
            }
            for p in ACTION_ALLOW_LIST.values()
        ]
    }


@router.get("/audit")
def list_audit_records(limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)):
    rows = db.query(AuditRecordModel).order_by(AuditRecordModel.seq_num.desc()).limit(limit).all()
    total = db.query(AuditRecordModel).count()
    permitted = db.query(AuditRecordModel).filter(AuditRecordModel.authorization_decision == "PERMITTED").count()
    rejected = db.query(AuditRecordModel).filter(AuditRecordModel.authorization_decision == "REJECTED").count()
    auth_failures = db.query(TelemetryEventModel).filter(TelemetryEventModel.event_type == "AUTH_FAIL").count()
    expirations = db.query(TelemetryEventModel).filter(TelemetryEventModel.event_type == "SESSION_EXPIRED").count()
    integrity = verify_audit_chain(db)
    return {
        "summary": {
            "total_records": total,
            "permitted": permitted,
            "rejected": rejected,
            "auth_failures": auth_failures,
            "expirations": expirations,
            "chain_intact": integrity["intact"],
        },
        "integrity": integrity,
        "records": [
            {
                "seq_num": r.seq_num,
                "session_id": r.session_id,
                "customer_id": r.customer_id,
                "intent": r.intent,
                "action": r.action,
                "auth_state": r.auth_state,
                "confirmation_state": r.confirmation_state,
                "authorization_decision": r.authorization_decision,
                "decision_reason": r.decision_reason,
                "api_outcome": r.api_outcome,
                "escalation_id": r.escalation_id,
                "prev_hash": r.prev_hash,
                "record_hash": r.record_hash,
                "timestamp": r.timestamp.isoformat() if r.timestamp else None,
            }
            for r in rows
        ],
    }


@router.get("/verify-integrity")
def api_verify_integrity(db: Session = Depends(get_db)):
    return verify_audit_chain(db)
