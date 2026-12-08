from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.coaching import (
    CompanionChatRequest,
    CompanionChatResponse,
    FeedbackCreateRequest,
    FeedbackResponse,
    RecommendationDecisionRequest,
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
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate a recommendation from current user's consented, projected data."""
    return generate_recommendation(db, current_user)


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
