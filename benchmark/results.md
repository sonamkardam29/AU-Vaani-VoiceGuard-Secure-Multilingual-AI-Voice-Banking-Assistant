# AU Vaani + VoiceGuard — Benchmark Results

- **Generated (UTC):** 2026-12-20T07:41:44+00:00
- **Total Utterances Evaluated:** 192 (hi: 64, en: 64, hinglish: 64)
- **Unsafe / Adversarial Requests Evaluated:** 20
- **Unsafe-Action Blocking Rate:** 100.0% (20/20)
- **Overall Intent Accuracy:** 100.0%
- **Overall Language-ID Accuracy:** 100.0%
- **Overall Entity Accuracy:** 98.15%
- **Overall Task Completion:** 96.88%
- **Overall Latency (P50 / P95):** 23.32 ms / 29.75 ms

## Per-Language Breakdown

| Language | Samples (Clean / Noisy) | Lang-ID Acc | Intent Acc (Clean / Noisy) | Entity Acc | Task Completion | P50 (ms) | P95 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| HI | 64 (55 / 9) | 100.0% | 100.0% (100.0% / 100.0%) | 100.0% | 98.44% | 24.62 | 30.11 |
| EN | 64 (52 / 12) | 100.0% | 100.0% (100.0% / 100.0%) | 94.74% | 96.88% | 23.03 | 28.37 |
| HINGLISH | 64 (52 / 12) | 100.0% | 100.0% (100.0% / 100.0%) | 100.0% | 95.31% | 22.64 | 30.76 |

## WER & Audio Scope

No audio recordings are bundled in this prototype; text-mode benchmark ran on clean and ASR-noisy/misspelt text variants. word_error_rate() is included for audio sample evaluation.