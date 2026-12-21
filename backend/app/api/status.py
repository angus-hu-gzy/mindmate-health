from datetime import date
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models.health import Activity, MoodCheckin
from app.models.user import User
from app.schemas.health import (
    ActivityCreateRequest,
    ActivityResponse,
    BodyMeasurementCreateRequest,
    BodyMeasurementResponse,
    MoodCheckinCreateRequest,
    MoodCheckinResponse,
    SparkSummaryResponse,
    TodayStatusResponse,
)
from app.services.health_service import (
    get_today_status,
    light_today_spark,
    list_body_measurements,
    record_body_measurement,
    record_manual_activity,
    record_mood_checkin,
)

router = APIRouter(tags=["status"])


@router.get("/status/today", response_model=TodayStatusResponse)
def read_today_status(
    target_date: date | None = Query(default=None),
    prefer_demo: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """获取今日（或指定日期）的穿戴状态、数据完整度、基线对比、活动时间线与主观反馈。"""
    return get_today_status(
        db,
        current_user.id,
        target_date,
        current_user.timezone,
        prefer_demo=prefer_demo,
    )


@router.post("/checkins", response_model=MoodCheckinResponse, status_code=status.HTTP_201_CREATED)
def create_checkin(
    payload: MoodCheckinCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """提交主观情绪/精力/压力校准打卡。"""
    return record_mood_checkin(db, current_user.id, payload)


@router.get("/checkins", response_model=list[MoodCheckinResponse])
def list_checkins(
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """查看当前用户近期主观校准记录。"""
    return (
        db.query(MoodCheckin)
        .filter(MoodCheckin.user_id == current_user.id)
        .order_by(MoodCheckin.checked_at.desc())
        .limit(limit)
        .all()
    )


@router.post("/activities", response_model=ActivityResponse, status_code=status.HTTP_201_CREATED)
def create_activity(
    payload: ActivityCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """手动录入学习、社交、兴趣或运动活动。"""
    return record_manual_activity(db, current_user.id, payload)


@router.get("/activities", response_model=list[ActivityResponse])
def list_activities(
    limit: int = Query(default=30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """查看当前用户近期活动记录。"""
    return (
        db.query(Activity)
        .filter(Activity.user_id == current_user.id)
        .order_by(Activity.started_at.desc())
        .limit(limit)
        .all()
    )


@router.post(
    "/body-measurements",
    response_model=BodyMeasurementResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_body_measurement(
    payload: BodyMeasurementCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """按实际测量时间记录体重与体脂率。"""
    return record_body_measurement(db, current_user.id, payload)


@router.get("/body-measurements", response_model=list[BodyMeasurementResponse])
def read_body_measurements(
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """查看当前用户按实测时间排序的体重与体脂历史记录。"""
    return list_body_measurements(db, current_user.id, limit=limit)


@router.post("/spark/checkin", response_model=SparkSummaryResponse)
def spark_checkin(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """一键点亮今日陪伴火花（按用户本地日期幂等）。"""
    return light_today_spark(db, current_user.id, current_user.timezone)
