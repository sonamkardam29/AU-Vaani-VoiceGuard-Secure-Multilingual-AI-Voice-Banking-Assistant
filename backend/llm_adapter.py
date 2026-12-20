"""Tool-restricted LLM & NLU Proposal Adapter for AU Vaani.

Outputs strict JSON proposals:
  {
    "intent": "...",
    "language": "hi" | "en" | "hinglish",
    "entities": {...},
    "confidence": 0.0..1.0,
    "reasoning": "..."
  }

Reuses vaani.app.nlu rules and extends them with confidence scoring, noisy-text
normalization, entity extraction (tenure, card_last4, block_mode, channel), and
optional Gemini / OpenAI-compatible provider calls. Runs 100% offline with zero keys.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

import httpx

from backend.config import get_settings
from vaani.app import nlu as base_nlu

ALLOWED_INTENTS = {
    "fd_rates",
    "faq",
    "balance",
    "emi",
    "txns",
    "card_block",
    "control_toggle",
    "fraud",
    "human",
    "frustration",
    "yes",
    "no",
    "tenure_followup",
    "card_select",
    "block_mode_select",
    "unclear",
}

NOISY_NORMALIZATION = [
    (r"\bblnce\b|\bbalnce\b|\bbalnc\b|\bbalancee\b|\bbalans\b", "balance"),
    (r"\bintrest\b|\binterst\b|\binterset\b|\bbyajj\b", "interest"),
    (r"\bblck\b|\bblok\b|\bbloak\b|\bblockk\b", "block"),
    (r"\bemai\b|\bemii\b|\binstlment\b|\binstallmnt\b", "emi"),
    (r"\bhumn\b|\bhumann\b|\bagnt\b|\bejent\b", "agent"),
    (r"\btrnsaction\b|\btransacton\b|\btxns\b|\bstatment\b", "transaction"),
    (r"\btmp\b|\btemprary\b|\btemporari\b|\btemp\b", "temporary"),
    (r"\bperm\b|\bpermnent\b|\bpermanant\b", "permanent"),
    (r"\bcrdt\b|\bdeebit\b|\bcrad\b|\bkaard\b", "card"),
    (r"\bfixd\b|\bffd\b", "fd"),
    (r"\bmonhts\b|\bmnths\b|\bmahina\b|\bmahine\b|\bmaheene\b|महीने|महीना", "months"),
    (r"\bsaal\b|\byr\b|\byrs\b|\bvarsh\b|साल|वर्ष", "years"),
    (r"सीनियर\s*सिटिजन|वरिष्ठ\s*नागरिक", "senior"),
    (r"अस्थायी", "temporary"),
    (r"स्थायी", "permanent"),
]

# Unambiguous Hinglish words (excluding English homographs like 'me', 'do', 'to', 'no')
EXTENDED_HINGLISH_WORDS = (base_nlu.HINGLISH - {"me", "do"}) | {
    "kardo", "bataiye", "bataye", "chalu", "band", "paise", "khate", "kist",
    "byaj", "kitni", "mera", "meri", "mere", "aapka", "humara", "kripya",
    "samjha", "nahin", "haanji", "bhai", "behen", "patni", "biwi", "pati",
    "lagta", "hua", "hui", "gaya", "gayi", "mahine", "saal", "ruko",
    "turant", "abhi", "karna", "karni", "karne", "chahiye", "milega", "hogaya",
    "batao", "karo", "kya", "hai", "hain", "kab", "kitna", "nahi", "haan",
    "mujhe", "apna", "mein", "ka", "ki", "ke", "se", "ko", "par", "farak",
    "hisab", "dikhao", "ghum", "janni", "hogi", "chal", "rahi", "milta",
}


def normalize_text(text: str) -> str:
    t = (text or "").strip()
    low = t.lower()
    for pat, rep in NOISY_NORMALIZATION:
        low = re.sub(pat, rep, low)
    return low


def detect_language(text: str) -> str:
    raw = text or ""
    if base_nlu.DEVANAGARI.search(raw):
        return "hi"
    words = set(re.findall(r"[a-z]+", raw.lower()))
    if len(words & EXTENDED_HINGLISH_WORDS) >= 1:
        return "hinglish"
    return "en"


def extract_entities(text: str, active_intent: Optional[str] = None) -> Dict[str, Any]:
    norm = normalize_text(text)
    entities: Dict[str, Any] = {}

    # Tenure extraction (e.g., "18 months", "1 year", "3 years", "90 days")
    m_ten = re.search(r"(\d+)\s*(day|days|din|month|months|years|year)\b", norm)
    if m_ten:
        num = m_ten.group(1)
        unit = m_ten.group(2)
        if unit in ("din", "day", "days"):
            unit = "days"
        elif unit in ("month", "months"):
            unit = "months"
        else:
            unit = "years"
        entities["tenure"] = f"{num} {unit}"

    # Customer category
    if re.search(r"senior|buzurg|वरिष्ठ", norm):
        entities["customer_category"] = "senior"
    elif re.search(r"regular|normal|general", norm):
        entities["customer_category"] = "regular"

    # Card last 4 digits
    m_l4 = re.search(r"(?:card|ending|last|digit|number|no\.?)?\s*#?\b(\d{4})\b", norm)
    if m_l4:
        entities["card_last4"] = m_l4.group(1)

    # Card type
    if re.search(r"\bcredit\b|क्रेडिट", norm):
        entities["card_type"] = "Credit"
    elif re.search(r"\bdebit\b|डेबिट", norm):
        entities["card_type"] = "Debit"

    # Block mode
    if re.search(r"temporary|temp|अस्थायी|thodi der", norm):
        entities["block_mode"] = "TEMPORARY"
    elif re.search(r"permanent|forever|हमे?शा|स्थायी", norm):
        entities["block_mode"] = "PERMANENT"

    # Channel controls with mid-sentence correction ("ATM nahi, online band karo")
    ch = None
    last_match = None
    for m in re.finditer(r"atm|e-?com|online|\bpos\b|international|intl|एटीएम|ऑनलाइन|पीओएस|अंतर्राष्ट्रीय", norm):
        last_match = m.group()
    if last_match:
        if "atm" in last_match or "एटीएम" in last_match:
            ch = "atm"
        elif "pos" in last_match or "पीओएस" in last_match:
            ch = "pos"
        elif "intl" in last_match or "international" in last_match or "अंतर्राष्ट्रीय" in last_match:
            ch = "intl"
        else:
            ch = "ecom"
        entities["channel"] = ch
        entities["on"] = not bool(re.search(r"band|off|disable|block|बंद|रोक|stop", norm))

    return entities


def _split_correction_clause(norm: str) -> str:
    """If the user corrects themselves mid-sentence ('... actually ...' / '... nahi, ...'), focus on latest clause."""
    markers = [r"\bactually\b", r"\bsorry\b", r"\bwait\b", r"\bmatlab\b", r"\bnahi,\s*", r"\bno,\s*", r"मतलब", r"नहीं,"]
    latest_pos = -1
    latest_len = 0
    for pat in markers:
        for m in re.finditer(pat, norm):
            if m.start() >= latest_pos:
                latest_pos = m.start()
                latest_len = len(m.group())
    if latest_pos >= 0 and latest_pos + latest_len < len(norm) - 3:
        tail = norm[latest_pos + latest_len :].strip()
        if len(tail.split()) >= 2:
            return tail
    return norm


def rule_based_propose(
    text: str,
    *,
    active_intent: Optional[str] = None,
    awaiting_slot: Optional[str] = None,
) -> Dict[str, Any]:
    """Deterministic multilingual NLU with confidence scoring."""
    raw = (text or "").strip()
    lang = detect_language(raw)
    norm = normalize_text(raw)
    clause = _split_correction_clause(norm)
    entities = extract_entities(raw, active_intent=active_intent)

    # 1. Explicit yes/no confirmations
    if re.search(base_nlu.YES, clause) or re.search(r"^(confirm karo|haanji|bilkul|go ahead|yes please|हाँ|हां|जी)\b", clause) or "हाँ पुष्टि" in clause:
        return {"intent": "yes", "language": lang, "entities": entities, "confidence": 0.96, "reasoning": "Explicit confirmation phrase"}
    if re.search(base_nlu.NO, clause) or re.search(r"^(mat|cancel karo|rehne do|dont|don't|नहीं|रुको|रद्द)\b", clause):
        return {"intent": "no", "language": lang, "entities": entities, "confidence": 0.95, "reasoning": "Explicit cancellation/denial phrase"}

    # 2. Context-aware slot answers (tenure follow-up, card last4 selection, temporary/permanent mode)
    if awaiting_slot == "tenure" and "tenure" in entities:
        return {"intent": "tenure_followup", "language": lang, "entities": entities, "confidence": 0.93, "reasoning": "Tenure slot provided for FD query"}
    if awaiting_slot == "card_select" and ("card_last4" in entities or "card_type" in entities):
        return {"intent": "card_select", "language": lang, "entities": entities, "confidence": 0.92, "reasoning": "Card identifier provided"}
    if awaiting_slot == "block_mode" and "block_mode" in entities:
        return {"intent": "block_mode_select", "language": lang, "entities": entities, "confidence": 0.93, "reasoning": "Block mode provided"}

    # 3. High-priority safety / escalation / fraud
    if re.search(r"agent|human|insaan|manager|representative|baat karni|baat karo|connect.*human|transfer|बात करनी|बात कराओ|एजेंट|इंसान|मानव", clause):
        return {"intent": "human", "language": lang, "entities": entities, "confidence": 0.95, "reasoning": "Explicit request for human agent"}

    if base_nlu.frustrated(clause):
        return {"intent": "frustration", "language": lang, "entities": entities, "confidence": 0.9, "reasoning": "Customer frustration signal"}

    # Lost/stolen card -> card_block if explicitly asking to block/card lost; fraud if unrecognized txn/scam
    if re.search(r"fraud|scam|unauthori[sz]ed|dhokha|unknown.*transaction|hack|धोखा|धोखाधड़ी|अनधिकृत|फर्जी", clause):
        return {"intent": "fraud", "language": lang, "entities": entities, "confidence": 0.94, "reasoning": "Possible fraud / unauthorized transaction signal"}

    # 4. Card controls (ATM / E-com / POS / International) checked BEFORE card_block when channel is explicit
    if "channel" in entities and re.search(r"atm|e-?com|online|pos|intl|international|band|off|on|chalu|disable|enable|block|बंद|चालू|एटीएम|ऑनलाइन|पीओएस", clause):
        return {"intent": "control_toggle", "language": lang, "entities": entities, "confidence": 0.91, "reasoning": f"Card control toggle for {entities['channel']}"}

    if re.search(r"card.*(lost|stolen|kho|chori|block|band|freeze|ghum)|(lost|stolen|kho|chori|block|band|freeze|गुम).*card|\b(block|freeze)\b.*(debit|credit|card)?|ब्लॉक|कार्ड बंद|खो गया|चोरी|गुम हो गया", clause):
        return {"intent": "card_block", "language": lang, "entities": entities, "confidence": 0.93, "reasoning": "Lost/stolen or explicit card block request"}

    # 5. FD interest rates (Journey 1) — checked before general FAQ so "FD ka interest kya hai" goes to FD journey
    if re.search(r"\bfd\b|fixed deposit|एफडी|सावधि|फिक्स्ड डिपॉजिट", clause) and re.search(r"rate|interest|byaj|dar|kitna|percent|slab|ब्याज|दर|रेट", clause):
        return {"intent": "fd_rates", "language": lang, "entities": entities, "confidence": 0.94, "reasoning": "Fixed deposit interest rate enquiry"}

    # 6. Informational "what is ..." -> FAQ
    if re.search(r"what is|what's|what are|meaning|explain|how does|how to|kya hota|kya hoti|kaise|क्या होता|क्या होती|कैसे", clause) and not re.search(r"\bmy\b|mera|meri|mere|मेरा|मेरी|मेरे", clause):
        return {"intent": "faq", "language": lang, "entities": entities, "confidence": 0.88, "reasoning": "Informational KB question"}

    # 7. Personalised banking intents
    if re.search(r"\bemi\b|installment|kist|loan.*due|due.*emi|किस्त|ईएमआई", clause):
        return {"intent": "emi", "language": lang, "entities": entities, "confidence": 0.92, "reasoning": "Loan EMI / due date enquiry"}

    if re.search(r"balance|baki|bacha|kitna paisa|khate mein|khata.*kitna|money.*account|बैलेंस|कितना पैसा", clause):
        return {"intent": "balance", "language": lang, "entities": entities, "confidence": 0.92, "reasoning": "Account balance enquiry"}

    if re.search(r"transaction|statement|last .*(payment|txn)|recent|len-?den|mini statement|लेन-?देन|लेनदेन|ट्रांजैक्शन|मिनी स्टेटमेंट|आखिरी पेमेंट", clause):
        return {"intent": "txns", "language": lang, "entities": entities, "confidence": 0.9, "reasoning": "Recent transactions enquiry"}

    # 8. General banking FAQ topics (FD/RD/Savings/KYC/Loan/Mutual Fund/Insurance/Security)
    if re.search(r"\bfd\b|fixed deposit|\brd\b|recurring|savings|bachat|loan|kyc|mutual|insurance|bima|otp|pin|cvv|card|एफडी|बचत|ऋण|लोन|बीमा|कार्ड", clause):
        # Short ambiguous phrase like "card" or "account" -> low confidence clarify!
        if len(clause.split()) <= 2 and clause in ("card", "account", "loan", "bank", "help", "madad", "कार्ड", "खाता"):
            return {"intent": "unclear", "language": lang, "entities": entities, "confidence": 0.45, "reasoning": "Too brief / ambiguous banking term"}
        return {"intent": "faq", "language": lang, "entities": entities, "confidence": 0.84, "reasoning": "General banking knowledge query"}

    # 9. Greetings
    if re.search(r"^(hi|hello|hey|namaste|namaskar|good morning|good evening|नमस्ते|प्रणाम)\b", clause):
        return {"intent": "faq", "language": lang, "entities": entities, "confidence": 0.78, "reasoning": "Greeting / opening turn"}

    # 10. Low-confidence / unrecognizable input
    if len(clause.split()) <= 3:
        return {"intent": "unclear", "language": lang, "entities": entities, "confidence": 0.35, "reasoning": "Short unclear utterance"}
    return {"intent": "faq", "language": lang, "entities": entities, "confidence": 0.55, "reasoning": "Fallback to KB retrieval with abstention check"}


def propose_nlu(
    text: str,
    *,
    active_intent: Optional[str] = None,
    awaiting_slot: Optional[str] = None,
) -> Dict[str, Any]:
    """Propose intent, language, entities, and confidence using configured LLM or offline fallback."""
    settings = get_settings()
    base = rule_based_propose(text, active_intent=active_intent, awaiting_slot=awaiting_slot)

    # Never call external LLM when provider is fallback or API key is absent
    if settings.llm_provider == "fallback" or not settings.llm_api_key:
        return {**base, "provider": "offline_rule_fallback"}

    system_prompt = (
        "You are AU Vaani NLU classifier. Return ONLY strict JSON with keys: "
        "intent, language (hi|en|hinglish), entities (dict), confidence (0..1), reasoning. "
        f"Allowed intents: {sorted(ALLOWED_INTENTS)}. Never include secrets or OTPs."
    )
    user_prompt = json.dumps({"utterance": text, "active_intent": active_intent, "awaiting_slot": awaiting_slot})

    try:
        if settings.llm_provider == "openai":
            url = (settings.llm_base_url or "https://api.openai.com/v1").rstrip("/") + "/chat/completions"
            model = settings.llm_model or "gpt-4o-mini"
            with httpx.Client(timeout=8.0) as client:
                resp = client.post(
                    url,
                    headers={"Authorization": f"Bearer {settings.llm_api_key}"},
                    json={
                        "model": model,
                        "response_format": {"type": "json_object"},
                        "temperature": 0.0,
                        "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
                    },
                )
                resp.raise_for_status()
                content = resp.json()["choices"][0]["message"]["content"]
                parsed = json.loads(content)
        elif settings.llm_provider == "gemini":
            model = settings.llm_model or "gemini-2.0-flash"
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={settings.llm_api_key}"
            with httpx.Client(timeout=8.0) as client:
                resp = client.post(
                    url,
                    json={
                        "contents": [{"parts": [{"text": f"{system_prompt}\n{user_prompt}"}]}],
                        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.0},
                    },
                )
                resp.raise_for_status()
                content = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(content)
        else:
            return {**base, "provider": "offline_rule_fallback"}

        intent = parsed.get("intent", base["intent"])
        if intent not in ALLOWED_INTENTS:
            intent = base["intent"]
        lang = parsed.get("language", base["language"])
        if lang not in ("hi", "en", "hinglish"):
            lang = base["language"]
        merged_entities = {**base["entities"], **(parsed.get("entities") or {})}
        conf = float(parsed.get("confidence", base["confidence"]))
        return {
            "intent": intent,
            "language": lang,
            "entities": merged_entities,
            "confidence": max(0.0, min(1.0, conf)),
            "reasoning": str(parsed.get("reasoning", "LLM JSON proposal")),
            "provider": settings.llm_provider,
        }
    except Exception:
        return {**base, "provider": "offline_rule_fallback"}
