# Honest Limitations & Prototype Scope (Slide 25)

1. **Synthetic Banking Data:** All 20 seeded customers, accounts, cards, loans, and transactions in SQLite are synthetic demo records (unless official hackathon CSV/JSON files are placed in `data/`). No real-time core banking system (CBS) integration exists.
2. **Sample Knowledge Base:** Bundled `kb/*.md` files are sample placeholders. No official AU Small Finance Bank FD percentage slabs are fabricated; drop the official *Rates at a Glance* PDF into `kb/` and call `/api/rag/reload` to ground live rates.
3. **Simulated Authentication:** OTP verification uses a separate demo screen (`DEMO_OTP` configurable via `.env`, default random 6-digit). Voice biometrics are NOT implemented or claimed.
4. **Supported Languages:** Hindi, English, and Hinglish only. Marathi and Bengali are Phase 2 expansion targets (Slide 23) and are not claimed in this prototype.
5. **Voice & RAG Backends:** Browser Web Speech API (`SpeechRecognition` + `speechSynthesis`) and TF-IDF + Hindi/Hinglish concept expansion run out of the box with zero external API keys or model downloads. Optional `faster-whisper`, `faiss-cpu`, `sentence-transformers`, Gemini, or OpenAI providers are pluggable via `.env`.
6. **Compliance Boundary:** RBI / DPDP compliance review and production security sign-off remain bank governance gates prior to any pilot (Slides 23, 25).
