"""Operations Analytics Router — computes real KPIs and charts strictly from SQLite/Audit DB."""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, List

import numpy as np
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.db import (
    AuditRecordModel,
    ConversationTurnModel,
    EscalationTicketModel,
    SessionModel,
    TelemetryEventModel,
    get_db,
)

router = APIRouter(prefix="/api/analytics", tags=["Operations Analytics"])


@router.get("/overview")
def analytics_overview(db: Session = Depends(get_db)):
    total_sessions = db.query(SessionModel).count()
    turns = db.query(ConversationTurnModel).filter(ConversationTurnModel.role == "assistant").all()
    events = db.query(TelemetryEventModel).order_by(TelemetryEventModel.created_at.desc()).all()
    escalations = db.query(EscalationTicketModel).count()
    open_escalations = db.query(EscalationTicketModel).filter(EscalationTicketModel.status != "RESOLVED").count()

    resolved_count = sum(1 for t in turns if t.pipeline_stage == "COMPLETED")
    rejected_count = sum(1 for t in turns if t.pipeline_stage == "REJECTED")
    escalated_turns = sum(1 for t in turns if t.pipeline_stage == "ESCALATED")

    auth_success = sum(1 for e in events if e.event_type == "AUTH_SUCCESS")
    auth_failures = sum(1 for e in events if e.event_type == "AUTH_FAIL")
    api_failures = sum(1 for e in events if e.event_type == "API_FAILURE")
    security_rejections = sum(1 for e in events if e.event_type == "SECURITY_REJECTION")

    latencies = [t.latency_ms for t in turns if t.latency_ms is not None]
    avg_latency_ms = round(float(np.mean(latencies)), 2) if latencies else 0.0
    p50_latency_ms = round(float(np.percentile(latencies, 50)), 2) if latencies else 0.0
    p95_latency_ms = round(float(np.percentile(latencies, 95)), 2) if latencies else 0.0

    lang_counts = Counter(t.detected_language or "en" for t in turns)
    intent_counts = Counter(t.intent or "faq" for t in turns)
    stage_counts = Counter(t.pipeline_stage or "COMPLETED" for t in turns)

    recent_activity: List[Dict[str, Any]] = [
        {
            "id": e.id,
            "session_id": e.session_id,
            "event_type": e.event_type,
            "language": e.language,
            "intent": e.intent,
            "success": e.success,
            "latency_ms": e.latency_ms,
            "details": e.details,
            "timestamp": e.created_at.isoformat() if e.created_at else None,
        }
        for e in events[:25]
    ]

    return {
        "data_label": "LIVE_SQLITE_TELEMETRY",
        "kpis": {
            "total_calls": total_sessions,
            "total_turns": len(turns),
            "resolved_requests": resolved_count,
            "escalations": escalations,
            "open_escalations": open_escalations,
            "failed_auth": auth_failures,
            "auth_success": auth_success,
            "api_failures": api_failures,
            "security_rejections": security_rejections,
            "avg_response_ms": avg_latency_ms,
            "p50_latency_ms": p50_latency_ms,
            "p95_latency_ms": p95_latency_ms,
        },
        "charts": {
            "language_mix": [{"name": k, "value": v} for k, v in lang_counts.items()],
            "intent_categories": [{"name": k, "value": v} for k, v in intent_counts.most_common(10)],
            "resolution_breakdown": [{"name": k, "value": v} for k, v in stage_counts.items()],
            "auth_comparison": [
                {"name": "Verified", "count": auth_success},
                {"name": "Failed OTP", "count": auth_failures},
                {"name": "Security Blocks", "count": security_rejections},
            ],
        },
        "recent_activity": recent_activity,
        "audit_total": db.query(AuditRecordModel).count(),
    }
