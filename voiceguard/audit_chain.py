"""Append-only, SHA-256 hash-chained audit ledger and tamper detection for VoiceGuard."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from backend.db import AuditRecordModel

GENESIS_HASH = "0" * 64


def _normalize_ts(ts: datetime) -> str:
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc).isoformat(timespec="microseconds")


def compute_record_hash(
    *,
    seq_num: int,
    session_id: str,
    customer_id: str,
    intent: str,
    action: str,
    auth_state: str,
    confirmation_state: str,
    authorization_decision: str,
    decision_reason: str,
    api_outcome: str,
    escalation_id: Optional[str],
    prev_hash: str,
    timestamp: datetime,
) -> str:
    """Compute canonical SHA-256 hash over every field in an audit record."""
    payload = {
        "seq_num": seq_num,
        "session_id": session_id,
        "customer_id": customer_id,
        "intent": intent,
        "action": action,
        "auth_state": auth_state,
        "confirmation_state": confirmation_state,
        "authorization_decision": authorization_decision,
        "decision_reason": decision_reason,
        "api_outcome": api_outcome,
        "escalation_id": escalation_id or "",
        "prev_hash": prev_hash,
        "timestamp": _normalize_ts(timestamp),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def append_audit_record(
    db: Session,
    *,
    session_id: str,
    customer_id: str,
    intent: str,
    action: str,
    auth_state: str,
    confirmation_state: str,
    authorization_decision: str,
    decision_reason: str,
    api_outcome: str,
    escalation_id: Optional[str] = None,
) -> AuditRecordModel:
    """Append an immutable, hash-chained audit record to SQLite."""
    last = db.query(AuditRecordModel).order_by(AuditRecordModel.seq_num.desc()).first()
    next_seq = (last.seq_num + 1) if last else 1
    prev_hash = last.record_hash if last else GENESIS_HASH
    ts = datetime.now(timezone.utc)
    clean_reason = (decision_reason or "")[:255]
    clean_outcome = (api_outcome or "")[:64]

    rec_hash = compute_record_hash(
        seq_num=next_seq,
        session_id=session_id,
        customer_id=customer_id or "ANONYMOUS",
        intent=intent,
        action=action,
        auth_state=auth_state,
        confirmation_state=confirmation_state,
        authorization_decision=authorization_decision,
        decision_reason=clean_reason,
        api_outcome=clean_outcome,
        escalation_id=escalation_id,
        prev_hash=prev_hash,
        timestamp=ts,
    )

    rec = AuditRecordModel(
        seq_num=next_seq,
        session_id=session_id,
        customer_id=customer_id or "ANONYMOUS",
        intent=intent,
        action=action,
        auth_state=auth_state,
        confirmation_state=confirmation_state,
        authorization_decision=authorization_decision,
        decision_reason=clean_reason,
        api_outcome=clean_outcome,
        escalation_id=escalation_id,
        prev_hash=prev_hash,
        record_hash=rec_hash,
        timestamp=ts,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def verify_audit_chain(db: Session) -> Dict[str, Any]:
    """Recompute every SHA-256 hash link in audit_records to verify integrity."""
    records: List[AuditRecordModel] = (
        db.query(AuditRecordModel).order_by(AuditRecordModel.seq_num.asc()).all()
    )
    if not records:
        return {
            "intact": True,
            "total_records": 0,
            "verified_records": 0,
            "broken_at_seq": None,
            "head_hash": GENESIS_HASH,
            "reason": "Audit ledger is empty.",
        }

    expected_prev = GENESIS_HASH
    expected_seq = 1
    for rec in records:
        if rec.seq_num != expected_seq:
            return {
                "intact": False,
                "total_records": len(records),
                "verified_records": expected_seq - 1,
                "broken_at_seq": rec.seq_num,
                "head_hash": records[-1].record_hash,
                "reason": f"Sequence gap detected: expected seq {expected_seq}, got {rec.seq_num}.",
            }
        if rec.prev_hash != expected_prev:
            return {
                "intact": False,
                "total_records": len(records),
                "verified_records": expected_seq - 1,
                "broken_at_seq": rec.seq_num,
                "head_hash": records[-1].record_hash,
                "reason": f"Previous hash mismatch at seq {rec.seq_num}.",
            }
        recomputed = compute_record_hash(
            seq_num=rec.seq_num,
            session_id=rec.session_id,
            customer_id=rec.customer_id,
            intent=rec.intent,
            action=rec.action,
            auth_state=rec.auth_state,
            confirmation_state=rec.confirmation_state,
            authorization_decision=rec.authorization_decision,
            decision_reason=rec.decision_reason,
            api_outcome=rec.api_outcome,
            escalation_id=rec.escalation_id,
            prev_hash=rec.prev_hash,
            timestamp=rec.timestamp,
        )
        if recomputed != rec.record_hash:
            return {
                "intact": False,
                "total_records": len(records),
                "verified_records": expected_seq - 1,
                "broken_at_seq": rec.seq_num,
                "head_hash": records[-1].record_hash,
                "reason": f"Content hash tamper detected at seq {rec.seq_num}.",
            }
        expected_prev = rec.record_hash
        expected_seq += 1

    return {
        "intact": True,
        "total_records": len(records),
        "verified_records": len(records),
        "broken_at_seq": None,
        "head_hash": records[-1].record_hash,
        "reason": f"All {len(records)} audit records verified via SHA-256 hash chain.",
    }
