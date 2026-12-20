import datetime as dt, json, threading
_lock = threading.Lock()
class Audit:
    def __init__(self): self.rows = []
    def log(self, session, event, **kw):
        row = {"ts": dt.datetime.now().isoformat(timespec="seconds"), "session": session, "event": event, **kw}
        with _lock: self.rows.append(row)
        return row
    def tail(self, n=50): return self.rows[-n:]
    def stats(self):
        ev = [r["event"] for r in self.rows]
        c = lambda k: ev.count(k)
        return {"messages": c("message"), "actions_completed": c("action_done"), "actions_blocked": c("action_blocked"),
                "escalations": c("escalation"), "auth_failures": c("auth_failed"), "api_failures": c("api_failure"), "verifications": c("auth_ok")}
