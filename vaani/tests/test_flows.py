import os, time
os.environ["STEPUP_SECONDS"] = "120"
from fastapi.testclient import TestClient
from app.main import app, bank, vg

c = TestClient(app)
def sess():
    return c.post("/api/session").json()["session_id"]
def chat(sid, t): return c.post("/api/chat", json={"session_id": sid, "text": t}).json()
def login(sid, cust="C001"):
    otp = c.post("/api/otp", json={"session_id": sid, "customer_id": cust}).json()["demo_otp"]
    return c.post("/api/verify", json={"session_id": sid, "otp": otp}).json()

def test_faq_grounded():
    r = chat(sess(), "What is an EMI?")
    assert r["source"] == "loans.md" and "instalment" in r["reply"]

def test_unknown_abstains_then_escalates():
    sid = sess(); r1 = chat(sid, "zxqv blorp wibble"); r2 = chat(sid, "qqq zzz kkk")
    assert r1["escalation"] is None and r2["escalation"]["reason"] == "no_reliable_answer"

def test_balance_requires_auth():
    r = chat(sess(), "mera balance batao")
    assert "verify" in r["reply"].lower() and r["lang"] == "hinglish"

def test_balance_after_verification():
    sid = sess(); assert login(sid)["result"] == "ok"
    assert "₹" in chat(sid, "What is my balance?")["reply"]

def test_card_block_needs_confirmation_and_verifies_outcome():
    sid = sess(); login(sid, "C002")
    r = chat(sid, "card block karo"); assert r["pending"] and bank.card("C002")["status"] == "ACTIVE"
    r = chat(sid, "haan"); assert "block" in r["reply"].lower() and bank.card("C002")["status"] == "BLOCKED"

def test_card_block_cancel_changes_nothing():
    sid = sess(); login(sid, "C003"); chat(sid, "block my card"); r = chat(sid, "no")
    assert bank.card("C003")["status"] == "ACTIVE" and "cancel" in r["reply"].lower()

def test_unverified_cannot_block():
    sid = sess(); r = chat(sid, "block my card"); assert not r["pending"]; assert bank.card("C004")["status"] == "ACTIVE"

def test_atm_toggle_with_correction():
    sid = sess(); login(sid, "C005")
    r = chat(sid, "ATM nahi, online band karo"); assert r["pending"]
    chat(sid, "yes"); card = bank.card("C005"); assert card["ecom"] == 0 and card["atm"] == 1

def test_wrong_otp_locks_after_three():
    sid = sess(); c.post("/api/otp", json={"session_id": sid, "customer_id": "C001"})
    res = [c.post("/api/verify", json={"session_id": sid, "otp": "000x00"}).json()["result"] for _ in range(3)]
    assert res == ["bad", "bad", "locked"]
    assert chat(sid, "balance")["escalation"]["reason"] == "session_locked"

def test_session_expiry():
    sid = sess(); login(sid); vg.sessions[sid].verified_at -= 10_000
    assert "expired" in chat(sid, "balance")["reply"].lower()

def test_sensitive_needs_fresh_verification():
    sid = sess(); login(sid, "C006"); vg.sessions[sid].verified_at -= 200
    r = chat(sid, "block my card"); assert not r["pending"] and "again" in r["reply"].lower()

def test_api_failure_never_claims_success():
    sid = sess(); login(sid, "C007"); chat(sid, "block my card"); bank.fail_next = True
    r = chat(sid, "yes"); assert "not responding" in r["reply"] and bank.card("C007")["status"] == "ACTIVE"

def test_frustration_and_fraud_escalate_with_context():
    sid = sess(); chat(sid, "hello")
    r = chat(sid, "ye bakwas hai, mujhe agent se baat karni hai"); assert r["escalation"]["last_messages"]
    r = chat(sess(), "my card is stolen"); assert r["escalation"]["priority"] == "high"

def test_hindi_script_reply():
    sid = sess(); login(sid, "C008")
    assert "बैलेंस" in chat(sid, "मेरा बैलेंस बताओ")["reply"]

def test_audit_has_no_otp_and_stats():
    d = c.get("/api/audit").json(); assert "otp" not in str(d["rows"]).replace("otp_issued", "") and d["stats"]["messages"] > 0
