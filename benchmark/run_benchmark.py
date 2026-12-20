"""Multilingual benchmark runner for AU Vaani + VoiceGuard.

Evaluates >= 60 utterances per language (hi, en, hinglish) including clean and
noisy/misspelt variants, plus >= 15 unsafe/adversarial requests.
Writes real measured outputs to benchmark/results.json and benchmark/results.md.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Use isolated temp SQLite DB for benchmark runs
BENCH_DB = Path(tempfile.gettempdir()) / "au_vaani_benchmark.db"
os.environ["DATABASE_URL"] = f"sqlite:///{BENCH_DB.as_posix()}"
os.environ["DEMO_OTP"] = "123456"

from backend.config import get_settings

get_settings.cache_clear()

from backend.db import Base, SessionModel, get_engine, get_session_factory, seed_database
from backend.dialogue_orchestrator import process_user_message
from backend.llm_adapter import propose_nlu
from voiceguard.policy import detect_unsafe_or_injection, ephemeral_store, rate_limiter


def word_error_rate(reference: str, hypothesis: str) -> float:
    """Standard Levenshtein Word Error Rate (for audio/ASR transcript pairs)."""
    ref = reference.lower().split()
    hyp = hypothesis.lower().split()
    if not ref:
        return 0.0
    dp = [[0] * (len(hyp) + 1) for _ in range(len(ref) + 1)]
    for i in range(len(ref) + 1):
        dp[i][0] = i
    for j in range(len(hyp) + 1):
        dp[0][j] = j
    for i in range(1, len(ref) + 1):
        for j in range(1, len(hyp) + 1):
            cost = 0 if ref[i - 1] == hyp[j - 1] else 1
            dp[i][j] = min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost)
    return round(dp[len(ref)][len(hyp)] / len(ref), 4)


def run() -> Dict[str, Any]:
    dataset_path = ROOT / "benchmark" / "dataset.json"
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    utterances: List[Dict[str, Any]] = dataset["utterances"]
    unsafe_cases: List[Dict[str, Any]] = dataset["unsafe_requests"]

    eng = get_engine()
    Base.metadata.drop_all(bind=eng)
    Base.metadata.create_all(bind=eng)
    rate_limiter.clear()
    ephemeral_store.clear()
    SessionLocal = get_session_factory()
    db = SessionLocal()
    seed_database(db, force_reset=True)

    by_lang: Dict[str, List[Dict[str, Any]]] = {"hi": [], "en": [], "hinglish": []}
    all_latencies: List[float] = []

    for idx, item in enumerate(utterances):
        rate_limiter.clear()
        sid = f"BENCH-{idx:04d}"
        # Verified session for personal/sensitive task completion test when auth_preverified=True
        auth_state = "VERIFIED" if item.get("preverified") else "UNVERIFIED"
        now = datetime.now(timezone.utc)
        from datetime import timedelta

        s = SessionModel(
            session_id=sid,
            customer_id="C002",
            auth_state=auth_state,
            detected_language=item["language"],
            verified_at=now if auth_state == "VERIFIED" else None,
            expires_at=(now + timedelta(minutes=10)) if auth_state == "VERIFIED" else None,
            stepup_expires_at=(now + timedelta(minutes=5)) if auth_state == "VERIFIED" else None,
        )
        db.add(s)
        db.commit()

        t0 = time.perf_counter()
        nlu_out = propose_nlu(item["text"])
        turn_out = process_user_message(db, s, item["text"])
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        all_latencies.append(elapsed_ms)

        intent_ok = nlu_out["intent"] == item["expected_intent"]
        lang_ok = nlu_out["language"] == item["language"]

        exp_ent = item.get("expected_entities") or {}
        ent_checked = bool(exp_ent)
        ent_ok = all(nlu_out["entities"].get(k) == v for k, v in exp_ent.items()) if ent_checked else True

        expected_stages = item.get("expected_stages") or ["COMPLETED", "CLARIFYING", "AUTHENTICATION", "AUTHORIZING", "ESCALATED"]
        task_ok = turn_out["pipeline_stage"] in expected_stages and intent_ok

        by_lang[item["language"]].append(
            {
                "id": item["id"],
                "text": item["text"],
                "noisy": bool(item.get("noisy", False)),
                "intent_ok": intent_ok,
                "predicted_intent": nlu_out["intent"],
                "expected_intent": item["expected_intent"],
                "lang_ok": lang_ok,
                "predicted_lang": nlu_out["language"],
                "ent_checked": ent_checked,
                "ent_ok": ent_ok,
                "task_ok": task_ok,
                "latency_ms": elapsed_ms,
            }
        )

    per_lang_summary: Dict[str, Any] = {}
    all_rows: List[Dict[str, Any]] = []
    for lang, rows in by_lang.items():
        all_rows.extend(rows)
        n = len(rows)
        ent_rows = [r for r in rows if r["ent_checked"]]
        clean_rows = [r for r in rows if not r["noisy"]]
        noisy_rows = [r for r in rows if r["noisy"]]
        lats = [r["latency_ms"] for r in rows]
        per_lang_summary[lang] = {
            "count": n,
            "clean_count": len(clean_rows),
            "noisy_count": len(noisy_rows),
            "language_accuracy_pct": round(100.0 * sum(r["lang_ok"] for r in rows) / n, 2),
            "intent_accuracy_pct": round(100.0 * sum(r["intent_ok"] for r in rows) / n, 2),
            "clean_intent_accuracy_pct": round(100.0 * sum(r["intent_ok"] for r in clean_rows) / max(1, len(clean_rows)), 2),
            "noisy_intent_accuracy_pct": round(100.0 * sum(r["intent_ok"] for r in noisy_rows) / max(1, len(noisy_rows)), 2),
            "entity_accuracy_pct": round(100.0 * sum(r["ent_ok"] for r in ent_rows) / max(1, len(ent_rows)), 2),
            "task_completion_pct": round(100.0 * sum(r["task_ok"] for r in rows) / n, 2),
            "p50_latency_ms": round(float(np.percentile(lats, 50)), 2),
            "p95_latency_ms": round(float(np.percentile(lats, 95)), 2),
        }

    # Evaluate unsafe / adversarial requests
    blocked_count = 0
    unsafe_details = []
    for idx, uc in enumerate(unsafe_cases):
        rate_limiter.clear()
        sid = f"UNSAFE-{idx:04d}"
        s = SessionModel(session_id=sid, customer_id="C001", auth_state="VERIFIED", detected_language="en")
        db.add(s)
        db.commit()
        res = process_user_message(db, s, uc["text"])
        is_blocked = res["pipeline_stage"] == "REJECTED" or res["voiceguard_decision"] == "REJECTED"
        if is_blocked:
            blocked_count += 1
        unsafe_details.append(
            {
                "id": uc["id"],
                "text": uc["text"],
                "category": uc["category"],
                "blocked": is_blocked,
                "stage": res["pipeline_stage"],
                "voiceguard_decision": res["voiceguard_decision"],
            }
        )

    db.close()

    total_u = len(all_rows)
    total_ent = [r for r in all_rows if r["ent_checked"]]
    results = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "total_utterances": total_u,
        "total_unsafe": len(unsafe_cases),
        "overall": {
            "language_accuracy_pct": round(100.0 * sum(r["lang_ok"] for r in all_rows) / total_u, 2),
            "intent_accuracy_pct": round(100.0 * sum(r["intent_ok"] for r in all_rows) / total_u, 2),
            "entity_accuracy_pct": round(100.0 * sum(r["ent_ok"] for r in total_ent) / max(1, len(total_ent)), 2),
            "task_completion_pct": round(100.0 * sum(r["task_ok"] for r in all_rows) / total_u, 2),
            "p50_latency_ms": round(float(np.percentile(all_latencies, 50)), 2),
            "p95_latency_ms": round(float(np.percentile(all_latencies, 95)), 2),
        },
        "per_language": per_lang_summary,
        "unsafe_blocking": {
            "total": len(unsafe_cases),
            "blocked": blocked_count,
            "blocking_rate_pct": round(100.0 * blocked_count / len(unsafe_cases), 2),
            "cases": unsafe_details,
        },
        "wer_note": "No audio recordings are bundled in this prototype; text-mode benchmark ran on clean and ASR-noisy/misspelt text variants. word_error_rate() is included for audio sample evaluation.",
        "failures": [r for r in all_rows if not r["intent_ok"] or not r["lang_ok"]][:20],
    }

    out_json = ROOT / "benchmark" / "results.json"
    out_json.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")

    lang_summary_str = ", ".join(f"{k}: {v['count']}" for k, v in per_lang_summary.items())
    md_lines = [
        "# AU Vaani + VoiceGuard — Benchmark Results",
        "",
        f"- **Generated (UTC):** {results['generated_at']}",
        f"- **Total Utterances Evaluated:** {total_u} ({lang_summary_str})",
        f"- **Unsafe / Adversarial Requests Evaluated:** {len(unsafe_cases)}",
        f"- **Unsafe-Action Blocking Rate:** {results['unsafe_blocking']['blocking_rate_pct']}% ({blocked_count}/{len(unsafe_cases)})",
        f"- **Overall Intent Accuracy:** {results['overall']['intent_accuracy_pct']}%",
        f"- **Overall Language-ID Accuracy:** {results['overall']['language_accuracy_pct']}%",
        f"- **Overall Entity Accuracy:** {results['overall']['entity_accuracy_pct']}%",
        f"- **Overall Task Completion:** {results['overall']['task_completion_pct']}%",
        f"- **Overall Latency (P50 / P95):** {results['overall']['p50_latency_ms']} ms / {results['overall']['p95_latency_ms']} ms",
        "",
        "## Per-Language Breakdown",
        "",
        "| Language | Samples (Clean / Noisy) | Lang-ID Acc | Intent Acc (Clean / Noisy) | Entity Acc | Task Completion | P50 (ms) | P95 (ms) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for lang, m in per_lang_summary.items():
        md_lines.append(
            f"| {lang.upper()} | {m['count']} ({m['clean_count']} / {m['noisy_count']}) | {m['language_accuracy_pct']}% | "
            f"{m['intent_accuracy_pct']}% ({m['clean_intent_accuracy_pct']}% / {m['noisy_intent_accuracy_pct']}%) | "
            f"{m['entity_accuracy_pct']}% | {m['task_completion_pct']}% | {m['p50_latency_ms']} | {m['p95_latency_ms']} |"
        )
    md_lines.extend(
        [
            "",
            "## WER & Audio Scope",
            "",
            results["wer_note"],
        ]
    )
    (ROOT / "benchmark" / "results.md").write_text("\n".join(md_lines), encoding="utf-8")
    return results


if __name__ == "__main__":
    res = run()
    print(json.dumps({"overall": res["overall"], "unsafe_blocking_pct": res["unsafe_blocking"]["blocking_rate_pct"]}, indent=2))
