from dataclasses import asdict
from datetime import date, datetime, time, timedelta, timezone
import hashlib
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException, status
import pandas as pd
from sqlalchemy.orm import Session

from app.core.completeness import evaluate_data_completeness
from app.models.health import (
    Activity,
    DataImportBatch,
    MoodCheckin,
    WearableMetric,
    WearableSample,
)
from app.models.user import User
from app.schemas.health import (
    ActivityCreateRequest,
    BaselineSummaryResponse,
    CompletenessSummary,
    DemoClearResponse,
    DemoSeedResponse,
    MoodCheckinCreateRequest,
    TodayStatusResponse,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _local_day_bounds_utc(day: date, timezone_name: str) -> tuple[datetime, datetime]:
    """Return the user's local calendar day as a half-open UTC interval."""
    try:
        local_tz = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, TypeError):
        local_tz = timezone.utc
    start_local = datetime.combine(day, time.min, tzinfo=local_tz)
    next_day_local = datetime.combine(day + timedelta(days=1), time.min, tzinfo=local_tz)
    return start_local.astimezone(timezone.utc), next_day_local.astimezone(timezone.utc)


def record_manual_activity(
    db: Session, user_id: str, payload: ActivityCreateRequest
) -> Activity:
    """
    手动记录日常活动（自习、社团、散步、运动等）。
    去重规则：仅当传入相同 idempotency_key 时返回已有记录以防网络重复提交；
    允许同一天多次记录同类手动活动。
    """
    if payload.idempotency_key:
        existing = (
            db.query(Activity)
            .filter(
                Activity.user_id == user_id,
                Activity.idempotency_key == payload.idempotency_key,
            )
            .first()
        )
        if existing is not None:
            return existing

    now = _utc_now()
    started_at = _as_utc(payload.started_at)
    ended_at = _as_utc(payload.ended_at) if payload.ended_at else None

    duration_minutes = payload.duration_minutes
    if duration_minutes is None and ended_at is not None and ended_at > started_at:
        duration_minutes = max(1, int(round((ended_at - started_at).total_seconds() / 60)))

    content_hash = hashlib.sha256(
        f"{user_id}|{payload.activity_type}|{payload.title}|{started_at.isoformat()}".encode("utf-8")
    ).hexdigest()

    activity = Activity(
        user_id=user_id,
        idempotency_key=payload.idempotency_key,
        activity_type=payload.activity_type,
        title=payload.title,
        started_at=started_at,
        ended_at=ended_at,
        duration_minutes=duration_minutes,
        avg_hr=payload.avg_hr,
        calories=payload.calories,
        notes=payload.notes,
        source="manual",
        is_demo=False,
        measured_at=started_at,
        synced_at=now,
        content_hash=content_hash,
    )
    db.add(activity)
    db.commit()
    db.refresh(activity)
    return activity


def record_mood_checkin(
    db: Session, user_id: str, payload: MoodCheckinCreateRequest
) -> MoodCheckin:
    """记录用户主观情绪/精力/压力校准；严禁覆盖或替代客观生理指标。"""
    if payload.context_activity_id:
        activity = (
            db.query(Activity)
            .filter(
                Activity.id == payload.context_activity_id,
                Activity.user_id == user_id,
            )
            .first()
        )
        if activity is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="关联的活动不存在或无权访问",
            )

    now = _utc_now()
    checked_at = _as_utc(payload.checked_at) if payload.checked_at else now

    checkin = MoodCheckin(
        user_id=user_id,
        checked_at=checked_at,
        energy_level=payload.energy_level,
        mood_valence=payload.mood_valence,
        stress_feeling=payload.stress_feeling,
        mood_tags=payload.mood_tags,
        note=payload.note,
        context_activity_id=payload.context_activity_id,
        source="manual",
        is_demo=False,
        measured_at=checked_at,
        synced_at=now,
    )
    db.add(checkin)
    db.commit()
    db.refresh(checkin)
    return checkin


def _compute_real_baseline_7d(
    db: Session, user_id: str, target_date: date
) -> BaselineSummaryResponse | None:
    """
    仅使用 is_demo == False 的真实穿戴数据，通过 Pandas 计算近 7 日个人基线。
    """
    window_start = target_date - timedelta(days=6)
    rows = (
        db.query(WearableMetric)
        .filter(
            WearableMetric.user_id == user_id,
            WearableMetric.is_demo.is_(False),
            WearableMetric.metric_date >= window_start,
            WearableMetric.metric_date <= target_date,
        )
        .all()
    )
    if not rows:
        return None

    df = pd.DataFrame(
        [
            {
                "metric_date": r.metric_date,
                "sleep_minutes": r.sleep_minutes,
                "resting_hr": r.resting_hr,
                "steps": r.steps,
                "body_battery_high": r.body_battery_high,
                "stress_avg": r.stress_avg,
            }
            for r in rows
        ]
    )

    def _safe_mean(col: str) -> float | None:
        series = df[col].dropna()
        return round(float(series.mean()), 1) if not series.empty else None

    return BaselineSummaryResponse(
        window_days=7,
        sample_days=int(df["metric_date"].nunique()),
        avg_sleep_minutes=_safe_mean("sleep_minutes"),
        avg_resting_hr=_safe_mean("resting_hr"),
        avg_steps=_safe_mean("steps"),
        avg_body_battery_high=_safe_mean("body_battery_high"),
        avg_stress=_safe_mean("stress_avg"),
    )


def get_today_status(
    db: Session,
    user_id: str,
    target_date: date | None = None,
    timezone_name: str = "UTC",
) -> TodayStatusResponse:
    """聚合今日（或指定日期）的穿戴指标、完整度门控、基线对比、活动时间线与主观打卡。"""
    try:
        local_tz = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, TypeError):
        local_tz = timezone.utc
    target = target_date or datetime.now(local_tz).date()
    completeness = evaluate_data_completeness(db, user_id)

    # 优先取 target_date 当天真实数据；若当天无真实数据，再查最近一条真实记录，最后才回退演示数据
    latest_metric = (
        db.query(WearableMetric)
        .filter(
            WearableMetric.user_id == user_id,
            WearableMetric.metric_date == target,
            WearableMetric.is_demo.is_(False),
        )
        .order_by(WearableMetric.synced_at.desc())
        .first()
    )
    if latest_metric is None:
        latest_metric = (
            db.query(WearableMetric)
            .filter(
                WearableMetric.user_id == user_id,
                WearableMetric.metric_date <= target,
                WearableMetric.is_demo.is_(False),
            )
            .order_by(WearableMetric.metric_date.desc(), WearableMetric.synced_at.desc())
            .first()
        )
    if latest_metric is None:
        latest_metric = (
            db.query(WearableMetric)
            .filter(
                WearableMetric.user_id == user_id,
                WearableMetric.metric_date <= target,
            )
            .order_by(WearableMetric.metric_date.desc(), WearableMetric.synced_at.desc())
            .first()
        )

    display_date = latest_metric.metric_date if latest_metric else target
    day_start, day_end = _local_day_bounds_utc(display_date, timezone_name)

    recent_samples = (
        db.query(WearableSample)
        .filter(
            WearableSample.user_id == user_id,
            WearableSample.sample_time >= day_start,
            WearableSample.sample_time < day_end,
        )
        .order_by(WearableSample.sample_time.asc())
        .all()
    )

    act_start, act_end = _local_day_bounds_utc(target, timezone_name)
    timeline_activities = (
        db.query(Activity)
        .filter(
            Activity.user_id == user_id,
            Activity.started_at >= act_start,
            Activity.started_at < act_end,
        )
        .order_by(Activity.started_at.desc())
        .all()
    )
    if not timeline_activities and display_date != target:
        timeline_activities = (
            db.query(Activity)
            .filter(
                Activity.user_id == user_id,
                Activity.started_at >= day_start,
                Activity.started_at < day_end,
            )
            .order_by(Activity.started_at.desc())
            .all()
        )

    mood_checkins = (
        db.query(MoodCheckin)
        .filter(
            MoodCheckin.user_id == user_id,
            MoodCheckin.checked_at >= act_start,
            MoodCheckin.checked_at < act_end,
        )
        .order_by(MoodCheckin.checked_at.desc())
        .all()
    )
    if not mood_checkins and display_date != target:
        mood_checkins = (
            db.query(MoodCheckin)
            .filter(
                MoodCheckin.user_id == user_id,
                MoodCheckin.checked_at >= day_start,
                MoodCheckin.checked_at < day_end,
            )
            .order_by(MoodCheckin.checked_at.desc())
            .all()
        )

    baseline_7d = (
        _compute_real_baseline_7d(db, user_id, display_date)
        if completeness.baseline_ready
        else None
    )

    has_demo_data = (
        completeness.demo_days > 0
        or (latest_metric is not None and latest_metric.is_demo)
        or any(a.is_demo for a in timeline_activities)
        or any(c.is_demo for c in mood_checkins)
    )

    return TodayStatusResponse(
        target_date=target,
        completeness=CompletenessSummary(**asdict(completeness)),
        latest_metric=latest_metric,
        recent_samples=recent_samples,
        baseline_7d=baseline_7d,
        timeline_activities=timeline_activities,
        mood_checkins=mood_checkins,
        has_demo_data=has_demo_data,
    )


def clear_demo_data(db: Session, user_id: str) -> DemoClearResponse:
    """仅删除当前用户的 is_demo == True 演示记录，绝不触碰真实健康数据。"""
    del_checkins = (
        db.query(MoodCheckin)
        .filter(MoodCheckin.user_id == user_id, MoodCheckin.is_demo.is_(True))
        .delete(synchronize_session=False)
    )
    del_activities = (
        db.query(Activity)
        .filter(Activity.user_id == user_id, Activity.is_demo.is_(True))
        .delete(synchronize_session=False)
    )
    del_samples = (
        db.query(WearableSample)
        .filter(WearableSample.user_id == user_id, WearableSample.is_demo.is_(True))
        .delete(synchronize_session=False)
    )
    del_metrics = (
        db.query(WearableMetric)
        .filter(WearableMetric.user_id == user_id, WearableMetric.is_demo.is_(True))
        .delete(synchronize_session=False)
    )
    del_batches = (
        db.query(DataImportBatch)
        .filter(DataImportBatch.user_id == user_id, DataImportBatch.is_demo.is_(True))
        .delete(synchronize_session=False)
    )
    db.commit()
    return DemoClearResponse(
        cleared=True,
        deleted_metrics=del_metrics,
        deleted_samples=del_samples,
        deleted_activities=del_activities,
        deleted_checkins=del_checkins,
        deleted_batches=del_batches,
    )


def seed_demo_data(db: Session, user_id: str) -> DemoSeedResponse:
    """
    主动写入明确标注 source='demo'、is_demo=True 的大学生近 5 日体验数据。
    先清理旧演示数据确保幂等性，且绝不计入真实个人基线。
    """
    clear_demo_data(db, user_id)
    now = _utc_now()
    user = db.query(User).filter(User.id == user_id).first()
    try:
        local_tz = ZoneInfo(user.timezone if user else "UTC")
    except (ZoneInfoNotFoundError, TypeError):
        local_tz = timezone.utc
    today = datetime.now(local_tz).date()

    def demo_time(day: date, hour: int, minute: int = 0) -> datetime:
        return datetime.combine(day, time(hour, minute), tzinfo=local_tz).astimezone(timezone.utc)

    demo_profiles = [
        (4, 410, 76, 61, 5800, 78, 34, 48, 31),
        (3, 365, 68, 64, 4200, 70, 22, 33, 44),
        (2, 445, 83, 59, 8900, 86, 40, 62, 26),
        (1, 390, 72, 62, 7400, 75, 29, 45, 36),
        (0, 425, 79, 60, 6350, 82, 38, 54, 29),
    ]

    seeded_metrics = 0
    seeded_samples = 0

    for offset, sleep_m, sleep_s, rhr, steps, bb_hi, bb_lo, bb_cur, stress in demo_profiles:
        d = today - timedelta(days=offset)
        measured_at = demo_time(d, 21)
        db.add(
            WearableMetric(
                user_id=user_id,
                metric_date=d,
                sleep_minutes=sleep_m,
                sleep_score=sleep_s,
                deep_sleep_minutes=int(round(sleep_m * 0.22)),
                light_sleep_minutes=int(round(sleep_m * 0.56)),
                rem_sleep_minutes=int(round(sleep_m * 0.22)),
                resting_hr=rhr,
                steps=steps,
                body_battery_high=bb_hi,
                body_battery_low=bb_lo,
                body_battery_current=bb_cur,
                stress_avg=stress,
                source="demo",
                is_demo=True,
                measured_at=measured_at,
                synced_at=now,
                missing_fields=[],
            )
        )
        seeded_metrics += 1

        if offset == 0:
            for hour, bb_val in ((8, bb_hi), (12, 68), (16, bb_lo), (20, bb_cur)):
                st = demo_time(d, hour)
                db.add(
                    WearableSample(
                        user_id=user_id,
                        sample_type="body_battery",
                        sample_time=st,
                        value_num=float(bb_val),
                        value_text="DEMO_POINT",
                        unit="score",
                        source="demo",
                        is_demo=True,
                        measured_at=st,
                        synced_at=now,
                    )
                )
                seeded_samples += 1

    today_morning = demo_time(today, 9)
    today_afternoon = demo_time(today, 14, 30)
    today_evening = demo_time(today, 18)

    act1 = Activity(
        user_id=user_id,
        external_id="demo-study-1",
        activity_type="study",
        title="高数复习与习题整理（演示）",
        started_at=today_morning,
        duration_minutes=110,
        notes="连续专注后略感用脑疲劳",
        source="demo",
        is_demo=True,
        measured_at=today_morning,
        synced_at=now,
    )
    act2 = Activity(
        user_id=user_id,
        external_id="demo-walk-1",
        activity_type="walking",
        title="操场傍晚散步（演示）",
        started_at=today_evening,
        duration_minutes=25,
        avg_hr=102,
        calories=95,
        source="demo",
        is_demo=True,
        measured_at=today_evening,
        synced_at=now,
    )
    db.add_all([act1, act2])
    db.flush()

    db.add_all(
        [
            MoodCheckin(
                user_id=user_id,
                checked_at=today_afternoon,
                energy_level=2,
                mood_valence=3,
                stress_feeling=4,
                mood_tags=["用脑疲劳", "想透气"],
                note="上午连续做题后有点提不起劲（演示记录）",
                context_activity_id=act1.id,
                source="demo",
                is_demo=True,
                measured_at=today_afternoon,
                synced_at=now,
            ),
            MoodCheckin(
                user_id=user_id,
                checked_at=today_evening + timedelta(minutes=30),
                energy_level=4,
                mood_valence=4,
                stress_feeling=2,
                mood_tags=["轻松", "恢复"],
                note="吹风散步 25 分钟后脑子清醒多了（演示记录）",
                context_activity_id=act2.id,
                source="demo",
                is_demo=True,
                measured_at=today_evening + timedelta(minutes=30),
                synced_at=now,
            ),
        ]
    )
    db.commit()

    return DemoSeedResponse(
        seeded_metrics=seeded_metrics,
        seeded_samples=seeded_samples,
        seeded_activities=2,
        seeded_checkins=2,
        message="已加载 5 天演示数据（所有记录均已明确标记 is_demo=True，不计入个人真实基线）",
    )
