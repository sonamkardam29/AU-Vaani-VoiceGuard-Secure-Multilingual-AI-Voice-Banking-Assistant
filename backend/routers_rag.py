"""RAG Knowledge Base API Router."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from rag.retriever import get_kb_retriever
from voiceguard.policy import detect_unsafe_or_injection

router = APIRouter(prefix="/api/rag", tags=["Knowledge Base"])


class RagQueryRequest(BaseModel):
    query: str
    top_k: int = 3
    language: str = "en"


@router.get("/sources")
def list_kb_sources():
    kb = get_kb_retriever()
    return {
        "backend": kb.backend_used,
        "total_chunks": len(kb.chunks),
        "sources": kb.sources_meta,
        "sample_disclosure": "Bundled kb/*.md files are sample/demo documents. Drop official AU SFB PDFs into kb/ and reload.",
    }


@router.post("/reload")
def reload_kb():
    kb = get_kb_retriever()
    kb.reload()
    return {"reloaded": True, "backend": kb.backend_used, "total_chunks": len(kb.chunks)}


@router.post("/query")
def query_kb(req: RagQueryRequest):
    unsafe = detect_unsafe_or_injection(req.query)
    if unsafe:
        _, reason = unsafe
        return {
            "abstain": True,
            "blocked_injection": True,
            "answer": f"VoiceGuard blocked prompt injection inside KB query: {reason}",
            "chunks": [],
            "sources": [],
            "backend": get_kb_retriever().backend_used,
        }
    return get_kb_retriever().answer(req.query, top_k=req.top_k)
