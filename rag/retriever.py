"""Grounded Knowledge Base Retriever for AU Vaani + VoiceGuard.

Loads .md, .txt, .pdf, and .csv files from kb/ (reusing vaani.app.kb.expand for
Hindi/Hinglish -> English concept expansion). Uses FAISS + sentence-transformers when
available and configured, with deterministic TF-IDF fallback for offline zero-key execution.
"""

from __future__ import annotations

import glob
import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from backend.config import ROOT_DIR, get_settings
from vaani.app.kb import expand as hinglish_expand

try:
    from pypdf import PdfReader
except Exception:
    PdfReader = None


@dataclass
class KBChunk:
    chunk_id: str
    source: str
    title: str
    text: str
    is_sample: bool


class KnowledgeBaseRetriever:
    def __init__(self, kb_dir: Optional[Path] = None, threshold: float = 0.22) -> None:
        self.kb_dir = kb_dir or (ROOT_DIR / "kb")
        if not self.kb_dir.exists():
            self.kb_dir = ROOT_DIR / "vaani" / "kb"
        self.threshold = threshold
        self.chunks: List[KBChunk] = []
        self.sources_meta: List[Dict[str, Any]] = []
        self.backend_used = "tfidf"
        self._tfidf: Optional[TfidfVectorizer] = None
        self._tfidf_matrix = None
        self._word_tfidf: Optional[TfidfVectorizer] = None
        self._word_matrix = None
        self._faiss_index = None
        self._embedder = None
        self.reload()

    def _extract_text(self, path: Path) -> str:
        ext = path.suffix.lower()
        if ext in (".md", ".txt", ".csv"):
            return path.read_text(encoding="utf-8", errors="ignore")
        if ext == ".pdf" and PdfReader is not None:
            reader = PdfReader(str(path))
            return "\n\n".join((p.extract_text() or "") for p in reader.pages)
        return ""

    def reload(self) -> None:
        self.chunks.clear()
        self.sources_meta.clear()
        files = sorted(
            [Path(p) for p in glob.glob(str(self.kb_dir / "*")) if Path(p).suffix.lower() in (".md", ".txt", ".pdf", ".csv")]
        )
        for fpath in files:
            raw = self._extract_text(fpath)
            if not raw.strip():
                continue
            lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
            title = lines[0].lstrip("# ").strip() if lines else fpath.name
            is_sample = "SAMPLE" in raw.upper() or "PLACEHOLDER" in raw.upper()
            blocks = [b.strip() for b in re.split(r"\n\s*\n", raw) if b.strip()]
            file_chunks = 0
            for idx, block in enumerate(blocks):
                if block.startswith("#") and len(block.splitlines()) == 1:
                    continue
                if len(block) < 25:
                    continue
                cid = f"{fpath.stem}_c{idx + 1}"
                self.chunks.append(KBChunk(chunk_id=cid, source=fpath.name, title=title, text=block, is_sample=is_sample))
                file_chunks += 1
            self.sources_meta.append(
                {
                    "filename": fpath.name,
                    "title": title,
                    "chunk_count": file_chunks,
                    "is_sample": is_sample,
                    "size_bytes": fpath.stat().st_size,
                }
            )

        texts = [f"{c.title} {c.text}" for c in self.chunks]
        if not texts:
            return

        # Dual TF-IDF (char_wb + word) for strong Hinglish & English matching offline
        self._tfidf = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True)
        self._tfidf_matrix = self._tfidf.fit_transform(texts)
        self._word_tfidf = TfidfVectorizer(ngram_range=(1, 2), lowercase=True)
        self._word_matrix = self._word_tfidf.fit_transform(texts)

        # Optional FAISS + sentence-transformers if available & not forced to tfidf
        settings = get_settings()
        if settings.rag_backend in ("auto", "faiss"):
            try:
                import faiss  # type: ignore
                from sentence_transformers import SentenceTransformer  # type: ignore

                self._embedder = SentenceTransformer(settings.embedding_model)
                vecs = self._embedder.encode(texts, normalize_embeddings=True)
                vecs = np.asarray(vecs, dtype="float32")
                idx = faiss.IndexFlatIP(vecs.shape[1])
                idx.add(vecs)
                self._faiss_index = idx
                self.backend_used = "faiss"
            except Exception:
                self._faiss_index = None
                self._embedder = None
                self.backend_used = "tfidf"

    def search(self, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        if not self.chunks or self._tfidf_matrix is None:
            return []
        expanded = hinglish_expand(query)

        if self._faiss_index is not None and self._embedder is not None:
            qv = self._embedder.encode([expanded], normalize_embeddings=True)
            scores, indices = self._faiss_index.search(np.asarray(qv, dtype="float32"), min(top_k, len(self.chunks)))
            results = []
            for sc, idx in zip(scores[0], indices[0]):
                if idx < 0:
                    continue
                c = self.chunks[int(idx)]
                results.append(
                    {
                        "chunk_id": c.chunk_id,
                        "source": c.source,
                        "title": c.title,
                        "text": c.text,
                        "score": round(float(sc), 3),
                        "is_sample": c.is_sample,
                    }
                )
            return results

        char_sims = cosine_similarity(self._tfidf.transform([expanded]), self._tfidf_matrix)[0]
        word_sims = cosine_similarity(self._word_tfidf.transform([expanded]), self._word_matrix)[0]
        blended = 0.65 * char_sims + 0.35 * word_sims
        top_idx = np.argsort(blended)[::-1][:top_k]
        results = []
        for i in top_idx:
            c = self.chunks[int(i)]
            results.append(
                {
                    "chunk_id": c.chunk_id,
                    "source": c.source,
                    "title": c.title,
                    "text": c.text,
                    "score": round(float(blended[int(i)]), 3),
                    "is_sample": c.is_sample,
                }
            )
        return results

    def answer(self, query: str, top_k: int = 3) -> Dict[str, Any]:
        hits = self.search(query, top_k=top_k)
        if not hits or hits[0]["score"] < self.threshold:
            return {
                "abstain": True,
                "answer": "I could not find a reliable grounded answer in the approved Knowledge Base. I can connect you to a human banking agent.",
                "chunks": hits,
                "sources": [],
                "backend": self.backend_used,
            }
        top = hits[0]
        return {
            "abstain": False,
            "answer": top["text"],
            "chunks": hits,
            "sources": list(dict.fromkeys(h["source"] for h in hits if h["score"] >= self.threshold)),
            "backend": self.backend_used,
        }


@lru_cache
def get_kb_retriever() -> KnowledgeBaseRetriever:
    return KnowledgeBaseRetriever()
