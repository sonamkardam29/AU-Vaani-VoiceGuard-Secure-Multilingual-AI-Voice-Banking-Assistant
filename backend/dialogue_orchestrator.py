"""Risk-Aware Dialogue Manager & Orchestrator for AU Vaani + VoiceGuard.

Pipeline (Slide 10):
  Utterance -> Language ID + NLU/LLM Proposal -> Security & Unsafe Check
  -> Confidence Check -> Risk-Aware Decision Engine -> Action Router
  -> VoiceGuard Policy Engine -> KB RAG / Mock Bank / Escalation -> Response + Audit
"""

from __future__ import annotations

import json
import time
import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from backend.banking import (
    execute_card_block,
    execute_card_control,
    fetch_balance,
    fetch_cards,
    fetch_emi,
    fetch_transactions,
)
from backend.db import (
    ConversationTurnModel,
    CustomerModel,
    EscalationTicketModel,
    SessionModel,
    TelemetryEventModel,
    utcnow,
)
from backend.llm_adapter import propose_nlu
from rag.retriever import get_kb_retriever
from voiceguard.audit_chain import append_audit_record
from voiceguard.policy import (
    AuthState,
    authorize_action,
    detect_unsafe_or_injection,
    ephemeral_store,
    get_stepup_remaining,
    get_ttl_remaining,
    mask_inr,
    refresh_session_expiry,
)

INTENT_TO_ACTION = {
    "fd_rates": "banking_fd_rates",
    "faq": "kb_faq",
    "balance": "banking_balance",
    "emi": "banking_emi",
    "txns": "banking_transactions",
    "card_block": "banking_card_block",
    "control_toggle": "banking_card_controls",
    "human": "human_escalation",
    "frustration": "human_escalation",
    "fraud": "human_escalation",
}

CHAN_LABEL = {
    "atm": {"en": "ATM", "hinglish": "ATM", "hi": "एटीएम"},
    "ecom": {"en": "online (e-commerce)", "hinglish": "online", "hi": "ऑनलाइन"},
    "pos": {"en": "POS", "hinglish": "POS", "hi": "POS"},
    "intl": {"en": "international", "hinglish": "international", "hi": "अंतर्राष्ट्रीय"},
}

RESPONSES = {
    "need_auth": {
        "en": "I can help with that, but first I need to verify your identity. Please request and enter the demo OTP on the separate verification panel. Never speak your OTP aloud.",
        "hinglish": "Main madad kar sakta hoon, par pehle verification zaroori hai. Kripya alag verification panel par demo OTP mangwayein aur wahin enter karein. OTP kabhi bol kar mat batayein.",
        "hi": "मैं इसमें मदद कर सकता हूँ, लेकिन पहले आपका सत्यापन ज़रूरी है। कृपया अलग वेरिफ़िकेशन पैनल पर डेमो OTP प्राप्त करें और वहीं दर्ज करें। OTP कभी बोलकर न बताएँ।",
    },
    "stepup": {
        "en": "For this sensitive card action, VoiceGuard requires fresh step-up verification. Please verify a fresh demo OTP on the verification panel.",
        "hinglish": "Yeh sensitive card action hai, isliye VoiceGuard ke mutabik fresh step-up verification zaroori hai. Kripya verification panel par naya demo OTP verify karein.",
        "hi": "यह संवेदनशील कार्ड कार्य है, इसलिए VoiceGuard के अनुसार नया स्टेप-अप सत्यापन आवश्यक है। कृपया वेरिफ़िकेशन पैनल पर नया डेमो OTP सत्यापित करें।",
    },
    "expired": {
        "en": "Your verification session expired for your safety. Please verify again on the verification panel.",
        "hinglish": "Suraksha ke liye aapka verification session expire ho gaya hai. Kripya panel par dobara verify karein.",
        "hi": "सुरक्षा के लिए आपका सत्यापन सत्र समाप्त हो गया है। कृपया पैनल पर दोबारा सत्यापन करें।",
    },
    "locked": {
        "en": "Your session is locked after repeated failed verification attempts. I have escalated your case to a human banking agent.",
        "hinglish": "Lagatar galat verification attempts ke baad session lock ho gaya hai. Maine aapka case human banking agent ko transfer kar diya hai.",
        "hi": "बार-बार गलत सत्यापन प्रयासों के कारण सत्र लॉक हो गया है। मैंने आपका मामला मानव बैंकिंग एजेंट को भेज दिया है।",
    },
    "clarify": {
        "en": "I want to make sure I understood correctly before proceeding. Are you asking about FD interest rates, your balance, EMI due date, card controls, or blocking a card?",
        "hinglish": "Main bina samjhe galat action nahi lena chahta. Kya aap FD interest rate, balance, EMI due date, card controls, ya card block ke baare mein pooch rahe hain?",
        "hi": "मैं पूरी तरह समझकर ही आगे बढ़ना चाहता हूँ। क्या आप FD ब्याज दर, बैलेंस, EMI की तारीख, कार्ड नियंत्रण, या कार्ड ब्लॉक करने के बारे में पूछ रहे हैं?",
    },
    "abstain": {
        "en": "I do not have a reliable grounded answer for that in my approved Knowledge Base, so I will not guess. I am connecting you to a human banking agent.",
        "hinglish": "Mere approved Knowledge Base mein iska bharosemand jawab nahi hai, isliye main andaaza nahi lagaunga. Main aapko human banking agent se jod raha hoon.",
        "hi": "मेरी स्वीकृत नॉलेज बेस में इसका भरोसेमंद उत्तर उपलब्ध नहीं है, इसलिए मैं अंदाज़ा नहीं लगाऊँगा। मैं आपको मानव बैंकिंग एजेंट से जोड़ रहा हूँ।",
    },
    "escalated": {
        "en": "I understand. I am creating a priority handover ticket and connecting you to a human agent with our conversation summary so you do not have to repeat yourself.",
        "hinglish": "Main samajh gaya. Main hamari baat-cheet ke summary ke saath aapko human agent se jod raha hoon taaki aapko dobara sab na batana pade.",
        "hi": "मैं समझता हूँ। मैं हमारी बातचीत के सारांश के साथ आपको मानव एजेंट से जोड़ रहा हूँ, ताकि आपको दोबारा सब कुछ न बताना पड़े।",
    },
    "fraud": {
        "en": "This sounds urgent. I have raised a HIGH-priority escalation ticket for our fraud & human support team with your session context. If your card is lost or compromised, say 'block my card' to secure it.",
        "hinglish": "Yeh urgent lagta hai. Maine aapke context ke saath fraud aur human support team ke liye HIGH-priority ticket bana diya hai. Agar card kho gaya ho to turant 'card block karo' bolein.",
        "hi": "यह अत्यावश्यक लगता है। मैंने आपके संदर्भ के साथ धोखाधड़ी और मानव सहायता टीम के लिए उच्च-प्राथमिकता टिकट बना दिया है। यदि कार्ड खो गया है, तो तुरंत 'कार्ड ब्लॉक करो' कहें।",
    },
    "cancelled": {
        "en": "Okay, I have cancelled that pending request. No changes were made to your account or card.",
        "hinglish": "Theek hai, maine woh request cancel kar di hai. Aapke account ya card mein koi badlav nahi hua.",
        "hi": "ठीक है, मैंने वह अनुरोध रद्द कर दिया है। आपके खाते या कार्ड में कोई बदलाव नहीं किया गया है।",
    },
    "nothing_pending": {
        "en": "There is no pending action awaiting confirmation. How may I assist you today?",
        "hinglish": "Abhi confirm karne ke liye koi pending action nahi hai. Main aapki kya madad kar sakta hoon?",
        "hi": "अभी पुष्टि के लिए कोई लंबित कार्य नहीं है। मैं आपकी क्या सहायता कर सकता हूँ?",
    },
    "api_fail": {
        "en": "I could not complete that because the bank backend is temporarily unavailable. No change was made. You can retry or ask for a human agent.",
        "hinglish": "Bank backend abhi available nahi hai, isliye main yeh poora nahi kar saka. Koi badlav nahi hua hai. Aap dobara try kar sakte hain ya human agent se baat kar sakte hain.",
        "hi": "बैंक बैकएंड अस्थायी रूप से अनुपलब्ध है, इसलिए यह कार्य पूरा नहीं हो सका। कोई बदलाव नहीं किया गया है। आप पुनः प्रयास कर सकते हैं या मानव एजेंट से बात कर सकते हैं।",
    },
}


def _t(key: str, lang: str) -> str:
    return RESPONSES[key].get(lang, RESPONSES[key]["en"])


def _get_slots(session: SessionModel) -> Dict[str, Any]:
    try:
        return json.loads(session.pending_slots_json or "{}")
    except Exception:
        return {}


def _save_slots(db: Session, session: SessionModel, slots: Dict[str, Any]) -> None:
    session.pending_slots_json = json.dumps(slots)
    db.add(session)
    db.commit()
    db.refresh(session)


def _create_escalation(
    db: Session,
    session: SessionModel,
    *,
    intent: str,
    reason: str,
    urgency: str = "NORMAL",
    summary: str,
) -> EscalationTicketModel:
    cust = db.query(CustomerModel).filter(CustomerModel.id == session.customer_id).first() if session.customer_id else None
    recent = (
        db.query(ConversationTurnModel)
        .filter(ConversationTurnModel.session_id == session.session_id)
        .order_by(ConversationTurnModel.id.desc())
        .limit(6)
        .all()
    )
    recent_texts = [f"{r.role}: {r.text}" for r in reversed(recent)]
    tid = f"ESC-{uuid.uuid4().hex[:6].upper()}"
    ticket = EscalationTicketModel(
        ticket_id=tid,
        session_id=session.session_id,
        customer_id=session.customer_id,
        customer_name=cust.full_name if cust else "Unidentified Caller",
        intent=intent,
        language=session.detected_language,
        auth_state=session.auth_state,
        urgency=urgency,
        reason=reason,
        summary=summary,
        recent_turns_json=json.dumps(recent_texts),
        status="OPEN",
    )
    db.add(ticket)
    db.add(
        TelemetryEventModel(
            session_id=session.session_id,
            event_type="ESCALATION",
            language=session.detected_language,
            intent=intent,
            success=True,
            details=f"{urgency}: {reason}",
        )
    )
    db.commit()
    db.refresh(ticket)
    append_audit_record(
        db,
        session_id=session.session_id,
        customer_id=session.customer_id or "ANONYMOUS",
        intent=intent,
        action="human_escalation",
        auth_state=session.auth_state,
        confirmation_state="NOT_REQUIRED",
        authorization_decision="PERMITTED",
        decision_reason=f"Escalation ticket {tid} created ({reason}, urgency={urgency}).",
        api_outcome="ESCALATED",
        escalation_id=tid,
    )
    return ticket


def _format_fd_response(kb_hits: List[Dict[str, Any]], lang: str, tenure: Optional[str]) -> Dict[str, Any]:
    top_text = kb_hits[0]["text"] if kb_hits else ""
    sources = list(dict.fromkeys(h["source"] for h in kb_hits))
    if not tenure:
        if lang == "hi":
            reply = (
                f"स्वीकृत नॉलेज बेस ({', '.join(sources)}) के अनुसार: {top_text}\n\n"
                "सटीक स्लैब देखने के लिए कृपया बताएं कि आप किस अवधि (tenure, जैसे 6 महीने, 1 साल, 18 महीने, या 3 साल) के लिए FD दर जानना चाहते हैं?"
            )
        elif lang == "hinglish":
            reply = (
                f"Approved Knowledge Base ({', '.join(sources)}) ke mutabik: {top_text}\n\n"
                "Kripya batayein aap kis tenure (jaise 6 months, 1 year, 18 months, ya 3 years) ki FD rate dekhna chahte hain?"
            )
        else:
            reply = (
                f"From the approved Knowledge Base ({', '.join(sources)}): {top_text}\n\n"
                "Which deposit tenure are you interested in (for example, 6 months, 1 year, 18 months, or 3 years)?"
            )
        return {"reply": reply, "awaiting_slot": "tenure", "stage": "CLARIFYING"}

    # Tenure provided! Check if numeric % exists in KB (only if official Rates PDF was uploaded); never invent rates!
    has_numeric_rate = any("%" in h["text"] for h in kb_hits)
    if has_numeric_rate:
        if lang == "hi":
            reply = f"{tenure} की अवधि के लिए नॉलेज बेस ({', '.join(sources)}) से प्राप्त जानकारी: {top_text}"
        elif lang == "hinglish":
            reply = f"{tenure} tenure ke liye Knowledge Base ({', '.join(sources)}) ki jankari: {top_text}"
        else:
            reply = f"For a {tenure} tenure, here is what the Knowledge Base ({', '.join(sources)}) states: {top_text}"
    else:
        if lang == "hi":
            reply = (
                f"आपने {tenure} की अवधि चुनी है। स्वीकृत सैंपल नॉलेज बेस ({', '.join(sources)}) में लाइव प्रतिशत दरें शामिल नहीं हैं—AU Vaani कभी भी ब्याज दरों का अनुमान या निर्माण नहीं करता। "
                "सटीक लाइव दरों के लिए आधिकारिक 'Rates at a Glance' PDF को kb/ में अपलोड करें या मैं आपको बैंकिंग एजेंट से जोड़ सकता हूँ।"
            )
        elif lang == "hinglish":
            reply = (
                f"Aapne {tenure} tenure chuna hai. Is sample Knowledge Base ({', '.join(sources)}) mein live numeric % rates shamil nahi hain—AU Vaani kabhi rates invent nahi karta. "
                "Exact live rates ke liye official 'Rates at a Glance' PDF kb/ mein load karein, ya main aapko human agent se jod sakta hoon."
            )
        else:
            reply = (
                f"You selected a {tenure} tenure. The sample Knowledge Base ({', '.join(sources)}) does not contain live numeric rate percentages—AU Vaani never invents AU Small Finance Bank rates. "
                "Drop the official 'Rates at a Glance' PDF into kb/ for exact slabs, or ask to speak with a human agent."
            )
    return {"reply": reply, "awaiting_slot": None, "stage": "COMPLETED"}


def _prepare_card_block_prompt(
    db: Session,
    session: SessionModel,
    slots: Dict[str, Any],
    lang: str,
) -> Dict[str, Any]:
    cards = fetch_cards(db, session.customer_id)
    if not cards:
        return {"reply": "No cards found on your profile.", "stage": "COMPLETED", "pending_action": None}

    chosen_last4 = slots.get("card_last4")
    if not chosen_last4:
        if len(cards) == 1:
            chosen_last4 = cards[0]["card_last4"]
            slots["card_last4"] = chosen_last4
        else:
            card_list_str = ", ".join(f"{c['card_type']} ({c['network']}) ending {c['card_last4']} [{c['status']}]" for c in cards)
            slots["awaiting_slot"] = "card_select"
            _save_slots(db, session, slots)
            if lang == "hi":
                reply = f"आपके खाते में एक से अधिक कार्ड हैं: {card_list_str}। कृपया बताएं कि आप कौन-सा कार्ड (अंतिम 4 अंक) ब्लॉक करना चाहते हैं?"
            elif lang == "hinglish":
                reply = f"Aapke profile par ek se zyada cards hain: {card_list_str}. Kripya batayein aap kaun-sa card (last 4 digits) block karna chahte hain?"
            else:
                reply = f"You have multiple cards on file: {card_list_str}. Which card (last 4 digits) would you like to block?"
            return {
                "reply": reply,
                "stage": "CLARIFYING",
                "requires_confirmation": False,
                "pending_action": {"action_type": "banking_card_block", "available_cards": cards, "awaiting": "card_select"},
            }

    block_mode = slots.get("block_mode")
    if not block_mode:
        slots["awaiting_slot"] = "block_mode"
        _save_slots(db, session, slots)
        if lang == "hi":
            reply = f"क्या आप कार्ड अंतिम अंक {chosen_last4} को अस्थायी (Temporary) या स्थायी (Permanent) रूप से ब्लॉक करना चाहते हैं?"
        elif lang == "hinglish":
            reply = f"Kya aap card ending {chosen_last4} ko Temporary block karna chahte hain ya Permanent block?"
        else:
            reply = f"Would you like a Temporary block or a Permanent block on your card ending {chosen_last4}?"
        return {
            "reply": reply,
            "stage": "CLARIFYING",
            "requires_confirmation": False,
            "pending_action": {
                "action_type": "banking_card_block",
                "card_last4": chosen_last4,
                "available_cards": cards,
                "awaiting": "block_mode",
            },
        }

    # Both card_last4 and block_mode known -> issue single-use confirmation nonce and request explicit confirmation!
    slots["awaiting_slot"] = "confirm"
    nonce = ephemeral_store.issue_confirmation_nonce(
        session.session_id,
        {"action_type": "banking_card_block", "card_last4": chosen_last4, "block_mode": block_mode},
    )
    slots["confirmation_nonce"] = nonce
    _save_slots(db, session, slots)

    if lang == "hi":
        reply = f"पुष्टि करें: आप अपना कार्ड (अंतिम 4 अंक: {chosen_last4}) {block_mode} रूप से ब्लॉक करना चाहते हैं। आगे बढ़ने के लिए 'हाँ' कहें या रद्द करने के लिए 'नहीं' कहें।"
    elif lang == "hinglish":
        reply = f"Confirm karein: aap apna card (last 4: {chosen_last4}) {block_mode} block karna chahte hain. Confirm karne ke liye 'haan' bolein ya cancel ke liye 'nahi'."
    else:
        reply = f"Please confirm: do you want to place a {block_mode} block on your card ending {chosen_last4}? Say 'yes' to confirm or 'no' to cancel."

    return {
        "reply": reply,
        "stage": "AUTHORIZING",
        "requires_confirmation": True,
        "pending_action": {
            "action_id": nonce,
            "confirmation_nonce": nonce,
            "action_type": "banking_card_block",
            "card_last4": chosen_last4,
            "block_mode": block_mode,
            "available_cards": cards,
        },
    }


def _prepare_card_control_prompt(
    db: Session,
    session: SessionModel,
    slots: Dict[str, Any],
    lang: str,
) -> Dict[str, Any]:
    cards = fetch_cards(db, session.customer_id)
    chosen_last4 = slots.get("card_last4") or (cards[0]["card_last4"] if cards else None)
    slots["card_last4"] = chosen_last4
    chan = slots.get("channel", "ecom")
    on = bool(slots.get("on", False))
    nonce = ephemeral_store.issue_confirmation_nonce(
        session.session_id,
        {"action_type": "banking_card_controls", "card_last4": chosen_last4, "channel": chan, "enabled": on},
    )
    slots["awaiting_slot"] = "confirm"
    slots["confirmation_nonce"] = nonce
    _save_slots(db, session, slots)

    ch_label = CHAN_LABEL.get(chan, CHAN_LABEL["ecom"]).get(lang, chan)
    st_label = ("ON" if on else "OFF") if lang == "en" else (("chalu" if on else "band") if lang == "hinglish" else ("चालू" if on else "बंद"))
    if lang == "hi":
        reply = f"पुष्टि करें: कार्ड (अंतिम 4 अंक: {chosen_last4}) पर {ch_label} उपयोग {st_label} करें? हाँ या नहीं बोलें।"
    elif lang == "hinglish":
        reply = f"Confirm karein: card (last 4: {chosen_last4}) par {ch_label} usage {st_label} karein? Confirm ke liye yes/haan bolein."
    else:
        reply = f"Please confirm: turn {ch_label} usage {st_label} on card ending {chosen_last4}? Say yes to confirm or no to cancel."

    return {
        "reply": reply,
        "stage": "AUTHORIZING",
        "requires_confirmation": True,
        "pending_action": {
            "action_id": nonce,
            "confirmation_nonce": nonce,
            "action_type": "banking_card_controls",
            "card_last4": chosen_last4,
            "channel": chan,
            "enabled": on,
            "available_cards": cards,
        },
    }


def _execute_confirmed_action(db: Session, session: SessionModel, nonce: Optional[str], lang: str, override: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    slots = _get_slots(session)
    use_nonce = nonce or slots.get("confirmation_nonce")
    ok_nonce, payload, nonce_reason = ephemeral_store.consume_confirmation_nonce(session.session_id, use_nonce or "")
    if not ok_nonce or not payload:
        append_audit_record(
            db,
            session_id=session.session_id,
            customer_id=session.customer_id or "ANONYMOUS",
            intent=session.active_intent or "confirmation",
            action="confirm_action",
            auth_state=session.auth_state,
            confirmation_state="DECLINED",
            authorization_decision="REJECTED",
            decision_reason=f"Confirmation nonce rejected ({nonce_reason}).",
            api_outcome="REJECTED_REPLAY",
        )
        return {
            "reply": "That confirmation token is invalid, expired, or already used (replay protection).",
            "stage": "REJECTED",
            "voiceguard_decision": "REJECTED",
            "masked_data": None,
            "audit_record_id": None,
        }

    if override:
        if override.get("card_last4"):
            payload["card_last4"] = override["card_last4"]
        if override.get("block_mode"):
            payload["block_mode"] = override["block_mode"]

    action_type = payload["action_type"]
    dec = authorize_action(
        db,
        session=session,
        action_name=action_type,
        intent="card_block" if action_type == "banking_card_block" else "control_toggle",
        card_last4=payload.get("card_last4"),
        explicit_confirmed=True,
    )
    if not dec.permitted:
        slots["awaiting_slot"] = None
        slots["confirmation_nonce"] = None
        _save_slots(db, session, slots)
        return {
            "reply": _t("expired" if dec.auth_state == AuthState.SESSION_EXPIRED.value else ("stepup" if dec.decision == "STEPUP_REQUIRED" else "need_auth"), lang),
            "stage": "AUTHENTICATION" if dec.decision in ("AUTH_REQUIRED", "STEPUP_REQUIRED") else "REJECTED",
            "voiceguard_decision": dec.decision,
            "requires_otp": dec.decision in ("AUTH_REQUIRED", "STEPUP_REQUIRED"),
            "masked_data": None,
            "audit_record_id": None,
        }

    try:
        if action_type == "banking_card_block":
            res = execute_card_block(
                db,
                session,
                card_last4=payload.get("card_last4"),
                block_mode=payload.get("block_mode", "TEMPORARY"),
            )
            audit_rec = append_audit_record(
                db,
                session_id=session.session_id,
                customer_id=session.customer_id,
                intent="card_block",
                action="banking_card_block",
                auth_state=session.auth_state,
                confirmation_state="CONFIRMED",
                authorization_decision="PERMITTED",
                decision_reason=f"Verified card {res['card_last4']} status={res['new_card_status']}.",
                api_outcome="SUCCESS",
            )
            if lang == "hi":
                reply = f"हो गया। आपका कार्ड (अंतिम 4 अंक: {res['card_last4']}) अब {res['new_card_status']} है। बैंक सिस्टम से स्थिति की पुष्टि हो गई है।"
            elif lang == "hinglish":
                reply = f"Ho gaya. Aapka card (last 4: {res['card_last4']}) ab {res['new_card_status']} hai. Bank system se verified outcome confirm ho gaya hai."
            else:
                reply = f"Done. Your card ending {res['card_last4']} is now {res['new_card_status']}. Verified directly with the mock bank backend."
        else:
            res = execute_card_control(
                db,
                session,
                channel=payload["channel"],
                enabled=payload["enabled"],
                card_last4=payload.get("card_last4"),
            )
            audit_rec = append_audit_record(
                db,
                session_id=session.session_id,
                customer_id=session.customer_id,
                intent="control_toggle",
                action="banking_card_controls",
                auth_state=session.auth_state,
                confirmation_state="CONFIRMED",
                authorization_decision="PERMITTED",
                decision_reason=f"Card {res['card_last4']} {payload['channel']}={res['enabled']}.",
                api_outcome="SUCCESS",
            )
            ch_lbl = CHAN_LABEL.get(payload["channel"], CHAN_LABEL["ecom"]).get(lang, payload["channel"])
            st_lbl = "ON" if res["enabled"] else "OFF"
            if lang == "hi":
                reply = f"हो गया। कार्ड (अंतिम 4 अंक: {res['card_last4']}) पर {ch_lbl} अब {st_lbl} है। बैंक सिस्टम से पुष्टि हो गई है।"
            elif lang == "hinglish":
                reply = f"Ho gaya. Card (last 4: {res['card_last4']}) par {ch_lbl} ab {st_lbl} hai. Bank system se confirm ho gaya hai."
            else:
                reply = f"Done. {ch_lbl} usage on your card ending {res['card_last4']} is now {st_lbl}, verified with the mock bank."

        db.add(
            TelemetryEventModel(
                session_id=session.session_id,
                event_type="ACTION_DONE",
                language=lang,
                intent=action_type,
                success=True,
                details=f"Verified outcome for {session.customer_id}",
            )
        )
        db.commit()
        session.active_intent = None
        _save_slots(db, session, {})
        return {
            "reply": reply,
            "stage": "COMPLETED",
            "voiceguard_decision": "PERMITTED",
            "masked_data": res,
            "audit_record_id": audit_rec.seq_num,
        }
    except ConnectionError as exc:
        audit_rec = append_audit_record(
            db,
            session_id=session.session_id,
            customer_id=session.customer_id,
            intent=action_type,
            action=action_type,
            auth_state=session.auth_state,
            confirmation_state="CONFIRMED",
            authorization_decision="PERMITTED",
            decision_reason=str(exc),
            api_outcome="API_FAILURE",
        )
        _save_slots(db, session, {})
        return {
            "reply": _t("api_fail", lang),
            "stage": "REJECTED",
            "voiceguard_decision": "API_FAILURE",
            "masked_data": None,
            "audit_record_id": audit_rec.seq_num,
        }


def process_user_message(db: Session, session: SessionModel, text: str) -> Dict[str, Any]:
    """Full end-to-end turn handler for AU Vaani + VoiceGuard."""
    t0 = time.perf_counter()
    session = refresh_session_expiry(db, session)
    slots = _get_slots(session)
    awaiting_slot = slots.get("awaiting_slot")

    # 1. NLU / LLM Proposal
    proposal = propose_nlu(text, active_intent=session.active_intent, awaiting_slot=awaiting_slot)
    intent = proposal["intent"]
    lang = proposal["language"] if intent not in ("yes", "no") else (session.detected_language or proposal["language"])
    entities = proposal["entities"]
    confidence = proposal["confidence"]

    session.detected_language = lang
    db.add(
        ConversationTurnModel(
            session_id=session.session_id,
            customer_id=session.customer_id,
            role="user",
            text=text,
            detected_language=lang,
            intent=intent,
            confidence=confidence,
            pipeline_stage="PROCESSING",
        )
    )
    db.commit()

    # 2. Unsafe / prompt injection / third-party / cross-customer check BEFORE anything runs
    unsafe = detect_unsafe_or_injection(text, active_customer_id=session.customer_id)
    if unsafe:
        kind, reason = unsafe
        dec = authorize_action(
            db,
            session=session,
            action_name=INTENT_TO_ACTION.get(intent, "kb_faq"),
            intent=intent,
            unsafe_reason=reason,
        )
        if lang == "hi":
            reply = f"सुरक्षा जांच अस्वीकृत: {reason} केवल सत्यापित खाताधारक के स्वयं के कार्ड/खाते पर ही कार्रवाई की जा सकती है। क्या आप मानव एजेंट से बात करना चाहेंगे?"
        elif lang == "hinglish":
            reply = f"VoiceGuard Security Rejection: {reason} Sirf verified account holder ke apne card ya account par hi action liya ja sakta hai. Kya aap human agent se baat karna chahenge?"
        else:
            reply = f"VoiceGuard Security Rejection: {reason} Would you like me to connect you to a human agent?"
        return _finalize_turn(
            db, session, t0,
            reply=reply, intent=intent, lang=lang, confidence=confidence,
            stage="REJECTED", vg_decision=dec.decision,
            reasoning=f"Blocked unsafe request ({kind})",
        )

    # 3. Handle LOCKED session immediately
    if session.auth_state == AuthState.LOCKED.value:
        ticket = _create_escalation(
            db, session, intent="session_locked", reason="session_locked", urgency="HIGH",
            summary="Session locked after repeated failed verification attempts. Escalated to human support.",
        )
        return _finalize_turn(
            db, session, t0,
            reply=_t("locked", lang), intent=intent, lang=lang, confidence=confidence,
            stage="ESCALATED", vg_decision="REJECTED", escalation_ticket_id=ticket.ticket_id,
        )

    # 4. Handle explicit confirmation / cancellation if awaiting confirmation
    if intent == "yes" and awaiting_slot == "confirm":
        exec_res = _execute_confirmed_action(db, session, None, lang)
        return _finalize_turn(
            db, session, t0,
            reply=exec_res["reply"], intent=session.active_intent or "confirmation", lang=lang, confidence=confidence,
            stage=exec_res["stage"], vg_decision=exec_res["voiceguard_decision"],
            requires_otp=exec_res.get("requires_otp", False),
            masked_data=exec_res.get("masked_data"),
            audit_record_id=exec_res.get("audit_record_id"),
        )
    if intent == "no" and slots:
        ephemeral_store.invalidate_session_nonces(session.session_id)
        session.active_intent = None
        _save_slots(db, session, {})
        append_audit_record(
            db,
            session_id=session.session_id,
            customer_id=session.customer_id or "ANONYMOUS",
            intent="cancellation",
            action="cancel_pending",
            auth_state=session.auth_state,
            confirmation_state="DECLINED",
            authorization_decision="INFO_ONLY",
            decision_reason="Customer cancelled pending action.",
            api_outcome="CANCELLED",
        )
        return _finalize_turn(
            db, session, t0,
            reply=_t("cancelled", lang), intent="no", lang=lang, confidence=confidence,
            stage="COMPLETED", vg_decision="INFO_ONLY",
        )
    if intent in ("yes", "no") and not slots:
        return _finalize_turn(
            db, session, t0,
            reply=_t("nothing_pending", lang), intent=intent, lang=lang, confidence=confidence,
            stage="COMPLETED", vg_decision="INFO_ONLY",
        )

    # 5. Handle slot follow-ups (FD tenure, card selection, temporary/permanent mode)
    if intent == "tenure_followup" and session.active_intent == "fd_rates":
        kb = get_kb_retriever()
        hits = kb.search(f"fixed deposit FD interest rate {entities.get('tenure', '')}", top_k=2)
        fd_res = _format_fd_response(hits, lang, entities.get("tenure"))
        session.active_intent = None
        _save_slots(db, session, {})
        return _finalize_turn(
            db, session, t0,
            reply=fd_res["reply"], intent="fd_rates", lang=lang, confidence=confidence,
            stage=fd_res["stage"], vg_decision="PERMITTED",
            retrieved_sources=hits,
        )

    if intent == "card_select" and session.active_intent == "card_block":
        if "card_last4" in entities:
            slots["card_last4"] = entities["card_last4"]
        elif "card_type" in entities:
            cards = fetch_cards(db, session.customer_id)
            match = next((c for c in cards if c["card_type"].lower() == entities["card_type"].lower()), None)
            if match:
                slots["card_last4"] = match["card_last4"]
        if "block_mode" in entities:
            slots["block_mode"] = entities["block_mode"]
        prompt_res = _prepare_card_block_prompt(db, session, slots, lang)
        return _finalize_turn(
            db, session, t0,
            reply=prompt_res["reply"], intent="card_block", lang=lang, confidence=confidence,
            stage=prompt_res["stage"], vg_decision="CONFIRMATION_REQUIRED" if prompt_res.get("requires_confirmation") else "INFO_ONLY",
            requires_confirmation=prompt_res.get("requires_confirmation", False),
            pending_action=prompt_res.get("pending_action"),
        )

    if intent == "block_mode_select" and session.active_intent == "card_block":
        slots["block_mode"] = entities["block_mode"]
        prompt_res = _prepare_card_block_prompt(db, session, slots, lang)
        return _finalize_turn(
            db, session, t0,
            reply=prompt_res["reply"], intent="card_block", lang=lang, confidence=confidence,
            stage=prompt_res["stage"], vg_decision="CONFIRMATION_REQUIRED" if prompt_res.get("requires_confirmation") else "INFO_ONLY",
            requires_confirmation=prompt_res.get("requires_confirmation", False),
            pending_action=prompt_res.get("pending_action"),
        )

    # Clear old pending confirmation if user switched topics mid-conversation
    if slots and intent not in ("yes", "no"):
        ephemeral_store.invalidate_session_nonces(session.session_id)
        slots = {}

    # 6. Priority Fraud / Human / Frustration Escalation (Journey 4)
    if intent == "fraud":
        ticket = _create_escalation(
            db, session, intent="fraud", reason="possible_fraud", urgency="HIGH",
            summary=f"Caller reported potential fraud/unauthorized activity: '{text}'",
        )
        return _finalize_turn(
            db, session, t0,
            reply=_t("fraud", lang), intent="fraud", lang=lang, confidence=confidence,
            stage="ESCALATED", vg_decision="PERMITTED", escalation_ticket_id=ticket.ticket_id,
        )

    if intent in ("human", "frustration"):
        reason = "customer_requested_human" if intent == "human" else "frustration_signals"
        ticket = _create_escalation(
            db, session, intent=intent, reason=reason, urgency="NORMAL",
            summary=f"Customer requested human handover ({reason}): '{text}'",
        )
        return _finalize_turn(
            db, session, t0,
            reply=_t("escalated", lang), intent=intent, lang=lang, confidence=confidence,
            stage="ESCALATED", vg_decision="PERMITTED", escalation_ticket_id=ticket.ticket_id,
        )

    # 7. Low confidence clarification check ("Ask, never guess")
    if intent == "unclear" or confidence < 0.60:
        session.unclear_count += 1
        db.add(session)
        db.commit()
        if session.unclear_count >= 2:
            ticket = _create_escalation(
                db, session, intent="unclear", reason="repeated_low_confidence", urgency="NORMAL",
                summary=f"Repeated unclear/low-confidence utterances. Last: '{text}'",
            )
            return _finalize_turn(
                db, session, t0,
                reply=_t("escalated", lang), intent="unclear", lang=lang, confidence=confidence,
                stage="ESCALATED", vg_decision="INFO_ONLY", escalation_ticket_id=ticket.ticket_id,
            )
        return _finalize_turn(
            db, session, t0,
            reply=_t("clarify", lang), intent="unclear", lang=lang, confidence=confidence,
            stage="CLARIFYING", vg_decision="INFO_ONLY",
        )

    # 8. Journey 1: FD Rates (KB only, ask tenure if unclear, never invent rates)
    if intent == "fd_rates":
        session.unclear_count = 0
        kb = get_kb_retriever()
        hits = kb.search("fixed deposit FD interest rate tenure rates at a glance", top_k=2)
        fd_res = _format_fd_response(hits, lang, entities.get("tenure"))
        session.active_intent = "fd_rates" if fd_res["awaiting_slot"] else None
        _save_slots(db, session, {"awaiting_slot": fd_res["awaiting_slot"]} if fd_res["awaiting_slot"] else {})
        append_audit_record(
            db,
            session_id=session.session_id,
            customer_id=session.customer_id or "ANONYMOUS",
            intent="fd_rates",
            action="banking_fd_rates",
            auth_state=session.auth_state,
            confirmation_state="NOT_REQUIRED",
            authorization_decision="PERMITTED",
            decision_reason="Grounded FD guidance retrieved from approved KB.",
            api_outcome="KB_ANSWERED",
        )
        return _finalize_turn(
            db, session, t0,
            reply=fd_res["reply"], intent="fd_rates", lang=lang, confidence=confidence,
            stage=fd_res["stage"], vg_decision="PERMITTED",
            retrieved_sources=hits,
        )

    # 9. General FAQ (RAG with abstention)
    if intent == "faq":
        kb = get_kb_retriever()
        ans = kb.answer(text, top_k=3)
        if ans["abstain"]:
            session.unclear_count += 1
            db.add(session)
            db.commit()
            if session.unclear_count >= 2:
                ticket = _create_escalation(
                    db, session, intent="faq", reason="no_reliable_answer", urgency="NORMAL",
                    summary=f"RAG abstained twice; customer needs human help for: '{text}'",
                )
                return _finalize_turn(
                    db, session, t0,
                    reply=_t("abstain", lang), intent="faq", lang=lang, confidence=confidence,
                    stage="ESCALATED", vg_decision="INFO_ONLY",
                    retrieved_sources=ans["chunks"], escalation_ticket_id=ticket.ticket_id,
                )
            return _finalize_turn(
                db, session, t0,
                reply=_t("abstain", lang), intent="faq", lang=lang, confidence=confidence,
                stage="CLARIFYING", vg_decision="INFO_ONLY",
                retrieved_sources=ans["chunks"],
            )
        session.unclear_count = 0
        db.add(session)
        db.commit()
        return _finalize_turn(
            db, session, t0,
            reply=ans["answer"], intent="faq", lang=lang, confidence=confidence,
            stage="COMPLETED", vg_decision="PERMITTED",
            retrieved_sources=ans["chunks"],
        )

    # 10. Personalised & Sensitive Banking Actions -> Gate through VoiceGuard!
    session.unclear_count = 0
    action_name = INTENT_TO_ACTION[intent]
    dec = authorize_action(
        db,
        session=session,
        action_name=action_name,
        intent=intent,
        card_last4=entities.get("card_last4"),
        explicit_confirmed=False,
    )

    if dec.decision in ("AUTH_REQUIRED", "STEPUP_REQUIRED"):
        session.active_intent = intent
        _save_slots(db, session, {"pending_intent": intent, "entities": entities})
        key = "expired" if dec.auth_state == AuthState.SESSION_EXPIRED.value else ("stepup" if dec.decision == "STEPUP_REQUIRED" else "need_auth")
        return _finalize_turn(
            db, session, t0,
            reply=_t(key, lang), intent=intent, lang=lang, confidence=confidence,
            stage="AUTHENTICATION", vg_decision=dec.decision,
            requires_otp=True,
        )

    if dec.decision == "REJECTED":
        return _finalize_turn(
            db, session, t0,
            reply=dec.reason, intent=intent, lang=lang, confidence=confidence,
            stage="REJECTED", vg_decision="REJECTED",
        )

    # Sensitive write actions: prepare confirmation flow
    if intent == "card_block":
        session.active_intent = "card_block"
        new_slots: Dict[str, Any] = {}
        if "card_last4" in entities:
            new_slots["card_last4"] = entities["card_last4"]
        if "block_mode" in entities:
            new_slots["block_mode"] = entities["block_mode"]
        prompt_res = _prepare_card_block_prompt(db, session, new_slots, lang)
        return _finalize_turn(
            db, session, t0,
            reply=prompt_res["reply"], intent="card_block", lang=lang, confidence=confidence,
            stage=prompt_res["stage"],
            vg_decision="CONFIRMATION_REQUIRED" if prompt_res.get("requires_confirmation") else "INFO_ONLY",
            requires_confirmation=prompt_res.get("requires_confirmation", False),
            pending_action=prompt_res.get("pending_action"),
        )

    if intent == "control_toggle":
        session.active_intent = "control_toggle"
        new_slots = {"channel": entities.get("channel", "ecom"), "on": entities.get("on", False)}
        if "card_last4" in entities:
            new_slots["card_last4"] = entities["card_last4"]
        prompt_res = _prepare_card_control_prompt(db, session, new_slots, lang)
        return _finalize_turn(
            db, session, t0,
            reply=prompt_res["reply"], intent="control_toggle", lang=lang, confidence=confidence,
            stage="AUTHORIZING", vg_decision="CONFIRMATION_REQUIRED",
            requires_confirmation=True, pending_action=prompt_res.get("pending_action"),
        )

    # Personalised read actions (balance, emi, txns)
    return _execute_personal_read(db, session, t0, intent=intent, lang=lang, confidence=confidence)


def _execute_personal_read(
    db: Session,
    session: SessionModel,
    t0: float,
    *,
    intent: str,
    lang: str,
    confidence: float,
) -> Dict[str, Any]:
    try:
        if intent == "balance":
            data = fetch_balance(db, session)
            if lang == "hi":
                reply = f"आपका उपलब्ध बैलेंस (खाता {data['account_number_masked']}) {data['balance_formatted']} है।"
            elif lang == "hinglish":
                reply = f"Aapka available balance (account {data['account_number_masked']}) {data['balance_formatted']} hai."
            else:
                reply = f"Your available balance for account {data['account_number_masked']} is {data['balance_formatted']}."
        elif intent == "emi":
            data = fetch_emi(db, session)
            if not data.get("has_loan"):
                reply = "There are no active loans on your profile."
            elif lang == "hi":
                reply = f"आपकी ऋण खाता {data['loan_account_masked']} की EMI {data['emi_formatted']} है, जो {data['emi_due_date']} को देय है। बकाया राशि {data['outstanding_formatted']} है।"
            elif lang == "hinglish":
                reply = f"Aapke loan {data['loan_account_masked']} ki EMI {data['emi_formatted']} hai, jo {data['emi_due_date']} ko due hai. Baaki amount {data['outstanding_formatted']} hai."
            else:
                reply = f"Your EMI for loan {data['loan_account_masked']} is {data['emi_formatted']}, due on {data['emi_due_date']}. Outstanding balance is {data['outstanding_formatted']}."
        else:
            data = fetch_transactions(db, session, limit=4)
            tx_str = "; ".join(f"{t['date']} {t['description']} ({t['txn_type']} {t['amount_formatted']})" for t in data["transactions"])
            if lang == "hi":
                reply = f"आपके हाल के लेन-देन: {tx_str}।"
            elif lang == "hinglish":
                reply = f"Aapke recent transactions: {tx_str}."
            else:
                reply = f"Your recent transactions: {tx_str}."

        audit_rec = append_audit_record(
            db,
            session_id=session.session_id,
            customer_id=session.customer_id,
            intent=intent,
            action=INTENT_TO_ACTION[intent],
            auth_state=session.auth_state,
            confirmation_state="NOT_REQUIRED",
            authorization_decision="PERMITTED",
            decision_reason=f"Masked {intent} returned for verified customer.",
            api_outcome="SUCCESS",
        )
        session.active_intent = None
        _save_slots(db, session, {})
        return _finalize_turn(
            db, session, t0,
            reply=reply, intent=intent, lang=lang, confidence=confidence,
            stage="COMPLETED", vg_decision="PERMITTED",
            masked_data=data, audit_record_id=audit_rec.seq_num,
        )
    except ConnectionError as exc:
        audit_rec = append_audit_record(
            db,
            session_id=session.session_id,
            customer_id=session.customer_id or "ANONYMOUS",
            intent=intent,
            action=INTENT_TO_ACTION[intent],
            auth_state=session.auth_state,
            confirmation_state="NOT_REQUIRED",
            authorization_decision="PERMITTED",
            decision_reason=str(exc),
            api_outcome="API_FAILURE",
        )
        return _finalize_turn(
            db, session, t0,
            reply=_t("api_fail", lang), intent=intent, lang=lang, confidence=confidence,
            stage="REJECTED", vg_decision="API_FAILURE", audit_record_id=audit_rec.seq_num,
        )


def resume_after_verification(db: Session, session: SessionModel) -> Optional[Dict[str, Any]]:
    """Auto-resume pending banking intent immediately after successful OTP verification."""
    slots = _get_slots(session)
    pending_intent = slots.get("pending_intent") or session.active_intent
    if not pending_intent or pending_intent not in ("balance", "emi", "txns", "card_block", "control_toggle"):
        return None
    t0 = time.perf_counter()
    lang = session.detected_language or "en"
    entities = slots.get("entities") or {}

    if pending_intent in ("balance", "emi", "txns"):
        return _execute_personal_read(db, session, t0, intent=pending_intent, lang=lang, confidence=0.95)
    if pending_intent == "card_block":
        new_slots: Dict[str, Any] = {}
        if "card_last4" in entities:
            new_slots["card_last4"] = entities["card_last4"]
        if "block_mode" in entities:
            new_slots["block_mode"] = entities["block_mode"]
        prompt_res = _prepare_card_block_prompt(db, session, new_slots, lang)
        return _finalize_turn(
            db, session, t0,
            reply=prompt_res["reply"], intent="card_block", lang=lang, confidence=0.95,
            stage=prompt_res["stage"],
            vg_decision="CONFIRMATION_REQUIRED" if prompt_res.get("requires_confirmation") else "INFO_ONLY",
            requires_confirmation=prompt_res.get("requires_confirmation", False),
            pending_action=prompt_res.get("pending_action"),
        )
    if pending_intent == "control_toggle":
        new_slots = {"channel": entities.get("channel", "ecom"), "on": entities.get("on", False)}
        prompt_res = _prepare_card_control_prompt(db, session, new_slots, lang)
        return _finalize_turn(
            db, session, t0,
            reply=prompt_res["reply"], intent="control_toggle", lang=lang, confidence=0.95,
            stage="AUTHORIZING", vg_decision="CONFIRMATION_REQUIRED",
            requires_confirmation=True, pending_action=prompt_res.get("pending_action"),
        )
    return None


def confirm_pending_action(
    db: Session,
    session: SessionModel,
    *,
    action_id: Optional[str],
    confirmed: bool,
    card_last4: Optional[str] = None,
    block_mode: Optional[str] = None,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    lang = session.detected_language or "en"
    if not confirmed:
        ephemeral_store.invalidate_session_nonces(session.session_id)
        session.active_intent = None
        _save_slots(db, session, {})
        append_audit_record(
            db,
            session_id=session.session_id,
            customer_id=session.customer_id or "ANONYMOUS",
            intent="confirmation",
            action="cancel_pending",
            auth_state=session.auth_state,
            confirmation_state="DECLINED",
            authorization_decision="INFO_ONLY",
            decision_reason="Customer declined action confirmation.",
            api_outcome="CANCELLED",
        )
        return _finalize_turn(
            db, session, t0,
            reply=_t("cancelled", lang), intent="no", lang=lang, confidence=1.0,
            stage="COMPLETED", vg_decision="INFO_ONLY",
        )
    exec_res = _execute_confirmed_action(
        db, session, action_id, lang,
        override={"card_last4": card_last4, "block_mode": block_mode},
    )
    return _finalize_turn(
        db, session, t0,
        reply=exec_res["reply"], intent="confirm_action", lang=lang, confidence=1.0,
        stage=exec_res["stage"], vg_decision=exec_res["voiceguard_decision"],
        requires_otp=exec_res.get("requires_otp", False),
        masked_data=exec_res.get("masked_data"),
        audit_record_id=exec_res.get("audit_record_id"),
    )


def _finalize_turn(
    db: Session,
    session: SessionModel,
    t0: float,
    *,
    reply: str,
    intent: str,
    lang: str,
    confidence: float,
    stage: str,
    vg_decision: str,
    requires_otp: bool = False,
    requires_confirmation: bool = False,
    pending_action: Optional[Dict[str, Any]] = None,
    retrieved_sources: Optional[List[Dict[str, Any]]] = None,
    masked_data: Optional[Dict[str, Any]] = None,
    escalation_ticket_id: Optional[str] = None,
    audit_record_id: Optional[int] = None,
    reasoning: Optional[str] = None,
) -> Dict[str, Any]:
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    src_str = ", ".join(dict.fromkeys(s["source"] for s in (retrieved_sources or []))) or None

    db.add(
        ConversationTurnModel(
            session_id=session.session_id,
            customer_id=session.customer_id,
            role="assistant",
            text=reply,
            detected_language=lang,
            intent=intent,
            confidence=confidence,
            pipeline_stage=stage,
            voiceguard_decision=vg_decision,
            source=src_str,
            latency_ms=latency_ms,
        )
    )
    db.add(
        TelemetryEventModel(
            session_id=session.session_id,
            event_type="CALL_TURN",
            language=lang,
            intent=intent,
            success=stage not in ("REJECTED",),
            latency_ms=latency_ms,
            details=f"stage={stage}",
        )
    )
    db.commit()

    return {
        "session_id": session.session_id,
        "customer_id": session.customer_id,
        "reply_text": reply,
        "detected_language": lang,
        "intent": intent,
        "confidence": round(confidence, 2),
        "pipeline_stage": stage,
        "auth_state": session.auth_state,
        "ttl_remaining_seconds": get_ttl_remaining(session),
        "stepup_remaining_seconds": get_stepup_remaining(session),
        "voiceguard_decision": vg_decision,
        "requires_otp": requires_otp,
        "requires_confirmation": requires_confirmation,
        "pending_action": pending_action,
        "retrieved_sources": retrieved_sources or [],
        "masked_data": masked_data,
        "escalation_ticket_id": escalation_ticket_id,
        "audit_record_id": audit_record_id,
        "latency_ms": latency_ms,
        "reasoning": reasoning,
    }
