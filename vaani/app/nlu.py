import re
DEVANAGARI = re.compile(r"[ऀ-ॿ]")
HINGLISH = {"mera","meri","mujhe","batao","bata","karo","kar","kya","hai","hain","kab","kitna","nahi","haan","ha","band","chalu","abhi","paisa","khata","kaise","chahiye","dijiye","kijiye","sakte","ho","do","aap","apna","wala","mein","me","se","ko","ka","ki","ke"}
RULES = [
 ("human",        r"agent|human|insaan|manager|representative|baat karni|बात करनी|एजेंट|इंसान"),
 ("fraud",        r"fraud|stolen|chori|lost|kho gaya|scam|unauthori[sz]ed|dhokha|धोखा|चोरी|खो गया"),
 ("control_toggle", r"atm|e-?com|online|\bpos\b|एटीएम|ऑनलाइन"),
 ("card_block",   r"\bblock\b|ब्लॉक|कार्ड बंद|card.*band|band.*card"),
 ("balance",      r"balance|baki|bacha|कितना पैसा|बैलेंस|khata mein kitna"),
 ("emi",          r"\bemi\b|installment|kist|किस्त|ईएमआई|due"),
 ("txns",         r"transaction|statement|last .*(payment|txn)|recent|len-?den|लेन-?देन"),
]
YES = r"^(yes|y|haan|ha|han|confirm|ok|okay|sure|kar do|kardo|theek hai|हाँ|हां|जी)\b"
NO = r"^(no|n|nahi|nahin|cancel|stop|ruko|mat karo|नहीं|रुको|रद्द)\b"
FRUSTRATION = r"bakwas|bekar|useless|frustrat|pareshan|tang aa|waste|worst|irritat|गुस्सा|परेशान|बकवास|तंग"

def detect_lang(text):
    if DEVANAGARI.search(text): return "hi"
    words = set(re.findall(r"[a-z]+", text.lower()))
    return "hinglish" if len(words & HINGLISH) >= 1 and len(words & HINGLISH) >= 1 else "en"

def classify(text):
    t = text.lower().strip()
    if re.search(YES, t): return "yes", {}
    if re.search(NO, t): return "no", {}
    ent = {}
    ch = None
    if re.search(r"atm|एटीएम", t): ch = "atm"
    elif re.search(r"e-?com|online|ऑनलाइन", t): ch = "ecom"
    elif re.search(r"\bpos\b", t): ch = "pos"
    if ch:
        ent["channel"] = ch
        ent["on"] = not re.search(r"band|off|disable|block|बंद|रोक|stop", t)
    # correction mid-sentence: "nahi ATM nahi, online band karo" -> keep last channel mention
    last = None
    for m in re.finditer(r"atm|e-?com|online|pos", t): last = m.group()
    if last and re.search(r"nahi|no,|sorry|actually|matlab|मतलब", t):
        ent["channel"] = "atm" if last == "atm" else ("pos" if last == "pos" else "ecom")
    # general "what is ..." questions are informational, not a personal request
    if re.search(r"what is|what's|what are|meaning|explain|how does|kya hota|kya hoti|क्या होता|क्या होती", t) and not re.search(r"\bmy\b|mera|meri|mere|मेरा|मेरी|मेरे", t):
        return "faq", ent
    for name, pat in RULES:
        if re.search(pat, t):
            if name == "control_toggle" and not ent.get("channel"): continue
            return name, ent
    if re.search(FRUSTRATION, t): return "frustration", {}
    return "faq", {}

def frustrated(text): return bool(re.search(FRUSTRATION, text.lower()))
