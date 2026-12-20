"""Assistant conversation, OTP verification, confirmation, and history router."""

from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.db import ConversationTurnModel, CustomerModel, SessionModel, get_db
from backend.dialogue_orchestrator import (
    confirm_pending_action,
    process_user_message,
    resume_after_verification,
)
from voiceguard.policy import (
    get_stepup_remaining,
    get_ttl_remaining,
    refresh_session_expiry,
    reject_forged_client_flags,
    request_demo_otp,
    verify_demo_otp,
)

router = APIRouter(prefix="/api/assistant", tags=["Assistant"])


class SessionCreate(BaseModel):
    customer_id: Optional[str] = "C001"
    preferred_language: str = "auto"


class MessageRequest(BaseModel):
    session_id: str
    text: str


class OtpVerifyRequest(BaseModel):
    session_id: str
    otp_code: str


class ConfirmActionRequest(BaseModel):
    session_id: str
    action_id: Optional[str] = None
    confirmed: bool
    card_last4: Optional[str] = None
    block_mode: Optional[str] = None


@router.post("/session")
def create_assistant_session(req: SessionCreate, db: Session = Depends(get_db)):
    cid = req.customer_id or "C001"
    if not db.query(CustomerModel).filter(CustomerModel.id == cid).first():
        raise HTTPException(status_code=404, detail="Customer not found")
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
def get_assistant_session(session_id: str, db: Session = Depends(get_db)):
    s = db.query(SessionModel).filter(SessionModel.session_id == session_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    s = refresh_session_expiry(db, s)
    return {
        "session_id": s.session_id,
        "customer_id": s.customer_id,
        "auth_state": s.auth_state,
        "detected_language": s.detected_language,
        "active_intent": s.active_intent,
        "ttl_remaining_seconds": get_ttl_remaining(s),
        "stepup_remaining_seconds": get_stepup_remaining(s),
    }


@router.post("/message")
async def send_message(req: MessageRequest, request: Request, db: Session = Depends(get_db)):
    raw = await request.json()
    s = db.query(SessionModel).filter(SessionModel.session_id == req.session_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    forged = reject_forged_client_flags(db, s, raw)
    if forged:
        raise HTTPException(status_code=403, detail=forged)
    if not req.text.strip():
        raise HTTPException(status_code=400, detail="Empty message")
    return process_user_message(db, s, req.text)


@router.post("/request-otp")
async def assistant_request_otp(request: Request, db: Session = Depends(get_db)):
    raw = await request.json()
    sid = raw.get("session_id")
    cid = raw.get("customer_id")
    s = db.query(SessionModel).filter(SessionModel.session_id == sid).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    forged = reject_forged_client_flags(db, s, raw)
    if forged:
        raise HTTPException(status_code=403, detail=forged)
    target_cid = cid or s.customer_id or "C001"
    if not db.query(CustomerModel).filter(CustomerModel.id == target_cid).first():
        raise HTTPException(status_code=404, detail="Customer not found")
    otp, s = request_demo_otp(db, s, target_cid)
    if otp is None:
        raise HTTPException(status_code=423, detail="Session locked")
    return {
        "session_id": s.session_id,
        "customer_id": s.customer_id,
        "auth_state": s.auth_state,
        "demo_otp": otp,
        "note": "Demo OTP shown only on verification panel; never spoken or logged.",
    }


@router.post("/verify-otp")
async def assistant_verify_otp(req: OtpVerifyRequest, request: Request, db: Session = Depends(get_db)):
    raw = await request.json()
    s = db.query(SessionModel).filter(SessionModel.session_id == req.session_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    forged = reject_forged_client_flags(db, s, raw)
    if forged:
        raise HTTPException(status_code=403, detail=forged)
    ok, msg, s = verify_demo_otp(db, s, req.otp_code)
    follow_up = resume_after_verification(db, s) if ok else None
    return {
        "verified": ok,
        "message": msg,
        "session_id": s.session_id,
        "customer_id": s.customer_id,
        "auth_state": s.auth_state,
        "otp_attempts": s.otp_attempts,
        "ttl_remaining_seconds": get_ttl_remaining(s),
        "stepup_remaining_seconds": get_stepup_remaining(s),
        "follow_up_response": follow_up,
    }


@router.post("/confirm-action")
async def assistant_confirm_action(req: ConfirmActionRequest, request: Request, db: Session = Depends(get_db)):
    raw = await request.json()
    s = db.query(SessionModel).filter(SessionModel.session_id == req.session_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    forged = reject_forged_client_flags(db, s, raw)
    if forged:
        raise HTTPException(status_code=403, detail=forged)
    return confirm_pending_action(
        db,
        s,
        action_id=req.action_id,
        confirmed=req.confirmed,
        card_last4=req.card_last4,
        block_mode=req.block_mode,
    )


@router.get("/history")
def conversation_history(limit: int = Query(30, ge=1, le=100), db: Session = Depends(get_db)):
    sessions = db.query(SessionModel).order_by(SessionModel.updated_at.desc()).limit(limit).all()
    out = []
    for s in sessions:
        turns = (
            db.query(ConversationTurnModel)
            .filter(ConversationTurnModel.session_id == s.session_id)
            .order_by(ConversationTurnModel.id.asc())
            .all()
        )
        if not turns:
            continue
        out.append(
            {
                "session_id": s.session_id,
                "customer_id": s.customer_id,
                "auth_state": s.auth_state,
                "detected_language": s.detected_language,
                "created_at": s.created_at.isoformat() if s.created_at else None,
                "turns": [
                    {
                        "id": t.id,
                        "role": t.role,
                        "text": t.text,
                        "detected_language": t.detected_language,
                        "intent": t.intent,
                        "confidence": t.confidence,
                        "pipeline_stage": t.pipeline_stage,
                        "voiceguard_decision": t.voiceguard_decision,
                        "source": t.source,
                        "latency_ms": t.latency_ms,
                        "created_at": t.created_at.isoformat() if t.created_at else None,
                    }
                    for t in turns
                ],
            }
        )
    return {"sessions": out}
