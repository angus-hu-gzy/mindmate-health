from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.health import DemoClearResponse, DemoSeedResponse
from app.services.health_service import clear_demo_data, seed_demo_data

router = APIRouter(prefix="/demo", tags=["demo"])


@router.post("/seed", response_model=DemoSeedResponse)
def seed_demo(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """主动加载明确标注 is_demo=True 的体验数据。"""
    return seed_demo_data(db, current_user.id)


@router.delete("/clear", response_model=DemoClearResponse)
def clear_demo(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """清除当前用户的全部演示数据，保留真实记录。"""
    return clear_demo_data(db, current_user.id)
