import io
import os
import subprocess
import tempfile

import edge_tts
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.coaching import (
    CompanionChatRequest,
    CompanionChatResponse,
    CompanionTTSRequest,
    FeedbackCreateRequest,
    FeedbackResponse,
    RecommendationDecisionRequest,
    RecommendationGenerateRequest,
    RecommendationResponse,
)
from app.services.coaching_service import (
    chat_with_companion,
    decide_recommendation,
    generate_recommendation,
    list_feedback,
    list_recommendations,
    record_feedback,
)

router = APIRouter(tags=["coaching"])


@router.post(
    "/recommendations/generate",
    response_model=RecommendationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_recommendation(
    payload: RecommendationGenerateRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate a recommendation from current user's consented, projected data and feedback history."""
    available_minutes = payload.available_minutes if payload else None
    trigger_source = payload.trigger_source if payload else "manual"
    focus_tag = payload.focus_tag if payload else "auto"
    prefer_demo = payload.prefer_demo if payload else False
    return generate_recommendation(
        db,
        current_user,
        available_minutes=available_minutes,
        trigger_source=trigger_source,
        focus_tag=focus_tag,
        prefer_demo=prefer_demo,
    )


@router.get("/recommendations", response_model=list[RecommendationResponse])
def read_recommendations(
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_recommendations(db, current_user.id, limit)


@router.post(
    "/recommendations/{recommendation_id}/decision",
    response_model=RecommendationResponse,
)
def update_recommendation_decision(
    recommendation_id: str,
    payload: RecommendationDecisionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return decide_recommendation(db, current_user.id, recommendation_id, payload)


@router.post("/feedback", response_model=FeedbackResponse, status_code=status.HTTP_201_CREATED)
def create_feedback(
    payload: FeedbackCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return record_feedback(db, current_user.id, payload)


@router.get("/feedback", response_model=list[FeedbackResponse])
def read_feedback(
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_feedback(db, current_user.id, limit)


@router.post("/companion/chat", response_model=CompanionChatResponse)
def companion_chat(
    payload: CompanionChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """自然语言陪伴对话（支持手机文本与耳机简短语音陪伴模式，脱敏结合近期状态与兴趣亲和度）。"""
    return chat_with_companion(db, current_user, payload)


@router.post("/companion/tts")
async def companion_tts(
    payload: CompanionTTSRequest,
    current_user: User = Depends(get_current_user),
):
    """将陪伴回复合成为中文语音（优先使用 Edge 神经网络女声，离线时自动回退系统 SAPI WAV）。"""
    clean_text = payload.text.strip()
    try:
        communicate = edge_tts.Communicate(clean_text, payload.voice)
        buf = io.BytesIO()
        async for chunk in communicate.stream():
            if chunk.get("type") == "audio":
                buf.write(chunk["data"])
        audio_bytes = buf.getvalue()
        if audio_bytes:
            return Response(content=audio_bytes, media_type="audio/mpeg")
    except Exception:
        pass

    # Windows 本地离线兜底（System.Speech SAPI）
    if os.name == "nt":
        tmp_wav = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        tmp_path = tmp_wav.name
        tmp_wav.close()
        try:
            ps_script = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                "$s.SetOutputToWaveFile($env:MM_TTS_OUT); "
                "$s.Speak($env:MM_TTS_TEXT); "
                "$s.Dispose()"
            )
            env = {**os.environ, "MM_TTS_OUT": tmp_path, "MM_TTS_TEXT": clean_text}
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                env=env,
                check=True,
                timeout=15,
            )
            with open(tmp_path, "rb") as f:
                wav_bytes = f.read()
            if wav_bytes:
                return Response(content=wav_bytes, media_type="audio/wav")
        except Exception:
            pass
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    raise HTTPException(status_code=503, detail="语音合成服务暂不可用")
