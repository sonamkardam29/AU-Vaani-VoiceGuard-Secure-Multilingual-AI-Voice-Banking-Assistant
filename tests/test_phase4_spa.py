"""Phase 4 test: FastAPI serves built React SPA and all frontend API endpoints."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TEST_DB = ROOT / "tests" / "test_phase4.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"

from backend.config import get_settings

get_settings.cache_clear()

from backend.db import Base, get_engine, get_session_factory, seed_database
from backend.main import app

eng = get_engine()
Base.metadata.drop_all(bind=eng)
Base.metadata.create_all(bind=eng)
_db = get_session_factory()()
seed_database(_db, force_reset=True)
_db.close()

client = TestClient(app)


def test_spa_served_by_fastapi():
    r = client.get("/")
    assert r.status_code == 200
    assert "AU Vaani + VoiceGuard" in r.text
    assert "/assets/" in r.text


def test_health_and_customers_endpoint():
    h = client.get("/api/health").json()
    assert h["ok"] is True
    c = client.get("/api/banking/customers").json()
    assert len(c["customers"]) >= 10
    assert c["data_label"] == "SYNTHETIC_DEMO_DATA"


def test_benchmark_results_served_by_api():
    b = client.get("/api/benchmark/results").json()
    assert b["available"] is True
    assert b["total_utterances"] >= 180
    assert b["total_unsafe"] >= 15
    assert "per_language" in b
