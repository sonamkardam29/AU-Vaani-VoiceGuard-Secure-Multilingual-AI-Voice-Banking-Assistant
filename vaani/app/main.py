import os, sys, uuid
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from app.audit import Audit
    from app.bank import MockBank
    from app.voiceguard import VoiceGuard
    from app.kb import KB
    from app.dialogue import Engine
else:
    from .audit import Audit
    from .bank import MockBank
    from .voiceguard import VoiceGuard
    from .kb import KB
    from .dialogue import Engine

BASE = os.path.dirname(os.path.dirname(__file__))
audit = Audit(); bank = MockBank(); vg = VoiceGuard(audit, ttl=int(os.getenv("SESSION_TTL", "300")))
kb = KB(os.path.join(BASE, "kb")); engine = Engine(bank, vg, kb, audit)
app = FastAPI(title="AU Vaani + VoiceGuard prototype")

class Chat(BaseModel): session_id: str; text: str
class OtpReq(BaseModel): session_id: str; customer_id: str
class Verify(BaseModel): session_id: str; otp: str

@app.get("/api/health")
def health(): return {"ok": True}

@app.post("/api/session")
def new_session(): return {"session_id": uuid.uuid4().hex[:12], "customers": bank.customers()}

@app.post("/api/otp")
def otp(r: OtpReq):
    if not bank.customer(r.customer_id): raise HTTPException(404, "unknown customer")
    s = vg.get(r.session_id); code = vg.request_otp(s, r.customer_id)
    if code is None: raise HTTPException(423, "session locked")
    return {"demo_otp": code, "note": "Shown on the demo screen only. In the voice channel OTPs are never spoken."}

@app.post("/api/verify")
def verify(r: Verify):
    s = vg.get(r.session_id); res = vg.verify(s, r.otp.strip())
    return {"result": res, "state": s.state}

@app.post("/api/chat")
def chat(c: Chat):
    if not c.text.strip(): raise HTTPException(400, "empty")
    return engine.handle(c.session_id, c.text)

@app.get("/api/state/{sid}")
def state(sid: str):
    s = vg.get(sid); card = bank.card(s.customer) if s.customer else None
    return {"state": s.state, "customer": s.customer, "card": card}

@app.get("/api/audit")
def get_audit(n: int = 60): return {"rows": audit.tail(n), "stats": audit.stats()}

@app.post("/api/demo/fail-next-api")
def fail_next(): bank.fail_next = True; return {"ok": True}

app.mount("/static", StaticFiles(directory=os.path.join(BASE, "static")), name="static")
@app.get("/")
def index(): return FileResponse(os.path.join(BASE, "static", "index.html"))
