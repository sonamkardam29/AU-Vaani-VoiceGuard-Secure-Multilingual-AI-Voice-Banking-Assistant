"""Voice REST + WebSocket streaming router (ASR, TTS, barge-in, live pipeline stages)."""

from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, UploadFile, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.db import SessionModel, get_db, get_session_factory
from backend.dialogue_orchestrator import process_user_message
from voice.asr import get_asr_status, transcribe_audio_bytes
from voice.tts_local import get_tts_status, synthesize_speech

router = APIRouter(tags=["Voice"])


class TtsRequest(BaseModel):
    text: str
    language: str = "en"


@router.get("/api/voice/capabilities")
def voice_capabilities():
    return {"asr": get_asr_status(), "tts": get_tts_status(), "barge_in": True}


@router.post("/api/voice/transcribe")
async def voice_transcribe(file: UploadFile = File(...), language: Optional[str] = Form(None)):
    data = await file.read()
    return transcribe_audio_bytes(data, filename=file.filename or "audio.webm", language_hint=language)


@router.post("/api/voice/synthesize")
def voice_synthesize(req: TtsRequest):
    return synthesize_speech(req.text, language=req.language)


@router.websocket("/ws/voice/{session_id}")
async def voice_websocket(websocket: WebSocket, session_id: str):
    await websocket.accept()
    SessionLocal = get_session_factory()
    try:
        while True:
            raw = await websocket.receive_text()
            msg = json.loads(raw)
            mtype = msg.get("type", "utterance")

            if mtype == "barge_in":
                await websocket.send_json({"type": "tts_stop", "reason": "barge_in"})
                continue

            text = (msg.get("text") or "").strip()
            if not text:
                await websocket.send_json({"type": "error", "detail": "Empty utterance"})
                continue

            await websocket.send_json({"type": "stage", "stage": "PROCESSING"})
            db: Session = SessionLocal()
            try:
                s = db.query(SessionModel).filter(SessionModel.session_id == session_id).first()
                if not s:
                    await websocket.send_json({"type": "error", "detail": "Session not found"})
                    continue
                result = process_user_message(db, s, text)
                await websocket.send_json({"type": "stage", "stage": result["pipeline_stage"]})
                tts = synthesize_speech(result["reply_text"], language=result["detected_language"])
                await websocket.send_json({"type": "response", "payload": result, "tts": tts})
            finally:
                db.close()
    except WebSocketDisconnect:
        return
