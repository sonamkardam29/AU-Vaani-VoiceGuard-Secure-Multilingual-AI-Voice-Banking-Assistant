"""VoiceGuard: independent policy layer. The AI only PROPOSES an action; this module decides whether it may run."""
import random, time
SESSION_TTL = 300       # seconds before a verified session expires
MAX_FAILS = 3           # failed verifications before lock
SENSITIVE = {"card_block", "control_toggle"}
PERSONAL = {"balance", "emi", "txns"}

class Session:
    def __init__(self, sid):
        self.sid = sid; self.customer = None; self.state = "UNVERIFIED"; self.otp = None
        self.verified_at = 0; self.fails = 0; self.pending = None; self.lang = "en"
        self.history = []; self.unclear = 0; self.last_activity = time.time()

class VoiceGuard:
    def __init__(self, audit, ttl=SESSION_TTL): self.audit = audit; self.sessions = {}; self.ttl = ttl

    def get(self, sid):
        s = self.sessions.setdefault(sid, Session(sid)); self._expire(s); return s

    def _expire(self, s):
        if s.state == "VERIFIED" and time.time() - s.verified_at > self.ttl:
            s.state = "SESSION_EXPIRED"; self.audit.log(s.sid, "session_expired")

    def request_otp(self, s, customer_id):
        if s.state == "LOCKED": return None
        s.customer = customer_id; s.state = "VERIFICATION_PENDING"; s.otp = f"{random.randint(0, 999999):06d}"
        self.audit.log(s.sid, "otp_issued", customer=customer_id)   # OTP itself is never logged or spoken
        return s.otp   # shown ONLY on the separate demo screen

    def verify(self, s, otp):
        if s.state == "LOCKED": return "locked"
        if s.state != "VERIFICATION_PENDING": return "no_otp"
        if otp == s.otp:
            s.state = "VERIFIED"; s.verified_at = time.time(); s.fails = 0; s.otp = None
            self.audit.log(s.sid, "auth_ok", customer=s.customer); return "ok"
        s.fails += 1; self.audit.log(s.sid, "auth_failed", attempts=s.fails)
        if s.fails >= MAX_FAILS:
            s.state = "LOCKED"; self.audit.log(s.sid, "session_locked"); return "locked"
        return "bad"

    def authorize(self, s, intent):
        """Returns (allowed, reason). reason in: ok | need_auth | expired | locked | need_confirm"""
        self._expire(s)
        if intent not in SENSITIVE and intent not in PERSONAL: return True, "ok"
        if s.state == "LOCKED": return False, "locked"
        if s.state == "SESSION_EXPIRED": return False, "expired"
        if s.state != "VERIFIED": return False, "need_auth"
        return True, "ok"

    @staticmethod
    def mask_amount(x): return f"₹{x:,.2f}"
