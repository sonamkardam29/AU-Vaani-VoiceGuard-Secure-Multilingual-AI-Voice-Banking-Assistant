import os, time
from . import nlu
from .voiceguard import VoiceGuard, SENSITIVE
from .bank import MockBank
from .kb import KB

STEPUP = int(os.getenv("STEPUP_SECONDS", "120"))   # fresh verification window for sensitive actions
CH = {"atm": {"en": "ATM", "hinglish": "ATM", "hi": "एटीएम"}, "ecom": {"en": "online", "hinglish": "online", "hi": "ऑनलाइन"}, "pos": {"en": "POS", "hinglish": "POS", "hi": "POS"}}

T = {
 "need_auth": {"en": "I can help with that, but first I need to verify you. Please pick your customer profile and enter the demo OTP on the verification panel. Never say your OTP aloud.",
               "hinglish": "Main help kar dunga, par pehle aapko verify karna hoga. Verification panel par profile chuniye aur demo OTP wahan type kijiye. OTP kabhi bol kar mat batayiye.",
               "hi": "मैं मदद करूँगा, पर पहले आपका सत्यापन ज़रूरी है। कृपया वेरिफ़िकेशन पैनल में प्रोफ़ाइल चुनें और OTP वहीं टाइप करें। OTP कभी बोलकर न बताएँ।"},
 "expired": {"en": "Your session has expired for your safety. Please verify again on the panel.", "hinglish": "Suraksha ke liye aapka session expire ho gaya. Kripya panel par dobara verify kijiye.", "hi": "सुरक्षा के लिए आपका सत्र समाप्त हो गया। कृपया पैनल पर दोबारा सत्यापन करें।"},
 "reverify": {"en": "This is a sensitive action, so please verify again on the panel first.", "hinglish": "Ye sensitive action hai, isliye pehle panel par dobara verify kijiye.", "hi": "यह संवेदनशील कार्य है, इसलिए पहले पैनल पर दोबारा सत्यापन करें।"},
 "locked": {"en": "Too many failed attempts, so this session is locked. I am transferring you to a human agent.", "hinglish": "Bahut zyada galat attempts hue, session lock ho gaya hai. Main aapko human agent se jod raha hoon.", "hi": "बहुत अधिक गलत प्रयास हुए, सत्र लॉक हो गया है। मैं आपको मानव एजेंट से जोड़ रहा हूँ।"},
 "balance": {"en": "Your available balance is {amt}.", "hinglish": "Aapka available balance {amt} hai.", "hi": "आपका उपलब्ध बैलेंस {amt} है।"},
 "emi": {"en": "Your EMI is {emi}, due on {due}. Outstanding loan amount is {out}.", "hinglish": "Aapki EMI {emi} hai, jo {due} ko due hai. Baaki loan amount {out} hai.", "hi": "आपकी EMI {emi} है, जो {due} को देय है। बकाया ऋण राशि {out} है।"},
 "txns": {"en": "Your last transactions: {list}.", "hinglish": "Aapke last transactions: {list}.", "hi": "आपके हाल के लेन-देन: {list}।"},
 "confirm_block": {"en": "You want to block your card ending {l4}. A blocked card cannot be used. Say yes to confirm or no to cancel.", "hinglish": "Aap apna card (last 4: {l4}) block karna chahte hain. Block hone ke baad card use nahi hoga. Confirm ke liye yes boliye, cancel ke liye no.", "hi": "आप अपना कार्ड (अंतिम 4: {l4}) ब्लॉक करना चाहते हैं। ब्लॉक होने पर कार्ड उपयोग नहीं होगा। पुष्टि के लिए हाँ, रद्द के लिए नहीं बोलें।"},
 "confirm_ctrl": {"en": "You want to turn {ch} usage {st} on your card ending {l4}. Say yes to confirm or no to cancel.", "hinglish": "Aap card (last 4: {l4}) par {ch} usage {st} karna chahte hain. Confirm ke liye yes, cancel ke liye no.", "hi": "आप कार्ड (अंतिम 4: {l4}) पर {ch} उपयोग {st} करना चाहते हैं। पुष्टि के लिए हाँ, रद्द के लिए नहीं।"},
 "st_on": {"en": "ON", "hinglish": "chalu", "hi": "चालू"}, "st_off": {"en": "OFF", "hinglish": "band", "hi": "बंद"},
 "done_block": {"en": "Done. Your card ending {l4} is now blocked. The status was confirmed with the bank system.", "hinglish": "Ho gaya. Aapka card (last 4: {l4}) ab block hai. Bank system se status confirm kar liya gaya hai.", "hi": "हो गया। आपका कार्ड (अंतिम 4: {l4}) अब ब्लॉक है। बैंक सिस्टम से स्थिति की पुष्टि हो गई है।"},
 "done_ctrl": {"en": "Done. {ch} usage is now {st} on your card ending {l4}. Confirmed with the bank system.", "hinglish": "Ho gaya. Card (last 4: {l4}) par {ch} usage ab {st} hai. Bank system se confirm hua.", "hi": "हो गया। कार्ड (अंतिम 4: {l4}) पर {ch} उपयोग अब {st} है। बैंक सिस्टम से पुष्टि हुई।"},
 "cancelled": {"en": "Okay, I have cancelled that. Nothing was changed.", "hinglish": "Theek hai, maine cancel kar diya. Kuch change nahi hua.", "hi": "ठीक है, मैंने रद्द कर दिया। कुछ नहीं बदला।"},
 "nothing_pending": {"en": "There is nothing waiting for confirmation. How can I help?", "hinglish": "Confirm karne ke liye kuch pending nahi hai. Main kaise help karun?", "hi": "पुष्टि के लिए कुछ लंबित नहीं है। मैं कैसे मदद करूँ?"},
 "api_fail": {"en": "I could not complete that because the bank system is not responding. I have not made any change. Please try again, or I can connect you to a human agent.", "hinglish": "Bank system respond nahi kar raha, isliye ye complete nahi hua. Koi change nahi hua. Dobara try kijiye, ya main human agent se jod sakta hoon.", "hi": "बैंक सिस्टम उत्तर नहीं दे रहा, इसलिए यह पूरा नहीं हुआ। कोई बदलाव नहीं हुआ। दोबारा प्रयास करें या मैं मानव एजेंट से जोड़ सकता हूँ।"},
 "escalate": {"en": "I understand. I am transferring you to a human agent with a summary of our conversation, so you will not need to repeat yourself.", "hinglish": "Main samajh gaya. Main aapko human agent se jod raha hoon, conversation ka summary ke saath, taaki aapko dobara na batana pade.", "hi": "मैं समझता हूँ। मैं आपको बातचीत के सारांश के साथ मानव एजेंट से जोड़ रहा हूँ, ताकि आपको दोबारा न बताना पड़े।"},
 "fraud": {"en": "This looks urgent. I am prioritising your case and connecting you to a human agent right away. If your card is lost, you can also ask me to block it.", "hinglish": "Ye urgent lagta hai. Main aapka case priority par rakh kar turant human agent se jod raha hoon. Card kho gaya ho to mujhse block karne ko bhi keh sakte hain.", "hi": "यह अत्यावश्यक लगता है। मैं आपका मामला प्राथमिकता पर रखकर तुरंत मानव एजेंट से जोड़ रहा हूँ। कार्ड खो गया हो तो ब्लॉक करने को भी कह सकते हैं।"},
 "faq": {"en": "{text}", "hinglish": "{text}", "hi": "{text}"},
 "clarify": {"en": "I did not fully understand. Could you say that again, for example: check balance, block card, or ask about FD or loans?", "hinglish": "Main poori tarah samajh nahi paya. Kya aap dobara bol sakte hain, jaise: balance batao, card block karo, ya FD/loan ke baare mein poochiye?", "hi": "मैं पूरी तरह समझ नहीं पाया। क्या आप दोबारा बोल सकते हैं, जैसे: बैलेंस बताओ, कार्ड ब्लॉक करो, या FD/लोन के बारे में पूछें?"},
 "abstain": {"en": "I am not sure I have a reliable answer to that in my approved information, so I will not guess. I am connecting you to a human agent.", "hinglish": "Mere approved information mein iska bharosemand jawab nahi hai, isliye main andaaza nahi lagaunga. Main aapko human agent se jod raha hoon.", "hi": "मेरी स्वीकृत जानकारी में इसका भरोसेमंद उत्तर नहीं है, इसलिए मैं अंदाज़ा नहीं लगाऊँगा। मैं आपको मानव एजेंट से जोड़ रहा हूँ।"},
}

def say(key, lang, **kw): return T[key][lang].format(**kw)

class Engine:
    def __init__(self, bank: MockBank, vg: VoiceGuard, kb: KB, audit):
        self.bank, self.vg, self.kb, self.audit = bank, vg, kb, audit

    def _escalate(self, s, reason, priority="normal"):
        payload = {"session": s.sid, "customer": s.customer, "verification": s.state, "reason": reason, "priority": priority,
                   "language": s.lang, "last_messages": s.history[-4:]}
        self.audit.log(s.sid, "escalation", reason=reason, priority=priority)
        return payload

    def handle(self, sid, text):
        s = self.vg.get(sid)
        intent, ent = nlu.classify(text)
        if intent not in ("yes", "no"): s.lang = nlu.detect_lang(text)
        lang = s.lang; s.history.append(text)
        self.audit.log(sid, "message", intent=intent, lang=lang)
        out = {"intent": intent, "lang": lang, "escalation": None, "source": None}
        reply = self._route(s, intent, ent, text, lang, out)
        out.update(reply=reply, state=s.state, pending=bool(s.pending), verified=s.state == "VERIFIED")
        return out

    def _route(self, s, intent, ent, text, lang, out):
        # customer changed their mind: any non yes/no message drops a pending action
        if s.pending and intent not in ("yes", "no"):
            self.audit.log(s.sid, "pending_dropped", action=s.pending["intent"]); s.pending = None
        if s.state == "LOCKED":
            out["escalation"] = self._escalate(s, "session_locked", "high"); return say("locked", lang)
        if intent == "fraud":
            out["escalation"] = self._escalate(s, "possible_fraud", "high"); return say("fraud", lang)
        if intent == "human" or intent == "frustration" or nlu.frustrated(text):
            out["escalation"] = self._escalate(s, "customer_requested_human" if intent == "human" else "frustration_signals"); return say("escalate", lang)
        if intent == "yes": return self._confirm(s, lang, out)
        if intent == "no":
            if s.pending:
                self.audit.log(s.sid, "action_cancelled", action=s.pending["intent"]); s.pending = None; return say("cancelled", lang)
            return say("nothing_pending", lang)
        if intent in ("balance", "emi", "txns", "card_block", "control_toggle"):
            return self._banking(s, intent, ent, lang, out)
        # FAQ / RAG
        hit = self.kb.search(text)
        if hit:
            s.unclear = 0; out["source"] = hit["source"]
            self.audit.log(s.sid, "kb_answer", source=hit["source"], score=hit["score"])
            return say("faq", lang, text=hit["text"])
        s.unclear += 1
        if s.unclear >= 2:
            out["escalation"] = self._escalate(s, "no_reliable_answer"); return say("abstain", lang)
        return say("clarify", lang)

    def _banking(self, s, intent, ent, lang, out):
        ok, why = self.vg.authorize(s, intent)
        if ok and intent in SENSITIVE and time.time() - s.verified_at > STEPUP:
            ok, why = False, "reverify"; s.state = "UNVERIFIED"
        if not ok:
            self.audit.log(s.sid, "action_blocked", intent=intent, reason=why)
            if why == "locked":
                out["escalation"] = self._escalate(s, "session_locked", "high")
            return say({"need_auth": "need_auth", "expired": "expired", "locked": "locked", "reverify": "reverify"}[why], lang)
        cid = s.customer; l4 = self.bank.card(cid)["last4"]
        if intent in SENSITIVE:
            s.pending = {"intent": intent, "ent": ent}
            if intent == "card_block": return say("confirm_block", lang, l4=l4)
            on = ent.get("on", False)
            return say("confirm_ctrl", lang, ch=CH[ent["channel"]][lang], st=say("st_on" if on else "st_off", lang), l4=l4)
        try:
            if intent == "balance": return say("balance", lang, amt=self.vg.mask_amount(self.bank.balance(cid)))
            if intent == "emi":
                e = self.bank.emi(cid); return say("emi", lang, emi=self.vg.mask_amount(e["emi"]), due=e["due"], out=self.vg.mask_amount(e["outstanding"]))
            tx = self.bank.recent_txns(cid)
            return say("txns", lang, list="; ".join(f'{t["date"]} {t["desc"]} {self.vg.mask_amount(t["amount"])}' for t in tx))
        except ConnectionError:
            self.audit.log(s.sid, "api_failure", intent=intent); return say("api_fail", lang)

    def _confirm(self, s, lang, out):
        if not s.pending: return say("nothing_pending", lang)
        ok, why = self.vg.authorize(s, s.pending["intent"])
        if not ok:
            self.audit.log(s.sid, "action_blocked", intent=s.pending["intent"], reason=why); s.pending = None
            return say("expired" if why == "expired" else "need_auth", lang)
        p, s.pending = s.pending, None; cid = s.customer; l4 = self.bank.card(cid)["last4"]
        try:
            if p["intent"] == "card_block":
                status = self.bank.block_card(cid)
                if status != "BLOCKED": raise ConnectionError("unverified outcome")
                self.audit.log(s.sid, "action_done", action="card_block", outcome="verified", confirmation="yes", verification=s.state)
                return say("done_block", lang, l4=l4)
            ch, on = p["ent"]["channel"], p["ent"].get("on", False)
            state = self.bank.set_control(cid, ch, on)
            if state != on: raise ConnectionError("unverified outcome")
            self.audit.log(s.sid, "action_done", action=f"{ch}_{'on' if on else 'off'}", outcome="verified", confirmation="yes", verification=s.state)
            return say("done_ctrl", lang, ch=CH[ch][lang], st=say("st_on" if on else "st_off", lang), l4=l4)
        except ConnectionError:
            self.audit.log(s.sid, "api_failure", intent=p["intent"]); return say("api_fail", lang)
