from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.reports import WeeklyReportResponse
from app.services.report_service import build_weekly_report

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/weekly", response_model=WeeklyReportResponse)
def read_weekly_report(
    days: int = Query(default=7, ge=3, le=30),
    include_demo: bool | None = Query(default=None),
    prefer_demo: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """生成近 N 日身心趋势与活动关联分析报告。"""
    return build_weekly_report(
        db,
        current_user,
        days=days,
        include_demo=include_demo,
        prefer_demo=prefer_demo,
    )
