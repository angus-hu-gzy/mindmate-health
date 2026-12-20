from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.health import (
    DemoClearResponse,
    DemoScenario,
    DemoSeedRequest,
    DemoSeedResponse,
)
from app.services.health_service import clear_demo_data, seed_demo_data

router = APIRouter(prefix="/demo", tags=["demo"])


@router.post("/seed", response_model=DemoSeedResponse)
def seed_demo(
    payload: DemoSeedRequest | None = Body(default=None),
    scenario: DemoScenario | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """主动加载明确标注 is_demo=True 的体验数据（支持默认 5 天与双剧本预设）。"""
    chosen = payload.scenario if payload is not None else (scenario or "default")
    return seed_demo_data(db, current_user.id, scenario=chosen)


@router.delete("/clear", response_model=DemoClearResponse)
def clear_demo(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """清除当前用户的全部演示数据，保留真实记录。"""
    return clear_demo_data(db, current_user.id)
