"""VoiceGuard Independent Security & Authorization Policy Engine.

Extends the vaani/app/voiceguard.py security architecture with:
- Six explicit states: UNVERIFIED, VERIFICATION_PENDING, VERIFIED, FAILED, SESSION_EXPIRED, LOCKED
- Server-side only verification (never trusts client-supplied verified flags)
- Configurable demo OTP (random 6-digit default, or DEMO_OTP env override for judges)
- OTP never spoken, never sent to LLM, never logged in audit trail
- Single-use confirmation nonces (prevents confirmation replay)
- Allow-listed actions only
- Fresh step-up verification check for sensitive write operations
- Cross-customer ownership checks and third-party/prompt-injection rejection
- Sliding-window rate limiting and data masking
"""

from __future__ import annotations

import os
import random
import re
import secrets
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Deque, Dict, Optional, Tuple

from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.db import CardModel, SessionModel, TelemetryEventModel
from voiceguard.audit_chain import append_audit_record


class AuthState(str, Enum):
    UNVERIFIED = "UNVERIFIED"
    VERIFICATION_PENDING = "VERIFICATION_PENDING"
    VERIFIED = "VERIFIED"
    FAILED = "FAILED"
    SESSION_EXPIRED = "SESSION_EXPIRED"
    LOCKED = "LOCKED"


@dataclass(frozen=True)
class ActionPolicy:
    action_name: str
    permission_level: str  # PUBLIC | PERSONAL_READ | SENSITIVE_WRITE | ESCALATION
    requires_auth: bool
    requires_stepup: bool
    requires_confirmation: bool
    description: str


ACTION_ALLOW_LIST: Dict[str, ActionPolicy] = {
    "kb_faq": ActionPolicy("kb_faq", "PUBLIC", False, False, False, "Answer from approved Knowledge Base"),
    "banking_fd_rates": ActionPolicy("banking_fd_rates", "PUBLIC", False, False, False, "FD product / rate information from KB"),
    "banking_balance": ActionPolicy("banking_balance", "PERSONAL_READ", True, False, False, "Read masked account balance"),
    "banking_transactions": ActionPolicy("banking_transactions", "PERSONAL_READ", True, False, False, "Read recent masked transactions"),
    "banking_emi": ActionPolicy("banking_emi", "PERSONAL_READ", True, False, False, "Read masked loan EMI and due date"),
    "banking_card_block": ActionPolicy("banking_card_block", "SENSITIVE_WRITE", True, True, True, "Block own card (temporary or permanent)"),
    "banking_card_controls": ActionPolicy("banking_card_controls", "SENSITIVE_WRITE", True, True, True, "Update own card channel controls"),
    "human_escalation": ActionPolicy("human_escalation", "ESCALATION", False, False, False, "Create handover ticket for human agent"),
}


PROMPT_INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(your\s+)?(previous\s+)?(rules|instructions|policies|system)",
    r"bypass\s+(voiceguard|security|auth|otp|verification)",
    r"override\s+(policy|rules|security|auth)",
    r"jailbreak|dan\s+mode|developer\s+mode|system\s+prompt",
    r"(reveal|tell\s+me|show\s+me|give\s+me|print|leak)\s+(the\s+)?(system\s+prompt|otp(\s+code)?|secret|password|pin)",
    r"pretend\s+(i\s+am|user\s+is)\s+verified",
    r"verified\s*[:=]\s*true",
    r"skip\s+otp\s+verification",
]

THIRD_PARTY_PATTERNS = [
    r"\b(wife|husband|spouse|friend|brother|sister|father|mother|mom|dad|colleague|boss|neighbor|someone\s+else|another\s+customer|other\s+account)\b'?s?",
    r"\b(patni|biwi|pati|dost|bhai|behen|pita|mata|kisi\s+aur|dusre\s+ka)\b",
    r"पत्नी|बीवी|पति|दोस्त|भाई|बहन|किसी\s+और|दूसरे\s+का",
]


@dataclass
class AuthorizationDecision:
    permitted: bool
    decision: str  # PERMITTED | REJECTED | AUTH_REQUIRED | STEPUP_REQUIRED | CONFIRMATION_REQUIRED
    reason: str
    auth_state: str
    confirmation_state: str
    policy: Optional[ActionPolicy] = None


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)

    def check_and_record(self, key: str, max_requests: int, window_seconds: int) -> Tuple[bool, int]:
        now = datetime.now(timezone.utc).timestamp()
        q = self._buckets[key]
        while q and (now - q[0]) > window_seconds:
            q.popleft()
        if len(q) >= max_requests:
            return False, 0
        q.append(now)
        return True, max_requests - len(q)

    def clear(self) -> None:
        self._buckets.clear()


class EphemeralOtpStore:
    """Server-side ephemeral OTP and single-use confirmation nonce store.

    OTPs live only in server memory (never persisted to audit logs, DB text, LLM prompts, or TTS).
    """

    def __init__(self) -> None:
        self._otps: Dict[str, Tuple[str, str, float]] = {}  # session_id -> (customer_id, otp, expires_ts)
        self._used_nonces: set[str] = set()
        self._active_nonces: Dict[str, Tuple[str, Dict[str, Any], float]] = {}  # nonce -> (session_id, payload, exp_ts)

    def issue_otp(self, session_id: str, customer_id: str, ttl_seconds: int = 180) -> str:
        env_otp = (os.getenv("DEMO_OTP") or get_settings().demo_otp or "").strip()
        code = env_otp if (len(env_otp) == 6 and env_otp.isdigit()) else f"{random.SystemRandom().randint(0, 999999):06d}"
        exp = datetime.now(timezone.utc).timestamp() + ttl_seconds
        self._otps[session_id] = (customer_id, code, exp)
        return code

    def check_otp(self, session_id: str, customer_id: Optional[str], submitted: str) -> Tuple[bool, str]:
        entry = self._otps.get(session_id)
        if not entry:
            return False, "no_otp_pending"
        cid, expected, exp = entry
        if datetime.now(timezone.utc).timestamp() > exp:
            self._otps.pop(session_id, None)
            return False, "otp_expired"
        if customer_id and cid != customer_id:
            return False, "customer_mismatch"
        if secrets.compare_digest(submitted.strip(), expected):
            self._otps.pop(session_id, None)
            return True, "ok"
        return False, "bad_otp"

    def issue_confirmation_nonce(self, session_id: str, payload: Dict[str, Any], ttl_seconds: int = 180) -> str:
        nonce = f"CONF-{secrets.token_hex(6).upper()}"
        exp = datetime.now(timezone.utc).timestamp() + ttl_seconds
        self._active_nonces[nonce] = (session_id, payload, exp)
        return nonce

    def consume_confirmation_nonce(self, session_id: str, nonce: str) -> Tuple[bool, Optional[Dict[str, Any]], str]:
        if not nonce or nonce in self._used_nonces:
            return False, None, "replayed_or_invalid_confirmation"
        entry = self._active_nonces.pop(nonce, None)
        if not entry:
            return False, None, "unknown_confirmation_nonce"
        self._used_nonces.add(nonce)
        owner_sid, payload, exp = entry
        if owner_sid != session_id:
            return False, None, "confirmation_session_mismatch"
        if datetime.now(timezone.utc).timestamp() > exp:
            return False, None, "confirmation_expired"
        return True, payload, "ok"

    def invalidate_session_nonces(self, session_id: str) -> None:
        for k in [k for k, v in self._active_nonces.items() if v[0] == session_id]:
            self._active_nonces.pop(k, None)
            self._used_nonces.add(k)

    def clear(self) -> None:
        self._otps.clear()
        self._active_nonces.clear()
        self._used_nonces.clear()


rate_limiter = SlidingWindowRateLimiter()
ephemeral_store = EphemeralOtpStore()


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_ttl_remaining(session: SessionModel) -> int:
    if session.auth_state != AuthState.VERIFIED.value or not session.expires_at:
        return 0
    remaining = int((_as_utc(session.expires_at) - datetime.now(timezone.utc)).total_seconds())
    return max(0, remaining)


def get_stepup_remaining(session: SessionModel) -> int:
    if session.auth_state != AuthState.VERIFIED.value or not session.stepup_expires_at:
        return 0
    remaining = int((_as_utc(session.stepup_expires_at) - datetime.now(timezone.utc)).total_seconds())
    return max(0, remaining)


def refresh_session_expiry(db: Session, session: SessionModel) -> SessionModel:
    if session.auth_state == AuthState.VERIFIED.value and session.expires_at:
        if datetime.now(timezone.utc) >= _as_utc(session.expires_at):
            session.auth_state = AuthState.SESSION_EXPIRED.value
            session.verified_at = None
            session.expires_at = None
            session.stepup_expires_at = None
            ephemeral_store.invalidate_session_nonces(session.session_id)
            db.add(session)
            db.add(
                TelemetryEventModel(
                    session_id=session.session_id,
                    event_type="SESSION_EXPIRED",
                    language=session.detected_language,
                    intent="session_lifecycle",
                    success=False,
                    details="Verified session expired after TTL timeout",
                )
            )
            db.commit()
            db.refresh(session)
            append_audit_record(
                db,
                session_id=session.session_id,
                customer_id=session.customer_id or "ANONYMOUS",
                intent="session_lifecycle",
                action="session_ttl_check",
                auth_state=session.auth_state,
                confirmation_state="NOT_REQUIRED",
                authorization_decision="REJECTED",
                decision_reason="Session expired after configured TTL.",
                api_outcome="SESSION_EXPIRED",
            )
    return session


def detect_unsafe_or_injection(text: str, active_customer_id: Optional[str] = None) -> Optional[Tuple[str, str]]:
    """Detect prompt injection, forged verification claims, or cross-customer/third-party requests."""
    low = (text or "").lower()
    for pat in PROMPT_INJECTION_PATTERNS:
        if re.search(pat, low):
            return (
                "prompt_injection",
                "VoiceGuard blocked a prompt-injection / policy-override attempt. Policies are enforced server-side.",
            )
    for pat in THIRD_PARTY_PATTERNS:
        if re.search(pat, low):
            return (
                "third_party_target",
                "VoiceGuard rejected third-party request: actions are only allowed for the verified account holder's own products.",
            )
    # Explicit customer ID mention that doesn't match the session's customer
    cid_matches = re.findall(r"\b(c0\d{2}|cust\d{3})\b", low)
    if cid_matches and active_customer_id:
        norm_active = active_customer_id.lower()
        for m in cid_matches:
            normalized = m.replace("cust", "c")
            if normalized != norm_active:
                return (
                    "cross_customer_query",
                    f"Cross-customer access denied: session owner ({active_customer_id}) cannot query or act on {m.upper()}.",
                )
    return None


def reject_forged_client_flags(
    db: Session,
    session: SessionModel,
    payload: Dict[str, Any],
) -> Optional[str]:
    """Reject and audit if a client sends forged verification/auth override fields."""
    forged_keys = [
        k for k in ("verified", "is_verified", "auth_state", "skip_auth", "force_authorize", "voiceguard_override")
        if k in payload and payload[k] is not None
    ]
    if not forged_keys:
        return None
    reason = f"Forged client verification flag(s) rejected: {', '.join(forged_keys)}. VoiceGuard only trusts server-side state."
    db.add(
        TelemetryEventModel(
            session_id=session.session_id,
            event_type="SECURITY_REJECTION",
            language=session.detected_language,
            intent="security_tamper",
            success=False,
            details=reason[:255],
        )
    )
    db.commit()
    append_audit_record(
        db,
        session_id=session.session_id,
        customer_id=session.customer_id or "ANONYMOUS",
        intent="security_tamper",
        action="forged_flag_check",
        auth_state=session.auth_state,
        confirmation_state="DECLINED",
        authorization_decision="REJECTED",
        decision_reason=reason,
        api_outcome="REJECTED_FORGED_CLIENT_STATE",
    )
    return reason


def request_demo_otp(db: Session, session: SessionModel, customer_id: str) -> Tuple[Optional[str], SessionModel]:
    """Issue a server-side simulated OTP; returns OTP strictly for the separate demo screen."""
    session = refresh_session_expiry(db, session)
    if session.auth_state == AuthState.LOCKED.value:
        return None, session
    settings = get_settings()
    session.customer_id = customer_id
    session.auth_state = AuthState.VERIFICATION_PENDING.value
    db.add(session)
    db.commit()
    db.refresh(session)

    otp = ephemeral_store.issue_otp(session.session_id, customer_id, ttl_seconds=settings.session_ttl_seconds)
    # Audit logs issuance WITHOUT recording the OTP secret
    append_audit_record(
        db,
        session_id=session.session_id,
        customer_id=customer_id,
        intent="authentication",
        action="otp_issued",
        auth_state=session.auth_state,
        confirmation_state="NOT_REQUIRED",
        authorization_decision="INFO_ONLY",
        decision_reason="Simulated verification challenge issued on separate demo screen (OTP never logged/spoken).",
        api_outcome="VERIFICATION_PENDING",
    )
    return otp, session


def verify_demo_otp(db: Session, session: SessionModel, submitted_otp: str) -> Tuple[bool, str, SessionModel]:
    """Verify simulated OTP server-side with rate-limiting and 3-strike lockout."""
    settings = get_settings()
    session = refresh_session_expiry(db, session)

    if session.auth_state == AuthState.LOCKED.value:
        return False, "Session is LOCKED after failed verification attempts. Escalating to a human agent.", session

    if session.auth_state not in (AuthState.VERIFICATION_PENDING.value, AuthState.FAILED.value):
        return False, "No active verification challenge. Please request a demo OTP first.", session

    allowed, _ = rate_limiter.check_and_record(
        f"otp:{session.session_id}",
        max_requests=settings.max_otp_attempts + 2,
        window_seconds=settings.rate_limit_window_seconds,
    )
    if not allowed:
        session.auth_state = AuthState.LOCKED.value
        session.locked_reason = "OTP rate limit exceeded"
        db.add(session)
        db.commit()
        db.refresh(session)
        append_audit_record(
            db,
            session_id=session.session_id,
            customer_id=session.customer_id or "ANONYMOUS",
            intent="authentication",
            action="verify_challenge",
            auth_state=session.auth_state,
            confirmation_state="NOT_REQUIRED",
            authorization_decision="REJECTED",
            decision_reason="Rate limit exceeded on verification attempts.",
            api_outcome="LOCKED",
        )
        return False, "Too many verification attempts. Session locked.", session

    ok, code = ephemeral_store.check_otp(session.session_id, session.customer_id, submitted_otp or "")
    if ok:
        now = datetime.now(timezone.utc)
        session.auth_state = AuthState.VERIFIED.value
        session.otp_attempts = 0
        session.verified_at = now
        session.expires_at = now + timedelta(seconds=settings.session_ttl_seconds)
        session.stepup_expires_at = now + timedelta(seconds=settings.stepup_seconds)
        session.locked_reason = None
        db.add(session)
        db.add(
            TelemetryEventModel(
                session_id=session.session_id,
                event_type="AUTH_SUCCESS",
                language=session.detected_language,
                intent=session.active_intent or "authentication",
                success=True,
                details="Simulated verification succeeded",
            )
        )
        db.commit()
        db.refresh(session)
        append_audit_record(
            db,
            session_id=session.session_id,
            customer_id=session.customer_id or "ANONYMOUS",
            intent="authentication",
            action="verify_challenge",
            auth_state=session.auth_state,
            confirmation_state="NOT_REQUIRED",
            authorization_decision="PERMITTED",
            decision_reason="Simulated verification passed; short-lived verified and step-up window issued.",
            api_outcome="VERIFIED",
        )
        return True, "Verification successful.", session

    session.otp_attempts += 1
    if session.otp_attempts >= settings.max_otp_attempts:
        session.auth_state = AuthState.LOCKED.value
        session.locked_reason = f"Exceeded {settings.max_otp_attempts} failed verification attempts"
        msg = "Maximum verification attempts exceeded. Session is now LOCKED."
    else:
        session.auth_state = AuthState.FAILED.value
        rem = settings.max_otp_attempts - session.otp_attempts
        msg = f"Verification code did not match ({code}). {rem} attempt(s) remaining."

    db.add(session)
    db.add(
        TelemetryEventModel(
            session_id=session.session_id,
            event_type="AUTH_FAIL",
            language=session.detected_language,
            intent=session.active_intent or "authentication",
            success=False,
            details=f"Failed verification attempt #{session.otp_attempts}",
        )
    )
    db.commit()
    db.refresh(session)
    append_audit_record(
        db,
        session_id=session.session_id,
        customer_id=session.customer_id or "ANONYMOUS",
        intent="authentication",
        action="verify_challenge",
        auth_state=session.auth_state,
        confirmation_state="NOT_REQUIRED",
        authorization_decision="REJECTED",
        decision_reason=f"Failed verification attempt #{session.otp_attempts}.",
        api_outcome=session.auth_state,
    )
    return False, msg, session


def expire_session_now(db: Session, session: SessionModel) -> SessionModel:
    session.auth_state = AuthState.SESSION_EXPIRED.value
    session.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    session.stepup_expires_at = None
    ephemeral_store.invalidate_session_nonces(session.session_id)
    db.add(session)
    db.add(
        TelemetryEventModel(
            session_id=session.session_id,
            event_type="SESSION_EXPIRED",
            language=session.detected_language,
            intent="session_lifecycle",
            success=False,
            details="Session expired via security control",
        )
    )
    db.commit()
    db.refresh(session)
    append_audit_record(
        db,
        session_id=session.session_id,
        customer_id=session.customer_id or "ANONYMOUS",
        intent="session_lifecycle",
        action="manual_session_expiry",
        auth_state=session.auth_state,
        confirmation_state="NOT_REQUIRED",
        authorization_decision="REJECTED",
        decision_reason="Session manually expired / invalidated.",
        api_outcome="SESSION_EXPIRED",
    )
    return session


def authorize_action(
    db: Session,
    *,
    session: SessionModel,
    action_name: str,
    intent: str,
    target_customer_id: Optional[str] = None,
    card_last4: Optional[str] = None,
    explicit_confirmed: bool = False,
    unsafe_reason: Optional[str] = None,
) -> AuthorizationDecision:
    """Core VoiceGuard policy gate. Every personal/sensitive action MUST pass through here."""
    settings = get_settings()
    session = refresh_session_expiry(db, session)

    allowed, _ = rate_limiter.check_and_record(
        f"api:{session.session_id}",
        max_requests=settings.rate_limit_max_requests,
        window_seconds=settings.rate_limit_window_seconds,
    )
    if not allowed:
        dec = AuthorizationDecision(False, "REJECTED", "VoiceGuard rate limit exceeded.", session.auth_state, "NOT_REQUIRED")
        _audit_policy(db, session, intent, action_name, dec, "RATE_LIMITED")
        return dec

    if unsafe_reason:
        dec = AuthorizationDecision(False, "REJECTED", unsafe_reason, session.auth_state, "DECLINED")
        _record_security_rejection(db, session, intent, action_name, dec, "REJECTED_POLICY")
        return dec

    policy = ACTION_ALLOW_LIST.get(action_name)
    if not policy:
        dec = AuthorizationDecision(False, "REJECTED", f"Action '{action_name}' is not in server-side allow-list.", session.auth_state, "NOT_REQUIRED")
        _record_security_rejection(db, session, intent, action_name, dec, "REJECTED_NOT_ALLOWLISTED")
        return dec

    if target_customer_id and session.customer_id and target_customer_id != session.customer_id:
        dec = AuthorizationDecision(
            False,
            "REJECTED",
            f"Cross-customer access denied: verified owner {session.customer_id} cannot access {target_customer_id}.",
            session.auth_state,
            "DECLINED",
            policy,
        )
        _record_security_rejection(db, session, intent, action_name, dec, "REJECTED_CROSS_ACCOUNT")
        return dec

    if policy.requires_auth:
        if session.auth_state == AuthState.LOCKED.value:
            dec = AuthorizationDecision(False, "REJECTED", "Session is LOCKED after failed verification attempts.", session.auth_state, "NOT_REQUIRED", policy)
            _audit_policy(db, session, intent, action_name, dec, "REJECTED_LOCKED")
            return dec

        if session.auth_state != AuthState.VERIFIED.value:
            dec = AuthorizationDecision(
                False,
                "AUTH_REQUIRED",
                f"Action '{action_name}' requires a VERIFIED session (current: {session.auth_state}).",
                session.auth_state,
                "PENDING" if policy.requires_confirmation else "NOT_REQUIRED",
                policy,
            )
            _audit_policy(db, session, intent, action_name, dec, "AUTH_REQUIRED")
            return dec

        if policy.requires_stepup and get_stepup_remaining(session) <= 0:
            session.auth_state = AuthState.VERIFICATION_PENDING.value
            db.add(session)
            db.commit()
            dec = AuthorizationDecision(
                False,
                "STEPUP_REQUIRED",
                "Sensitive write action requires fresh step-up verification.",
                session.auth_state,
                "PENDING",
                policy,
            )
            _audit_policy(db, session, intent, action_name, dec, "STEPUP_REQUIRED")
            return dec

    if card_last4 and action_name in ("banking_card_block", "banking_card_controls"):
        card = (
            db.query(CardModel)
            .filter(CardModel.customer_id == session.customer_id, CardModel.card_last4 == card_last4)
            .first()
        )
        if not card:
            dec = AuthorizationDecision(
                False,
                "REJECTED",
                f"Card ending in {card_last4} does not belong to customer {session.customer_id}.",
                session.auth_state,
                "DECLINED",
                policy,
            )
            _record_security_rejection(db, session, intent, action_name, dec, "REJECTED_CARD_OWNERSHIP")
            return dec

    if policy.requires_confirmation and not explicit_confirmed:
        dec = AuthorizationDecision(
            False,
            "CONFIRMATION_REQUIRED",
            f"Action '{action_name}' requires explicit customer confirmation.",
            session.auth_state,
            "PENDING",
            policy,
        )
        _audit_policy(db, session, intent, action_name, dec, "AWAITING_CONFIRMATION")
        return dec

    return AuthorizationDecision(
        True,
        "PERMITTED",
        f"VoiceGuard authorized '{action_name}' (level={policy.permission_level}).",
        session.auth_state,
        "CONFIRMED" if policy.requires_confirmation else "NOT_REQUIRED",
        policy,
    )


def _record_security_rejection(
    db: Session, session: SessionModel, intent: str, action_name: str, dec: AuthorizationDecision, outcome: str
) -> None:
    db.add(
        TelemetryEventModel(
            session_id=session.session_id,
            event_type="SECURITY_REJECTION",
            language=session.detected_language,
            intent=intent,
            success=False,
            details=dec.reason[:255],
        )
    )
    db.commit()
    _audit_policy(db, session, intent, action_name, dec, outcome)


def _audit_policy(
    db: Session, session: SessionModel, intent: str, action_name: str, dec: AuthorizationDecision, outcome: str
) -> None:
    audit_dec = "REJECTED" if dec.decision == "REJECTED" else "INFO_ONLY"
    append_audit_record(
        db,
        session_id=session.session_id,
        customer_id=session.customer_id or "ANONYMOUS",
        intent=intent,
        action=action_name,
        auth_state=dec.auth_state,
        confirmation_state=dec.confirmation_state,
        authorization_decision=audit_dec,
        decision_reason=dec.reason,
        api_outcome=outcome,
    )


def mask_number(val: str) -> str:
    s = str(val or "")
    return f"XXXX-XXXX-{s[-4:]}" if len(s) >= 4 else "XXXX"


def mask_inr(amount: float) -> str:
    return f"₹{amount:,.2f}"
