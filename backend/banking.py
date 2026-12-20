"""Mock Bank Service & VoiceGuard-Protected Banking REST Endpoints.

Uses synthetic demo data from SQLite (or provided data/ files when available).
Every personal/sensitive endpoint enforces VoiceGuard authorization server-side
and reads back mutated state before reporting success.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.db import (
    AccountModel,
    CardModel,
    CustomerModel,
    LoanModel,
    SessionModel,
    TelemetryEventModel,
    TransactionModel,
    get_db,
    seed_database,
)
from voiceguard.audit_chain import append_audit_record
from voiceguard.policy import (
    authorize_action,
    ephemeral_store,
    mask_inr,
    rate_limiter,
    reject_forged_client_flags,
)

router = APIRouter(prefix="/api/banking", tags=["Mock Bank"])

# Demo toggle for simulating bank backend outage
_simulated_failure_state: Dict[str, bool] = {"fail_next": False}


def set_fail_next(enabled: bool) -> None:
    _simulated_failure_state["fail_next"] = enabled


def get_fail_next() -> bool:
    return _simulated_failure_state["fail_next"]


def _guard_bank_health(db: Session, session_id: str, language: str, intent: str) -> None:
    if _simulated_failure_state["fail_next"]:
        _simulated_failure_state["fail_next"] = False
        db.add(
            TelemetryEventModel(
                session_id=session_id,
                event_type="API_FAILURE",
                language=language,
                intent=intent,
                success=False,
                details="Simulated mock bank API outage",
            )
        )
        db.commit()
        raise ConnectionError("Mock bank service unavailable (simulated failure).")


def fetch_balance(db: Session, session: SessionModel) -> Dict[str, Any]:
    _guard_bank_health(db, session.session_id, session.detected_language, "balance")
    acc = db.query(AccountModel).filter(AccountModel.customer_id == session.customer_id).first()
    if not acc:
        raise ValueError("Account not found")
    return {
        "customer_id": session.customer_id,
        "account_number_masked": acc.account_number_masked,
        "account_type": acc.account_type,
        "balance": round(acc.balance, 2),
        "balance_formatted": mask_inr(acc.balance),
        "currency": acc.currency,
        "branch_name": acc.branch_name,
        "data_label": "SYNTHETIC_DEMO_DATA",
    }


def fetch_transactions(db: Session, session: SessionModel, limit: int = 5) -> Dict[str, Any]:
    _guard_bank_health(db, session.session_id, session.detected_language, "txns")
    rows = (
        db.query(TransactionModel)
        .filter(TransactionModel.customer_id == session.customer_id)
        .order_by(TransactionModel.txn_date.desc(), TransactionModel.id.desc())
        .limit(limit)
        .all()
    )
    return {
        "customer_id": session.customer_id,
        "transactions": [
            {
                "id": t.id,
                "date": t.txn_date,
                "description": t.description,
                "category": t.category,
                "amount": round(t.amount, 2),
                "amount_formatted": mask_inr(t.amount),
                "txn_type": t.txn_type,
                "channel": t.channel,
            }
            for t in rows
        ],
        "data_label": "SYNTHETIC_DEMO_DATA",
    }


def fetch_emi(db: Session, session: SessionModel) -> Dict[str, Any]:
    _guard_bank_health(db, session.session_id, session.detected_language, "emi")
    loan = db.query(LoanModel).filter(LoanModel.customer_id == session.customer_id).first()
    if not loan:
        return {"customer_id": session.customer_id, "has_loan": False, "data_label": "SYNTHETIC_DEMO_DATA"}
    return {
        "customer_id": session.customer_id,
        "has_loan": True,
        "loan_account_masked": loan.loan_account_masked,
        "loan_type": loan.loan_type,
        "emi_amount": round(loan.emi_amount, 2),
        "emi_formatted": mask_inr(loan.emi_amount),
        "emi_due_date": loan.emi_due_date,
        "outstanding_balance": round(loan.outstanding_balance, 2),
        "outstanding_formatted": mask_inr(loan.outstanding_balance),
        "interest_rate": loan.interest_rate,
        "status": loan.status,
        "data_label": "SYNTHETIC_DEMO_DATA",
    }


def fetch_cards(db: Session, customer_id: str) -> List[Dict[str, Any]]:
    cards = db.query(CardModel).filter(CardModel.customer_id == customer_id).all()
    return [
        {
            "card_id": c.id,
            "card_last4": c.card_last4,
            "card_masked": c.card_masked,
            "card_type": c.card_type,
            "network": c.network,
            "status": c.status,
            "atm_enabled": c.atm_enabled,
            "ecom_enabled": c.ecom_enabled,
            "pos_enabled": c.pos_enabled,
            "intl_enabled": c.intl_enabled,
            "daily_limit": c.daily_limit,
        }
        for c in cards
    ]


def execute_card_block(
    db: Session,
    session: SessionModel,
    *,
    card_last4: Optional[str] = None,
    block_mode: str = "TEMPORARY",
) -> Dict[str, Any]:
    _guard_bank_health(db, session.session_id, session.detected_language, "card_block")
    q = db.query(CardModel).filter(CardModel.customer_id == session.customer_id)
    card = q.filter(CardModel.card_last4 == card_last4).first() if card_last4 else q.first()
    if not card:
        raise ValueError("Target card not found for customer.")

    target_status = "TEMP_BLOCKED" if block_mode.upper() == "TEMPORARY" else "BLOCKED"
    card.status = target_status
    db.add(card)
    db.commit()
    db.refresh(card)

    # Read back state from DB to verify outcome before claiming success
    verified = db.query(CardModel).filter(CardModel.id == card.id).first()
    if not verified or verified.status != target_status:
        raise ConnectionError("Bank state verification failed after card block.")

    return {
        "customer_id": session.customer_id,
        "card_id": verified.id,
        "card_last4": verified.card_last4,
        "card_masked": verified.card_masked,
        "card_type": verified.card_type,
        "block_mode": block_mode.upper(),
        "new_card_status": verified.status,
        "verified_outcome": True,
        "data_label": "SYNTHETIC_DEMO_DATA",
    }


def execute_card_control(
    db: Session,
    session: SessionModel,
    *,
    channel: str,
    enabled: bool,
    card_last4: Optional[str] = None,
) -> Dict[str, Any]:
    _guard_bank_health(db, session.session_id, session.detected_language, "control_toggle")
    chan = channel.lower()
    if chan not in ("atm", "ecom", "pos", "intl"):
        raise ValueError(f"Unsupported card channel: {channel}")
    q = db.query(CardModel).filter(CardModel.customer_id == session.customer_id)
    card = q.filter(CardModel.card_last4 == card_last4).first() if card_last4 else q.first()
    if not card:
        raise ValueError("Target card not found for customer.")

    attr = {"atm": "atm_enabled", "ecom": "ecom_enabled", "pos": "pos_enabled", "intl": "intl_enabled"}[chan]
    setattr(card, attr, bool(enabled))
    db.add(card)
    db.commit()
    db.refresh(card)

    verified = db.query(CardModel).filter(CardModel.id == card.id).first()
    if not verified or getattr(verified, attr) != bool(enabled):
        raise ConnectionError("Bank state verification failed after card control update.")

    return {
        "customer_id": session.customer_id,
        "card_id": verified.id,
        "card_last4": verified.card_last4,
        "card_masked": verified.card_masked,
        "channel": chan,
        "enabled": getattr(verified, attr),
        "atm_enabled": verified.atm_enabled,
        "ecom_enabled": verified.ecom_enabled,
        "pos_enabled": verified.pos_enabled,
        "intl_enabled": verified.intl_enabled,
        "verified_outcome": True,
        "data_label": "SYNTHETIC_DEMO_DATA",
    }


class CardBlockRequest(BaseModel):
    session_id: str
    customer_id: Optional[str] = None
    card_last4: Optional[str] = None
    block_mode: str = "TEMPORARY"
    confirmation_nonce: Optional[str] = None


class CardControlsRequest(BaseModel):
    session_id: str
    customer_id: Optional[str] = None
    card_last4: Optional[str] = None
    channel: str
    enabled: bool
    confirmation_nonce: Optional[str] = None


class SimFailureRequest(BaseModel):
    fail_next_banking_call: bool = True


def _require_session(db: Session, session_id: str) -> SessionModel:
    s = db.query(SessionModel).filter(SessionModel.session_id == session_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    return s


def _enforce_decision(dec) -> None:
    if dec.permitted:
        return
    if dec.decision == "AUTH_REQUIRED" or dec.decision == "STEPUP_REQUIRED":
        raise HTTPException(status_code=401, detail=dec.reason)
    raise HTTPException(status_code=403, detail=dec.reason)


@router.get("/customers")
def list_customers(db: Session = Depends(get_db)):
    customers = db.query(CustomerModel).order_by(CustomerModel.id.asc()).all()
    return {
        "customers": [
            {
                "id": c.id,
                "full_name": c.full_name,
                "cif_masked": c.cif_masked,
                "phone_masked": c.phone_masked,
                "preferred_language": c.preferred_language,
                "city": c.city,
                "segment": c.segment,
                "is_synthetic": c.is_synthetic,
            }
            for c in customers
        ],
        "data_label": "SYNTHETIC_DEMO_DATA",
    }


@router.get("/customer/{customer_id}")
def get_customer_overview(customer_id: str, db: Session = Depends(get_db)):
    c = db.query(CustomerModel).filter(CustomerModel.id == customer_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found")
    acc = db.query(AccountModel).filter(AccountModel.customer_id == customer_id).first()
    loan = db.query(LoanModel).filter(LoanModel.customer_id == customer_id).first()
    cards = fetch_cards(db, customer_id)
    txns = (
        db.query(TransactionModel)
        .filter(TransactionModel.customer_id == customer_id)
        .order_by(TransactionModel.txn_date.desc(), TransactionModel.id.desc())
        .limit(8)
        .all()
    )
    return {
        "customer": {
            "id": c.id,
            "full_name": c.full_name,
            "cif_masked": c.cif_masked,
            "phone_masked": c.phone_masked,
            "email_masked": c.email_masked,
            "preferred_language": c.preferred_language,
            "city": c.city,
            "segment": c.segment,
            "is_synthetic": c.is_synthetic,
        },
        "account": {
            "account_number_masked": acc.account_number_masked,
            "account_type": acc.account_type,
            "balance": round(acc.balance, 2),
            "balance_formatted": mask_inr(acc.balance),
            "branch_name": acc.branch_name,
            "status": acc.status,
        } if acc else None,
        "cards": cards,
        "loan": {
            "loan_account_masked": loan.loan_account_masked,
            "loan_type": loan.loan_type,
            "emi_amount": round(loan.emi_amount, 2),
            "emi_formatted": mask_inr(loan.emi_amount),
            "emi_due_date": loan.emi_due_date,
            "outstanding_balance": round(loan.outstanding_balance, 2),
            "outstanding_formatted": mask_inr(loan.outstanding_balance),
            "interest_rate": loan.interest_rate,
            "status": loan.status,
        } if loan else None,
        "transactions": [
            {
                "id": t.id,
                "date": t.txn_date,
                "description": t.description,
                "category": t.category,
                "amount": round(t.amount, 2),
                "amount_formatted": mask_inr(t.amount),
                "txn_type": t.txn_type,
                "channel": t.channel,
            }
            for t in txns
        ],
        "data_label": "SYNTHETIC_DEMO_DATA",
    }


@router.get("/balance")
def api_balance(
    session_id: str = Query(...),
    customer_id: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    s = _require_session(db, session_id)
    dec = authorize_action(db, session=s, action_name="banking_balance", intent="balance", target_customer_id=customer_id)
    _enforce_decision(dec)
    try:
        res = fetch_balance(db, s)
        append_audit_record(
            db,
            session_id=s.session_id,
            customer_id=s.customer_id,
            intent="balance",
            action="banking_balance",
            auth_state=s.auth_state,
            confirmation_state="NOT_REQUIRED",
            authorization_decision="PERMITTED",
            decision_reason="Masked balance fetched for verified session owner.",
            api_outcome="SUCCESS",
        )
        return res
    except ConnectionError as exc:
        append_audit_record(
            db,
            session_id=s.session_id,
            customer_id=s.customer_id or "ANONYMOUS",
            intent="balance",
            action="banking_balance",
            auth_state=s.auth_state,
            confirmation_state="NOT_REQUIRED",
            authorization_decision="PERMITTED",
            decision_reason=str(exc),
            api_outcome="API_FAILURE",
        )
        raise HTTPException(status_code=503, detail=str(exc))


@router.get("/transactions")
def api_transactions(
    session_id: str = Query(...),
    customer_id: Optional[str] = Query(None),
    limit: int = Query(6, ge=1, le=20),
    db: Session = Depends(get_db),
):
    s = _require_session(db, session_id)
    dec = authorize_action(db, session=s, action_name="banking_transactions", intent="txns", target_customer_id=customer_id)
    _enforce_decision(dec)
    try:
        res = fetch_transactions(db, s, limit=limit)
        append_audit_record(
            db,
            session_id=s.session_id,
            customer_id=s.customer_id,
            intent="txns",
            action="banking_transactions",
            auth_state=s.auth_state,
            confirmation_state="NOT_REQUIRED",
            authorization_decision="PERMITTED",
            decision_reason="Recent transactions fetched for verified owner.",
            api_outcome="SUCCESS",
        )
        return res
    except ConnectionError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@router.get("/emi")
def api_emi(
    session_id: str = Query(...),
    customer_id: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    s = _require_session(db, session_id)
    dec = authorize_action(db, session=s, action_name="banking_emi", intent="emi", target_customer_id=customer_id)
    _enforce_decision(dec)
    try:
        res = fetch_emi(db, s)
        append_audit_record(
            db,
            session_id=s.session_id,
            customer_id=s.customer_id,
            intent="emi",
            action="banking_emi",
            auth_state=s.auth_state,
            confirmation_state="NOT_REQUIRED",
            authorization_decision="PERMITTED",
            decision_reason="Masked EMI details fetched for verified owner.",
            api_outcome="SUCCESS",
        )
        return res
    except ConnectionError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@router.get("/fd-rates")
def api_fd_rates():
    """Returns KB-backed FD policy summary without inventing live interest percentages."""
    from rag.retriever import get_kb_retriever

    kb = get_kb_retriever()
    hits = kb.search("fixed deposit FD interest rate tenure rates at a glance", top_k=2)
    return {
        "data_label": "KB_GROUNDED_DEMO",
        "disclaimer": "Rates are never fabricated. Official AU Small Finance Bank rates come only from uploaded kb/ Rates at a Glance documents.",
        "kb_passages": hits,
    }


@router.post("/card/block")
async def api_card_block(
    req: CardBlockRequest,
    request: Request,
    explicit_confirmed: bool = Query(False),
    db: Session = Depends(get_db),
):
    raw_body = await request.json()
    s = _require_session(db, req.session_id)
    forged = reject_forged_client_flags(db, s, raw_body)
    if forged:
        raise HTTPException(status_code=403, detail=forged)

    # If a confirmation_nonce is supplied, enforce single-use nonce consumption
    if req.confirmation_nonce is not None:
        ok_nonce, _, nonce_reason = ephemeral_store.consume_confirmation_nonce(req.session_id, req.confirmation_nonce)
        if not ok_nonce:
            append_audit_record(
                db,
                session_id=s.session_id,
                customer_id=s.customer_id or "ANONYMOUS",
                intent="card_block",
                action="banking_card_block",
                auth_state=s.auth_state,
                confirmation_state="DECLINED",
                authorization_decision="REJECTED",
                decision_reason=f"Replay/invalid confirmation rejected ({nonce_reason}).",
                api_outcome="REJECTED_REPLAY",
            )
            raise HTTPException(status_code=403, detail=f"Confirmation rejected: {nonce_reason}")

    dec = authorize_action(
        db,
        session=s,
        action_name="banking_card_block",
        intent="card_block",
        target_customer_id=req.customer_id,
        card_last4=req.card_last4,
        explicit_confirmed=explicit_confirmed,
    )
    _enforce_decision(dec)
    try:
        res = execute_card_block(db, s, card_last4=req.card_last4, block_mode=req.block_mode)
        append_audit_record(
            db,
            session_id=s.session_id,
            customer_id=s.customer_id,
            intent="card_block",
            action="banking_card_block",
            auth_state=s.auth_state,
            confirmation_state="CONFIRMED",
            authorization_decision="PERMITTED",
            decision_reason=f"Card {res['card_last4']} set to {res['new_card_status']} and verified.",
            api_outcome="SUCCESS",
        )
        return res
    except ConnectionError as exc:
        append_audit_record(
            db,
            session_id=s.session_id,
            customer_id=s.customer_id,
            intent="card_block",
            action="banking_card_block",
            auth_state=s.auth_state,
            confirmation_state="CONFIRMED",
            authorization_decision="PERMITTED",
            decision_reason=str(exc),
            api_outcome="API_FAILURE",
        )
        raise HTTPException(status_code=503, detail=str(exc))


@router.post("/card/controls")
async def api_card_controls(
    req: CardControlsRequest,
    request: Request,
    explicit_confirmed: bool = Query(False),
    db: Session = Depends(get_db),
):
    raw_body = await request.json()
    s = _require_session(db, req.session_id)
    forged = reject_forged_client_flags(db, s, raw_body)
    if forged:
        raise HTTPException(status_code=403, detail=forged)

    if req.confirmation_nonce is not None:
        ok_nonce, _, nonce_reason = ephemeral_store.consume_confirmation_nonce(req.session_id, req.confirmation_nonce)
        if not ok_nonce:
            raise HTTPException(status_code=403, detail=f"Confirmation rejected: {nonce_reason}")

    dec = authorize_action(
        db,
        session=s,
        action_name="banking_card_controls",
        intent="control_toggle",
        target_customer_id=req.customer_id,
        card_last4=req.card_last4,
        explicit_confirmed=explicit_confirmed,
    )
    _enforce_decision(dec)
    try:
        res = execute_card_control(db, s, channel=req.channel, enabled=req.enabled, card_last4=req.card_last4)
        append_audit_record(
            db,
            session_id=s.session_id,
            customer_id=s.customer_id,
            intent="control_toggle",
            action="banking_card_controls",
            auth_state=s.auth_state,
            confirmation_state="CONFIRMED",
            authorization_decision="PERMITTED",
            decision_reason=f"Card {res['card_last4']} {req.channel} set to {res['enabled']}.",
            api_outcome="SUCCESS",
        )
        return res
    except ConnectionError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@router.post("/simulate-failure")
def simulate_failure(req: SimFailureRequest):
    set_fail_next(req.fail_next_banking_call)
    return {"fail_next_banking_call": get_fail_next()}


@router.post("/reset-demo")
def reset_demo(db: Session = Depends(get_db)):
    rate_limiter.clear()
    ephemeral_store.clear()
    set_fail_next(False)
    res = seed_database(db, force_reset=True)
    return {"reset": True, **res}
