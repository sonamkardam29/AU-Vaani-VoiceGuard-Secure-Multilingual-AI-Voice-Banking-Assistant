# AU Vaani + VoiceGuard (Team VoxGuard) - AUreka Prototype

A secure multilingual (Hindi / English / Hinglish) voice banking assistant.
**The AI proposes; only VoiceGuard-authorised backend logic executes.**

## What the prototype demonstrates (UC3 MVP flows)
1. **Informational**: FAQ answered from the knowledge base (RAG); abstains and offers a human when no reliable answer exists.
2. **Personalised**: balance, EMI, recent transactions after simulated verification.
3. **Controlled action**: card block and ATM / online / POS controls with verification, explicit confirmation and a *verified* outcome (status is read back from the mock bank).
4. **Human transfer**: frustration, fraud words, locked session or no reliable answer produce a handover payload with context.
Also: audit trail and analytics, session expiry, step-up re-verification, lock after 3 failed OTPs, bank API failure handling, mid-sentence correction (e.g. "ATM nahi, online band karo"), barge-in (mic stops speech).

## Run locally (Python 3.10+)
```bash
pip install -r requirements.txt
python -m uvicorn app.main:app --port 8000
# open http://localhost:8000  (use Chrome or Edge for voice input)
```
Run tests: `python -m pytest -q`  (15 flow tests)

## How a reviewer can test (2 minutes)
1. Open the app. Click chips or type: `FD kya hota hai?`, `What is an EMI?` (grounded answers with source).
2. Type `mera balance batao` -> asked to verify. In panel 1 choose a customer, click **Send demo OTP**, type the OTP shown on the demo screen, click **Verify** (OTP is never spoken or logged).
3. `mera balance batao`, `EMI kab due hai?` -> personalised answers.
4. `card block karo` -> confirmation prompt; reply `haan` -> card status shows BLOCKED (verified from mock bank). Say `no` to cancel instead.
5. `ATM nahi, online band karo` -> correction handled; confirm.
6. Click **Simulate bank API failure**, then block a card: the assistant says it could not complete and makes no false success claim.
7. `ye bakwas hai, agent se baat karni hai` or `my card is stolen` -> human handover payload (panel 2).
8. Panel 3 shows the audit trail and analytics.
Voice: click **Speak** (browser speech recognition + speech synthesis). Typing works everywhere.

## Architecture
`static/index.html` (UI) -> `app/main.py` (FastAPI) -> `app/dialogue.py` (intent, routing, multilingual replies)
-> `app/voiceguard.py` (auth state, session expiry, lock, authorisation) -> `app/bank.py` (SQLite mock bank) ; `app/kb.py` (RAG) ; `app/audit.py`.

## Honest scope / limitations
- Data is **synthetic** (`app/bank.py` seed) and `kb/` holds **sample** documents. Replace with the hackathon-provided dataset and KB files (drop `.md` files into `kb/`).
- Authentication is **simulated** (demo OTP). Voice biometrics are not claimed.
- ASR/TTS in this demo use the browser's speech engines; the production design swaps in Whisper / BHASHINI for ASR and a benchmarked multilingual TTS service (see deck slides 10, 19, 20).
- Intent detection is rule-based here; the architecture allows a tool-restricted LLM behind the same VoiceGuard checks.
- RAG uses TF-IDF with Hindi/Hinglish concept expansion; planned upgrade is FAISS with multilingual embeddings.
- No performance claims are made; benchmark design is in the deck.

## Deploy (for the Demo Link)
Docker: `docker build -t vaani . && docker run -p 8000:8000 vaani`
Or on Render / Railway / Hugging Face Spaces (Docker): connect the GitHub repo, start command
`uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
