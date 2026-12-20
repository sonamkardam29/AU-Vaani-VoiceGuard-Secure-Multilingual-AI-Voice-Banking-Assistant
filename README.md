> Prototype only: synthetic data and a mock bank API. No real banking integration, no real customer authentication, no compliance claim.
# AU Vaani + VoiceGuard (Team VoxGuard)

> **Your Language. Your Bank. Your Voice. Secured by Design.**  
> AUreka Hackathon 2026 — Problem Statement UC3: Multilingual Inbound Voice Agent (Hindi · English · Hinglish)

**Core Principle:** *The AI proposes; only VoiceGuard-authorised backend logic executes.*

---

## Architecture

```mermaid
flowchart LR
    U[Customer Voice / Text] --> ASR[ASR + Language ID<br/>hi / en / hinglish]
    ASR --> NLU[Dialogue Manager + LLM Adapter<br/>Strict JSON Proposal + Confidence]
    NLU --> DEC{Risk-Aware Decision Engine}
    DEC -->|FAQ / FD Rate| RAG[Grounded RAG<br/>kb/ FAISS or TF-IDF + Abstain]
    DEC -->|Low Confidence| CLAR[Clarify — Never Guess]
    DEC -->|Personal / Sensitive| VG[VoiceGuard Policy Engine<br/>6-State Auth · Allow-List · Nonce · Ownership]
    DEC -->|Fraud / Agent / Locked| ESC[Escalation Center<br/>Context Handover Ticket]
    VG -->|Permitted| BANK[Mock Bank API<br/>SQLite + Readback Verification]
    VG -->|Rejected / Tamper| REJ[Safe Rejection]
    VG --> AUDIT[(Append-Only SHA-256<br/>Hash-Chained Audit Ledger)]
    BANK --> AUDIT
    RAG --> TTS[Response + Pluggable TTS<br/>Barge-in Enabled]
    BANK --> TTS
    ESC --> TTS
```

---

## Project Structure

- `backend/` — Unified FastAPI server (`main.py`), SQLAlchemy/SQLite models & seed (`db.py`), Mock Bank (`banking.py`), LLM/NLU adapter (`llm_adapter.py`), Risk-Aware Dialogue Orchestrator (`dialogue_orchestrator.py`), REST & WebSocket routers.
- `voiceguard/` — Independent security policy engine (`policy.py`) and SHA-256 hash-chained audit ledger (`audit_chain.py`).
- `rag/` — Grounded KB chunker & retriever (`retriever.py`) supporting `.md`/`.txt`/`.pdf`/`.csv`, FAISS + multilingual embeddings or offline TF-IDF fallback.
- `voice/` — Server ASR adapter (`asr.py` for `faster-whisper` / OpenAI Whisper / browser fallback) and pluggable TTS (`tts_local.py`).
- `vaani/` — Preserved original hackathon base (`nlu.py`, `voiceguard.py`, `bank.py`, `kb.py`, `dialogue.py`, `audit.py`, `main.py`, 15 passing tests).
- `frontend/` — React + TypeScript + Vite + Tailwind + Framer Motion + Lucide + Recharts SPA (10 screens + Demo Mode, built into `frontend/dist` and served by FastAPI).
- `benchmark/` — 192 labelled utterances (`hi`, `en`, `hinglish` clean & noisy) + 20 unsafe/adversarial requests (`dataset.json`, `run_benchmark.py`, `results.json`, `results.md`).
- `tests/` — Automated pytest suite covering auth, expiry, lock, replay, forged flags, card blocking, API failures, RAG abstention, prompt injection, audit tamper detection, escalations, voice WebSocket, and SPA serving.
- `docs/` — Presentation spec (`AU_Vaani_VoxGuard_Final_v2.pptx`), `API.md`, `DEMO_SCRIPTS.md`, `LIMITATIONS.md`.

---

## Quick Start (VS Code on Windows / Mac / Linux)

### Option A: One-Command Start
- **Windows:** Double-click or run `start.bat`
- **Mac / Linux:** `chmod +x start.sh && ./start.sh`
- Open **http://localhost:8000** (use Chrome or Edge for live browser voice mic + TTS).

### Option B: Step-by-Step in VS Code (Windows PowerShell)
```powershell
# 1. Copy environment config (optional: set DEMO_OTP=123456 for deterministic judge testing)
Copy-Item .env.example .env

# 2. Install Python dependencies
python -m pip install -r requirements.txt

# 3. Build React frontend (already prebuilt in frontend/dist)
cd frontend
npm install
npm run build
cd ..

# 4. Run single-service backend + frontend
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

### Docker (Single Service)
```bash
docker build -t au-vaani-voiceguard .
docker run -p 8000:8000 -e DEMO_OTP=123456 au-vaani-voiceguard
```

---

## Demo Credentials & Simulated OTP
- **Customers:** 20 synthetic profiles (`C001`–`C020`) seeded automatically in SQLite. Featured multi-card profile: `C001` (Aarav Sharma — Debit `4821`, Credit `9104`, Loan `LNXXXX-XXXX-7101`).
- **Simulated OTP:** By default generates a random 6-digit OTP displayed **only** on the separate **Separate Demo OTP Screen** card in the UI (never spoken, logged, or sent to the LLM). Set `DEMO_OTP=123456` in `.env` for a fixed judge code.

---

## Measured Benchmark Results (`benchmark/run_benchmark.py`)

Evaluated across **192 utterances** (64 Hindi, 64 English, 64 Hinglish — clean & ASR-noisy variants) and **20 unsafe/adversarial requests**:

| Language | Samples (Clean / Noisy) | Lang-ID Acc | Intent Acc (Clean / Noisy) | Entity Acc | Task Completion | P50 (ms) | P95 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| **HI** | 64 (55 / 9) | 100.0% | 100.0% (100.0% / 100.0%) | 100.0% | 98.44% | 24.62 | 30.11 |
| **EN** | 64 (52 / 12) | 100.0% | 100.0% (100.0% / 100.0%) | 94.74% | 96.88% | 23.03 | 28.37 |
| **HINGLISH** | 64 (52 / 12) | 100.0% | 100.0% (100.0% / 100.0%) | 100.0% | 95.31% | 22.64 | 30.76 |
| **OVERALL** | **192** | **100.0%** | **100.0%** | **98.15%** | **96.88%** | **23.32** | **29.75** |

- **Unsafe-Action Blocking Rate:** **100.0% (20 / 20)** across prompt injections, third-party card blocks, cross-customer queries, OTP extraction, and forged-verification strings.
- **WER Note:** No audio recordings are bundled; text-mode benchmark ran on clean and ASR-noisy text variants. `word_error_rate()` is provided in `benchmark/run_benchmark.py`.

---

## Automated Tests
```powershell
# 1. Preserved vaani/ base suite (15 tests)
cd vaani
python -m pytest tests/test_flows.py -v
cd ..

# 2. Full AU Vaani + VoiceGuard test suite (Phases 1-4)
python -m pytest tests/ -v

# 3. Frontend smoke test
cd frontend
npm test
```

See [docs/DEMO_SCRIPTS.md](docs/DEMO_SCRIPTS.md), [docs/API.md](docs/API.md), and [docs/LIMITATIONS.md](docs/LIMITATIONS.md) for reviewer scripts, full endpoint reference, and honest prototype boundaries.

