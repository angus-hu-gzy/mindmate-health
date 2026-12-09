from dataclasses import asdict
from datetime import date, datetime, time, timedelta, timezone
import hashlib
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException, status
import pandas as pd
from sqlalchemy.orm import Session

from app.core.completeness import evaluate_data_completeness
from app.models.coaching import ActionRecord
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
    BodyMeasurementCreateRequest,
    BodyMeasurementResponse,
    CompletenessSummary,
    DemoClearResponse,
    DemoSeedResponse,
    MoodCheckinCreateRequest,
    SparkDayItem,
    SparkSummaryResponse,
    TodayStatusResponse,
    WellnessDimensionScore,
    WellnessScoreSummary,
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
            WearableSample.sample_type.notin_(["weight_kg", "body_fat_pct"]),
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

    wellness_score = _compute_wellness_score(latest_metric, mood_checkins, timeline_activities)
    latest_body = _get_latest_body_measurement(db, user_id)
    spark = compute_spark_summary(db, user_id, target, timezone_name)

    return TodayStatusResponse(
        target_date=target,
        completeness=CompletenessSummary(**asdict(completeness)),
        latest_metric=latest_metric,
        recent_samples=recent_samples,
        baseline_7d=baseline_7d,
        timeline_activities=[a for a in timeline_activities if a.activity_type != "spark_checkin"],
        mood_checkins=mood_checkins,
        has_demo_data=has_demo_data,
        wellness_score=wellness_score,
        latest_body_measurement=latest_body,
        spark=spark,
    )


def _compute_wellness_score(
    latest_metric: WearableMetric | None,
    mood_checkins: list[MoodCheckin],
    timeline_activities: list[Activity],
) -> WellnessScoreSummary:
    """
    可解释的 4 维度身心状态综合评估（0-100 分）：
    1) 睡眠恢复 (30%)  2) 身体电量与压力 (25%)  3) 主观精力与心情校准 (30%)  4) 日常活动投入 (15%)
    缺失维度不伪造，自动剔除并对可用维度重加权；可用维度少于 2 个时不输出总分。
    """
    raw_dims: list[dict] = []

    # 1. 睡眠恢复 (30%)
    if latest_metric and (latest_metric.sleep_score is not None or latest_metric.sleep_minutes is not None):
        if latest_metric.sleep_score is not None:
            s_score = max(0, min(100, int(round(latest_metric.sleep_score))))
            basis = f"采用穿戴睡眠评分 {latest_metric.sleep_score} 分"
            if latest_metric.sleep_minutes is not None:
                basis += f"（时长 {round(latest_metric.sleep_minutes / 60, 1)} 小时）"
        else:
            s_score = max(0, min(100, int(round((latest_metric.sleep_minutes / 450.0) * 100))))
            basis = f"按睡眠时长 {round(latest_metric.sleep_minutes / 60, 1)} 小时 / 参考 7.5 小时换算"
        raw_dims.append({"key": "sleep", "label": "睡眠恢复", "base": 30, "score": s_score, "available": True, "basis": basis})
    else:
        raw_dims.append({"key": "sleep", "label": "睡眠恢复", "base": 30, "score": None, "available": False, "basis": "暂无近期睡眠记录（未参与计分）"})

    # 2. 身体电量与压力 (25%)
    if latest_metric and (latest_metric.body_battery_current is not None or latest_metric.stress_avg is not None):
        parts = []
        basis_parts = []
        if latest_metric.body_battery_current is not None:
            parts.append(max(0, min(100, int(latest_metric.body_battery_current))))
            basis_parts.append(f"身体电量 {latest_metric.body_battery_current}")
        if latest_metric.stress_avg is not None:
            parts.append(max(0, min(100, 100 - int(latest_metric.stress_avg))))
            basis_parts.append(f"压力反向分 {100 - int(latest_metric.stress_avg)}（压力均值 {latest_metric.stress_avg}）")
        p_score = int(round(sum(parts) / len(parts)))
        raw_dims.append({"key": "physiology", "label": "生理电量与压力", "base": 25, "score": p_score, "available": True, "basis": "、".join(basis_parts)})
    else:
        raw_dims.append({"key": "physiology", "label": "生理电量与压力", "base": 25, "score": None, "available": False, "basis": "暂无电量或压力记录（未参与计分）"})

    # 3. 主观精力与心情校准 (30%)：优先采用真实打卡，避免演示记录污染真实评分
    real_checkins = [c for c in mood_checkins if not c.is_demo]
    chosen_checkin = real_checkins[0] if real_checkins else (mood_checkins[0] if mood_checkins else None)
    if chosen_checkin is not None:
        latest_c = chosen_checkin
        c_parts = [latest_c.energy_level * 20, latest_c.mood_valence * 20]
        c_basis = f"最近打卡精力 {latest_c.energy_level}/5、心情 {latest_c.mood_valence}/5"
        if latest_c.stress_feeling is not None:
            c_parts.append((6 - latest_c.stress_feeling) * 20)
            c_basis += f"、紧绷感 {latest_c.stress_feeling}/5"
        c_score = max(0, min(100, int(round(sum(c_parts) / len(c_parts)))))
        raw_dims.append({"key": "subjective", "label": "主观精力与心情", "base": 30, "score": c_score, "available": True, "basis": c_basis})
    else:
        raw_dims.append({"key": "subjective", "label": "主观精力与心情", "base": 30, "score": None, "available": False, "basis": "今日尚未完成主观校准（未参与计分）"})

    # 4. 日常活动投入 (15%)
    act_mins = sum(a.duration_minutes or 0 for a in timeline_activities)
    steps = latest_metric.steps if latest_metric else None
    if steps is not None or act_mins > 0:
        a_parts = []
        a_basis = []
        if steps is not None:
            a_parts.append(min(100, int(round((steps / 8000.0) * 100))))
            a_basis.append(f"步数 {steps} / 参考 8000 步")
        if act_mins > 0:
            a_parts.append(min(100, int(round((act_mins / 45.0) * 100))))
            a_basis.append(f"活动时长 {act_mins} 分钟")
        a_score = int(round(sum(a_parts) / len(a_parts)))
        raw_dims.append({"key": "activity", "label": "日常活动投入", "base": 15, "score": a_score, "available": True, "basis": "、".join(a_basis)})
    else:
        raw_dims.append({"key": "activity", "label": "日常活动投入", "base": 15, "score": None, "available": False, "basis": "暂无步数或活动记录（未参与计分）"})

    avail = [d for d in raw_dims if d["available"]]
    avail_weight_sum = sum(d["base"] for d in avail)

    dimensions: list[WellnessDimensionScore] = []
    for d in raw_dims:
        eff_w = int(round((d["base"] / avail_weight_sum) * 100)) if (d["available"] and avail_weight_sum > 0) else 0
        dimensions.append(
            WellnessDimensionScore(
                key=d["key"],
                label=d["label"],
                base_weight_pct=d["base"],
                effective_weight_pct=eff_w,
                score=d["score"],
                available=d["available"],
                basis=d["basis"],
            )
        )

    is_demo_based = bool(
        (latest_metric is not None and latest_metric.is_demo)
        or (chosen_checkin is not None and chosen_checkin.is_demo)
    )

    if len(avail) < 2 or avail_weight_sum == 0:
        total_score = None
        level = "样本不足"
        formula_note = "可用维度少于 2 项，暂不计算综合分；补充主观打卡或穿戴数据后自动生成。"
    else:
        total_score = int(round(sum(d["score"] * d["base"] for d in avail) / avail_weight_sum))
        if total_score >= 80:
            level = "状态充沛"
        elif total_score >= 65:
            level = "状态平稳"
        elif total_score >= 50:
            level = "略显疲惫"
        else:
            level = "建议优先恢复"
        if len(avail) == 4:
            formula_note = "按预设权重（睡眠 30% + 生理电量与压力 25% + 主观校准 30% + 活动投入 15%）加权汇总。"
        else:
            formula_note = f"当前仅 {len(avail)}/4 项维度有数据，缺失维度已剔除并按有效权重归一化计算。"

    return WellnessScoreSummary(
        total_score=total_score,
        level=level,
        is_demo_based=is_demo_based,
        available_dimensions=len(avail),
        total_dimensions=4,
        formula_note=formula_note,
        disclaimer="该分值仅用于日常状态回顾与自我觉察，不构成任何医学或心理诊断。",
        dimensions=dimensions,
    )


def record_body_measurement(
    db: Session,
    user_id: str,
    payload: BodyMeasurementCreateRequest,
) -> BodyMeasurementResponse:
    """按实际测量时间记录体重与体脂，严格不回填或覆盖其他日期。"""
    if payload.weight_kg is None and payload.body_fat_pct is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="请至少填写体重或体脂率中的一项")

    now = _utc_now()
    measured_at = payload.measured_at or now
    if measured_at.tzinfo is None:
        measured_at = measured_at.replace(tzinfo=timezone.utc)
    else:
        measured_at = measured_at.astimezone(timezone.utc)

    raw_note = {"note": payload.note.strip()} if payload.note and payload.note.strip() else None

    for s_type, val, unit in (
        ("weight_kg", payload.weight_kg, "kg"),
        ("body_fat_pct", payload.body_fat_pct, "%"),
    ):
        if val is None:
            continue
        existing = (
            db.query(WearableSample)
            .filter(
                WearableSample.user_id == user_id,
                WearableSample.sample_type == s_type,
                WearableSample.sample_time == measured_at,
                WearableSample.source == "manual",
            )
            .first()
        )
        if existing:
            existing.value_num = round(float(val), 1)
            existing.measured_at = measured_at
            existing.synced_at = now
            existing.raw_payload = raw_note
        else:
            db.add(
                WearableSample(
                    user_id=user_id,
                    sample_type=s_type,
                    sample_time=measured_at,
                    value_num=round(float(val), 1),
                    unit=unit,
                    source="manual",
                    is_demo=False,
                    measured_at=measured_at,
                    synced_at=now,
                    raw_payload=raw_note,
                )
            )
    db.commit()
    return BodyMeasurementResponse(
        measured_at=measured_at,
        weight_kg=round(float(payload.weight_kg), 1) if payload.weight_kg is not None else None,
        body_fat_pct=round(float(payload.body_fat_pct), 1) if payload.body_fat_pct is not None else None,
        source="manual",
        is_demo=False,
        note=payload.note.strip() if payload.note and payload.note.strip() else None,
    )


def list_body_measurements(db: Session, user_id: str, limit: int = 20) -> list[BodyMeasurementResponse]:
    rows = (
        db.query(WearableSample)
        .filter(
            WearableSample.user_id == user_id,
            WearableSample.sample_type.in_(["weight_kg", "body_fat_pct"]),
        )
        .order_by(WearableSample.measured_at.desc())
        .limit(limit * 2)
        .all()
    )
    grouped: dict[datetime, BodyMeasurementResponse] = {}
    for row in rows:
        key = row.measured_at
        if key not in grouped:
            grouped[key] = BodyMeasurementResponse(
                measured_at=row.measured_at,
                source=row.source,
                is_demo=row.is_demo,
                note=(row.raw_payload or {}).get("note") if isinstance(row.raw_payload, dict) else None,
            )
        if row.sample_type == "weight_kg":
            grouped[key].weight_kg = row.value_num
        elif row.sample_type == "body_fat_pct":
            grouped[key].body_fat_pct = row.value_num
    return sorted(grouped.values(), key=lambda x: x.measured_at, reverse=True)[:limit]


def _get_latest_body_measurement(db: Session, user_id: str) -> BodyMeasurementResponse | None:
    items = list_body_measurements(db, user_id, limit=1)
    return items[0] if items else None


WEEKDAY_CN = ["一", "二", "三", "四", "五", "六", "日"]


def _as_utc_dt(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def compute_spark_summary(
    db: Session,
    user_id: str,
    target_date: date | None = None,
    timezone_name: str = "UTC",
) -> SparkSummaryResponse:
    """
    计算用户的「温柔陪伴火花」连续天数：
    - 当天完成任意真实主观打卡、真实活动/火花签到、或兴趣/建议行动即视为点亮当天火花；
    - 累计每满 3 天攒 1 次缓冲（最多 2 次），偶尔漏签 1 天可温柔续接，减少断签焦虑。
    """
    try:
        local_tz = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, TypeError):
        local_tz = timezone.utc
    today = target_date or datetime.now(local_tz).date()

    lit_dates: set[date] = set()

    for (checked_at,) in (
        db.query(MoodCheckin.checked_at)
        .filter(MoodCheckin.user_id == user_id, MoodCheckin.is_demo.is_(False))
        .all()
    ):
        if checked_at:
            lit_dates.add(_as_utc_dt(checked_at).astimezone(local_tz).date())

    for (started_at,) in (
        db.query(Activity.started_at)
        .filter(Activity.user_id == user_id, Activity.is_demo.is_(False))
        .all()
    ):
        if started_at:
            lit_dates.add(_as_utc_dt(started_at).astimezone(local_tz).date())

    for (completed_at,) in (
        db.query(ActionRecord.completed_at)
        .filter(ActionRecord.user_id == user_id, ActionRecord.completed_at.is_not(None))
        .all()
    ):
        if completed_at:
            lit_dates.add(_as_utc_dt(completed_at).astimezone(local_tz).date())

    lit_dates = {d for d in lit_dates if d <= today}
    total_lit = len(lit_dates)
    lit_today = today in lit_dates
    shields_earned = min(2, total_lit // 3)

    # 计算当前连签（若今天未点亮，仍从昨天回溯保留待续状态；允许最多 1 次单日缓冲桥接）
    bridged_dates: set[date] = set()
    shields_left = shields_earned
    current_streak = 0
    cursor = today if lit_today else (today - timedelta(days=1))
    while True:
        if cursor in lit_dates:
            current_streak += 1
            cursor -= timedelta(days=1)
        elif shields_left > 0 and (cursor - timedelta(days=1)) in lit_dates:
            shields_left -= 1
            bridged_dates.add(cursor)
            cursor -= timedelta(days=1)
        else:
            break

    # 计算历史最长连签（不含缓冲的纯连续天数）
    longest_streak = 0
    if lit_dates:
        sorted_days = sorted(lit_dates)
        run = 1
        longest_streak = 1
        for prev_d, curr_d in zip(sorted_days, sorted_days[1:]):
            if (curr_d - prev_d).days == 1:
                run += 1
                longest_streak = max(longest_streak, run)
            else:
                run = 1
    longest_streak = max(longest_streak, current_streak)

    recent_7d = []
    for offset in range(6, -1, -1):
        d = today - timedelta(days=offset)
        recent_7d.append(
            SparkDayItem(
                date=d,
                weekday_label=WEEKDAY_CN[d.weekday()],
                lit=d in lit_dates,
                is_today=(d == today),
                bridged_by_shield=(d in bridged_dates),
            )
        )

    if current_streak >= 14:
        stage_label = "长明暖光"
    elif current_streak >= 7:
        stage_label = "稳步同行"
    elif current_streak >= 3:
        stage_label = "火苗渐旺"
    elif current_streak >= 1:
        stage_label = "微光初燃"
    else:
        stage_label = "等待点亮"

    if lit_today:
        encouragement = (
            f"今天的陪伴火花已点亮，已连续照顾自己 {current_streak} 天。"
            if current_streak >= 2
            else "今天的陪伴火花已点亮，迈出了轻松的一步。"
        )
    elif current_streak > 0:
        encouragement = f"已有 {current_streak} 天陪伴火花，点一下或做次 5 秒打卡即可续上今天。"
    else:
        encouragement = "点一下「点亮今日火花」，或记录任意一次感受/活动，开启你的陪伴记录。"

    return SparkSummaryResponse(
        current_streak=current_streak,
        longest_streak=longest_streak,
        lit_today=lit_today,
        shields_available=shields_left,
        total_lit_days=total_lit,
        stage_label=stage_label,
        encouragement=encouragement,
        recent_7d=recent_7d,
    )


def light_today_spark(
    db: Session,
    user_id: str,
    timezone_name: str = "UTC",
) -> SparkSummaryResponse:
    """一键点亮今日陪伴火花（按用户本地日期幂等，不扭曲情绪或运动统计）。"""
    try:
        local_tz = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, TypeError):
        local_tz = timezone.utc
    now = _utc_now()
    today = now.astimezone(local_tz).date()
    idem_key = f"spark-{today.isoformat()}"

    existing = (
        db.query(Activity)
        .filter(Activity.user_id == user_id, Activity.idempotency_key == idem_key)
        .first()
    )
    if existing is None:
        db.add(
            Activity(
                user_id=user_id,
                idempotency_key=idem_key,
                activity_type="spark_checkin",
                title="点亮今日陪伴火花",
                started_at=now,
                duration_minutes=1,
                source="manual",
                is_demo=False,
                measured_at=now,
                synced_at=now,
            )
        )
        db.commit()
    return compute_spark_summary(db, user_id, today, timezone_name)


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
