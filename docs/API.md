# AU Vaani + VoiceGuard — API Reference

Base URL: `http://localhost:8000` (interactive OpenAPI docs at `/docs`).

## Health & Evaluation
- `GET /api/health` — Service readiness, active LLM/ASR/TTS providers, prototype disclosure.
- `GET /api/benchmark/results` — Serves measured metrics from `benchmark/results.json`.

## Assistant & Dialogue
- `POST /api/assistant/session` — Create session `{ customer_id, preferred_language }`.
- `GET /api/assistant/session/{session_id}` — Fetch server-side session & auth state.
- `POST /api/assistant/message` — Submit utterance `{ session_id, text }`. Rejects forged client flags (`403`).
- `POST /api/assistant/request-otp` — Issue simulated 6-digit OTP for separate demo screen.
- `POST /api/assistant/verify-otp` — Verify simulated OTP `{ session_id, otp_code }`, auto-resumes pending intent.
- `POST /api/assistant/confirm-action` — Consume single-use confirmation nonce `{ session_id, action_id, confirmed, card_last4, block_mode }`.
- `GET /api/assistant/history` — Recorded sessions and turn-by-turn metadata.

## VoiceGuard Security Center
- `POST /api/voiceguard/session` / `GET /api/voiceguard/session/{session_id}`
- `POST /api/voiceguard/request-otp` / `POST /api/voiceguard/verify-otp`
- `POST /api/voiceguard/sessions/{session_id}/expire` — Force session expiry (`SESSION_EXPIRED`).
- `GET /api/voiceguard/policies` — Server-side allow-list table.
- `GET /api/voiceguard/audit` — Audit summary, integrity report, and hash-chained ledger rows.
- `GET /api/voiceguard/verify-integrity` — Recompute SHA-256 chain from genesis hash to detect tampering.

## Mock Bank (VoiceGuard-Protected)
- `GET /api/banking/customers` — List synthetic demo customers (`>= 20`).
- `GET /api/banking/customer/{customer_id}` — Synthetic account, cards, loan, and recent transactions.
- `GET /api/banking/balance?session_id=...` — Requires `VERIFIED` session & ownership match.
- `GET /api/banking/transactions?session_id=...` — Requires `VERIFIED` session & ownership match.
- `GET /api/banking/emi?session_id=...` — Requires `VERIFIED` session & ownership match.
- `GET /api/banking/fd-rates` — KB-grounded FD policy passage (no invented rates).
- `POST /api/banking/card/block?explicit_confirmed=true` — Requires `VERIFIED` + fresh step-up + explicit confirmation + valid single-use nonce.
- `POST /api/banking/card/controls?explicit_confirmed=true` — Toggle ATM / E-com / POS / Intl.
- `POST /api/banking/simulate-failure` — Arm/disarm simulated bank API outage (`503`).
- `POST /api/banking/reset-demo` — Reset synthetic DB and rate limiters.

## Knowledge Base (RAG)
- `GET /api/rag/sources` — List loaded `kb/` documents and retriever backend (`faiss` or `tfidf`).
- `POST /api/rag/reload` — Re-index `kb/` after adding official PDFs/Markdown.
- `POST /api/rag/query` — Retrieve grounded chunks with abstention & prompt-injection guard.

## Human Escalations & Analytics
- `GET /api/escalations` — List context-rich handover tickets.
- `POST /api/escalations/{ticket_id}/resolve` — Resolve ticket with agent notes.
- `GET /api/analytics/overview` — Live SQLite KPIs, language mix, intents, resolutions, latency.

## Voice (ASR / TTS / WebSocket)
- `GET /api/voice/capabilities` — Active ASR/TTS backends (`faster_whisper` or `browser_speech_recognition`, `browser` / `local` / `http`).
- `POST /api/voice/transcribe` — Audio upload transcription (graceful browser fallback if model absent).
- `POST /api/voice/synthesize` — Pluggable TTS synthesis (OTP-redacted).
- `WS /ws/voice/{session_id}` — Real-time pipeline stage streaming and `barge_in` cancel event.
