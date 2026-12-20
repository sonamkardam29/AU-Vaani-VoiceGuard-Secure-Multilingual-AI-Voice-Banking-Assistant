"""Unified FastAPI application for AU Vaani + VoiceGuard."""

from __future__ import annotations

from contextlib import asynccontextmanager
import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.banking import router as banking_router
from backend.config import ROOT_DIR, get_settings
from backend.db import get_session_factory, init_db, seed_database
from backend.routers_analytics import router as analytics_router
from backend.routers_assistant import router as assistant_router
from backend.routers_escalations import router as escalations_router
from backend.routers_rag import router as rag_router
from backend.routers_voice import router as voice_router
from backend.routers_voiceguard import router as voiceguard_router

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    SessionLocal = get_session_factory()
    db = SessionLocal()
    try:
        seed_database(db, force_reset=False)
    finally:
        db.close()
    yield


app = FastAPI(
    title="AU Vaani + VoiceGuard",
    description="Multilingual AI Voice Banking Assistant secured by VoiceGuard.",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list + ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(voiceguard_router)
app.include_router(banking_router)
app.include_router(assistant_router)
app.include_router(rag_router)
app.include_router(escalations_router)
app.include_router(analytics_router)
app.include_router(voice_router)


@app.get("/api/health")
def health():
    return {
        "ok": True,
        "service": settings.app_name,
        "llm_provider": settings.llm_provider,
        "asr_provider": settings.asr_provider,
        "tts_provider": settings.tts_provider,
        "prototype_disclosure": "Hackathon prototype using synthetic customer data and simulated OTP authentication.",
    }


@app.get("/api/benchmark/results")
def get_benchmark_results():
    res_path = ROOT_DIR / "benchmark" / "results.json"
    if not res_path.exists():
        return {"available": False, "message": "Benchmark has not been run yet. Execute python benchmark/run_benchmark.py."}
    return {"available": True, **json.loads(res_path.read_text(encoding="utf-8"))}


FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"
if FRONTEND_DIST.exists() and (FRONTEND_DIST / "index.html").exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.exists() and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
