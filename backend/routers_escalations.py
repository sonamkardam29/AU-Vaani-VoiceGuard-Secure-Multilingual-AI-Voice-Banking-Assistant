"""Human Escalation Center REST Router."""

from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.db import EscalationTicketModel, get_db, utcnow

router = APIRouter(prefix="/api/escalations", tags=["Human Escalations"])


class ResolveTicketRequest(BaseModel):
    status: str = "RESOLVED"
    agent_notes: Optional[str] = None


@router.get("")
def list_escalations(db: Session = Depends(get_db)):
    tickets = db.query(EscalationTicketModel).order_by(EscalationTicketModel.created_at.desc()).all()
    return {
        "tickets": [
            {
                "ticket_id": t.ticket_id,
                "session_id": t.session_id,
                "customer_id": t.customer_id,
                "customer_name": t.customer_name,
                "intent": t.intent,
                "language": t.language,
                "auth_state": t.auth_state,
                "urgency": t.urgency,
                "reason": t.reason,
                "summary": t.summary,
                "recent_turns": json.loads(t.recent_turns_json or "[]"),
                "status": t.status,
                "agent_notes": t.agent_notes,
                "created_at": t.created_at.isoformat() if t.created_at else None,
                "resolved_at": t.resolved_at.isoformat() if t.resolved_at else None,
            }
            for t in tickets
        ]
    }


@router.post("/{ticket_id}/resolve")
def resolve_escalation(ticket_id: str, req: ResolveTicketRequest, db: Session = Depends(get_db)):
    t = db.query(EscalationTicketModel).filter(EscalationTicketModel.ticket_id == ticket_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    t.status = req.status
    t.agent_notes = req.agent_notes
    if req.status == "RESOLVED":
        t.resolved_at = utcnow()
    db.add(t)
    db.commit()
    db.refresh(t)
    return {
        "ticket_id": t.ticket_id,
        "status": t.status,
        "agent_notes": t.agent_notes,
        "resolved_at": t.resolved_at.isoformat() if t.resolved_at else None,
    }
