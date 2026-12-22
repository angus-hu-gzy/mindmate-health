from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.orm import Session

from app.models.coaching import ActionRecord, Feedback, Interest, Recommendation
from app.models.health import Activity, MoodCheckin, WearableMetric
from app.models.user import User
from app.schemas.reports import (
    ActivityCorrelationItem,
    DailyReportPoint,
    EvaluationMetricsSummary,
    InterestHighlightItem,
    ReportSummaryKPIs,
    WeeklyReportResponse,
)

ACTIVITY_TYPE_LABELS = {
    "running": "跑步",
    "walking": "散步",
    "cycling": "骑行",
    "study": "专注学习",
    "meditation": "冥想放松",
    "social": "社交互动",
    "reading": "阅读",
    "workout": "力量/训练",
    "creative": "创作",
}


def _local_tz(user: User):
    try:
        return ZoneInfo(user.timezone)
    except (ZoneInfoNotFoundError, TypeError):
        return timezone.utc


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _avg(values: list[float | int]) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), 2)


def build_weekly_report(
    db: Session,
    user: User,
    days: int = 7,
    include_demo: bool | None = None,
    prefer_demo: bool = False,
) -> WeeklyReportResponse:
    tz = _local_tz(user)
    end_date = datetime.now(tz).date()
    start_date = end_date - timedelta(days=days - 1)

    start_utc = datetime.combine(start_date, time.min, tzinfo=tz).astimezone(timezone.utc)
    end_utc = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=tz).astimezone(timezone.utc)

    # 先查真实数据；prefer_demo=True 且存在当前用户演示穿戴指标时，保留演示趋势并合并实时主观打卡
    prefer_demo_active = False
    live_real_checkins_merged = False
    if prefer_demo:
        demo_metrics_in_window = (
            db.query(WearableMetric)
            .filter(
                WearableMetric.user_id == user.id,
                WearableMetric.is_demo.is_(True),
                WearableMetric.metric_date >= start_date,
                WearableMetric.metric_date <= end_date,
            )
            .all()
        )
        if demo_metrics_in_window:
            prefer_demo_active = True

    if prefer_demo_active:
        metrics = demo_metrics_in_window
        activities = (
            db.query(Activity)
            .filter(
                Activity.user_id == user.id,
                Activity.is_demo.is_(True),
                Activity.started_at >= start_utc,
                Activity.started_at < end_utc,
            )
            .all()
        )
        demo_checkins = (
            db.query(MoodCheckin)
            .filter(
                MoodCheckin.user_id == user.id,
                MoodCheckin.is_demo.is_(True),
                MoodCheckin.checked_at >= start_utc,
                MoodCheckin.checked_at < end_utc,
            )
            .all()
        )
        raw_live_real = (
            db.query(MoodCheckin)
            .filter(
                MoodCheckin.user_id == user.id,
                MoodCheckin.is_demo.is_(False),
                MoodCheckin.checked_at >= start_utc,
                MoodCheckin.checked_at < end_utc,
            )
            .all()
        )
        demo_seed_at = max((_as_utc(m.synced_at) for m in metrics), default=None)
        live_real_checkins = [
            c for c in raw_live_real if demo_seed_at is None or _as_utc(c.synced_at) >= demo_seed_at
        ]
        checkins = demo_checkins + live_real_checkins
        live_real_checkins_merged = bool(live_real_checkins)
        real_days = 0
        has_real_any = False
        shifted_to_latest_real = False
        is_demo_data = True
    else:
        real_metrics = (
            db.query(WearableMetric)
            .filter(
                WearableMetric.user_id == user.id,
                WearableMetric.is_demo.is_(False),
                WearableMetric.metric_date >= start_date,
                WearableMetric.metric_date <= end_date,
            )
            .all()
        )
        real_activities = (
            db.query(Activity)
            .filter(
                Activity.user_id == user.id,
                Activity.is_demo.is_(False),
                Activity.activity_type != "spark_checkin",
                Activity.started_at >= start_utc,
                Activity.started_at < end_utc,
            )
            .all()
        )
        real_checkins = (
            db.query(MoodCheckin)
            .filter(
                MoodCheckin.user_id == user.id,
                MoodCheckin.is_demo.is_(False),
                MoodCheckin.checked_at >= start_utc,
                MoodCheckin.checked_at < end_utc,
            )
            .all()
        )

        real_days = len({m.metric_date for m in real_metrics})
        has_real_any = bool(real_metrics or real_activities or real_checkins)
        shifted_to_latest_real = False

        # 若当前窗口无真实记录，检查历史是否有真实导入数据；若有则自动锚定到最近真实数据日期（如佳明历史导出包）
        if not has_real_any:
            latest_real_metric = (
                db.query(WearableMetric)
                .filter(WearableMetric.user_id == user.id, WearableMetric.is_demo.is_(False))
                .order_by(WearableMetric.metric_date.desc())
                .first()
            )
            if latest_real_metric is not None:
                end_date = latest_real_metric.metric_date
                start_date = end_date - timedelta(days=days - 1)
                start_utc = datetime.combine(start_date, time.min, tzinfo=tz).astimezone(timezone.utc)
                end_utc = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=tz).astimezone(timezone.utc)
                real_metrics = (
                    db.query(WearableMetric)
                    .filter(
                        WearableMetric.user_id == user.id,
                        WearableMetric.is_demo.is_(False),
                        WearableMetric.metric_date >= start_date,
                        WearableMetric.metric_date <= end_date,
                    )
                    .all()
                )
                real_activities = (
                    db.query(Activity)
                    .filter(
                        Activity.user_id == user.id,
                        Activity.is_demo.is_(False),
                        Activity.started_at >= start_utc,
                        Activity.started_at < end_utc,
                    )
                    .all()
                )
                real_checkins = (
                    db.query(MoodCheckin)
                    .filter(
                        MoodCheckin.user_id == user.id,
                        MoodCheckin.is_demo.is_(False),
                        MoodCheckin.checked_at >= start_utc,
                        MoodCheckin.checked_at < end_utc,
                    )
                    .all()
                )
                real_days = len({m.metric_date for m in real_metrics})
                has_real_any = bool(real_metrics or real_activities or real_checkins)
                shifted_to_latest_real = has_real_any

        use_demo = False
        if include_demo is True:
            use_demo = not has_real_any
        elif include_demo is None:
            use_demo = not has_real_any

        if use_demo:
            metrics = (
                db.query(WearableMetric)
                .filter(
                    WearableMetric.user_id == user.id,
                    WearableMetric.is_demo.is_(True),
                    WearableMetric.metric_date >= start_date,
                    WearableMetric.metric_date <= end_date,
                )
                .all()
            )
            activities = (
                db.query(Activity)
                .filter(
                    Activity.user_id == user.id,
                    Activity.is_demo.is_(True),
                    Activity.started_at >= start_utc,
                    Activity.started_at < end_utc,
                )
                .all()
            )
            checkins = (
                db.query(MoodCheckin)
                .filter(
                    MoodCheckin.user_id == user.id,
                    MoodCheckin.is_demo.is_(True),
                    MoodCheckin.checked_at >= start_utc,
                    MoodCheckin.checked_at < end_utc,
                )
                .all()
            )
            is_demo_data = bool(metrics or activities or checkins)
        else:
            metrics = real_metrics
            activities = real_activities
            checkins = real_checkins
            is_demo_data = False

    # 按日期聚合
    metric_by_day: dict[date, WearableMetric] = {}
    for m in sorted(metrics, key=lambda x: _as_utc(x.synced_at)):
        metric_by_day[m.metric_date] = m

    checkins_by_day: dict[date, list[MoodCheckin]] = defaultdict(list)
    for c in checkins:
        local_day = _as_utc(c.checked_at).astimezone(tz).date()
        checkins_by_day[local_day].append(c)

    activities_by_day: dict[date, list[Activity]] = defaultdict(list)
    for a in activities:
        local_day = _as_utc(a.started_at).astimezone(tz).date()
        activities_by_day[local_day].append(a)

    daily_series: list[DailyReportPoint] = []
    for offset in range(days):
        d = start_date + timedelta(days=offset)
        m = metric_by_day.get(d)
        day_checkins = checkins_by_day.get(d, [])
        day_acts = activities_by_day.get(d, [])

        sleep_hours = round(m.sleep_minutes / 60.0, 2) if (m and m.sleep_minutes is not None) else None
        mood_avg = _avg([c.mood_valence for c in day_checkins])
        energy_avg = _avg([c.energy_level for c in day_checkins])
        act_minutes = sum(a.duration_minutes or 0 for a in day_acts)

        daily_series.append(
            DailyReportPoint(
                date=d,
                sleep_hours=sleep_hours,
                sleep_score=m.sleep_score if m else None,
                stress_avg=m.stress_avg if m else None,
                resting_hr=m.resting_hr if m else None,
                steps=m.steps if m else None,
                body_battery_high=m.body_battery_high if m else None,
                mood_valence=mood_avg,
                energy_level=energy_avg,
                activity_minutes=act_minutes,
                activity_count=len(day_acts),
            )
        )

    # KPI 汇总
    sleep_vals = [p.sleep_hours for p in daily_series if p.sleep_hours is not None]
    stress_vals = [p.stress_avg for p in daily_series if p.stress_avg is not None]
    rhr_vals = [p.resting_hr for p in daily_series if p.resting_hr is not None]
    steps_vals = [p.steps for p in daily_series if p.steps is not None]
    mood_vals = [c.mood_valence for c in checkins]
    energy_vals = [c.energy_level for c in checkins]

    interest_try_count = (
        db.query(ActionRecord)
        .filter(
            ActionRecord.user_id == user.id,
            ActionRecord.interest_id.is_not(None),
            ActionRecord.completed_at.is_not(None),
            ActionRecord.completed_at >= start_utc,
            ActionRecord.completed_at < end_utc,
        )
        .count()
    )

    overall_mood = _avg(mood_vals)
    summary = ReportSummaryKPIs(
        avg_sleep_hours=_avg(sleep_vals),
        avg_stress=_avg(stress_vals),
        avg_resting_hr=_avg(rhr_vals),
        avg_steps=int(round(sum(steps_vals) / len(steps_vals))) if steps_vals else None,
        avg_mood=overall_mood,
        avg_energy=_avg(energy_vals),
        total_activity_minutes=sum(a.duration_minutes or 0 for a in activities),
        activity_count=len(activities),
        checkin_count=len(checkins),
        interest_try_count=interest_try_count,
    )

    # 活动关联分析：对比有某类活动的日期当日心情/精力/压力与整体均值
    grouped_acts: dict[str, list[Activity]] = defaultdict(list)
    for a in activities:
        grouped_acts[a.activity_type].append(a)

    correlations: list[ActivityCorrelationItem] = []
    for act_type, items in sorted(grouped_acts.items(), key=lambda kv: len(kv[1]), reverse=True):
        act_days = {_as_utc(a.started_at).astimezone(tz).date() for a in items}
        same_day_moods = [c.mood_valence for d in act_days for c in checkins_by_day.get(d, [])]
        same_day_energies = [c.energy_level for d in act_days for c in checkins_by_day.get(d, [])]
        same_day_stress = [
            metric_by_day[d].stress_avg
            for d in act_days
            if d in metric_by_day and metric_by_day[d].stress_avg is not None
        ]
        avg_m = _avg(same_day_moods)
        avg_e = _avg(same_day_energies)
        avg_s = _avg(same_day_stress)
        mood_delta = (
            round(avg_m - overall_mood, 2)
            if (avg_m is not None and overall_mood is not None)
            else None
        )

        label = ACTIVITY_TYPE_LABELS.get(act_type, act_type)
        sample_days = len(act_days)
        confidence = "high" if sample_days >= 7 else ("medium" if sample_days >= 3 else "low")
        sample_caveat = (
            f"（仅 {sample_days} 天样本，置信度偏低，仅供初步观察）"
            if sample_days < 3
            else f"（基于 {sample_days} 天样本，非因果结论）"
        )
        if mood_delta is not None and mood_delta >= 0.3:
            insight = f"有「{label}」的日子里，当日心情均值高出整体 {mood_delta:+.2f} 分{sample_caveat}。"
        elif mood_delta is not None and mood_delta <= -0.3:
            insight = f"有「{label}」的日子里，当日心情略低于整体（{mood_delta:+.2f} 分），可能处于高压或负荷日{sample_caveat}。"
        elif avg_m is not None:
            insight = f"有「{label}」的日子里，当日心情均值 {avg_m}/5，与近期整体水平接近{sample_caveat}。"
        else:
            insight = f"近期记录了 {len(items)} 次「{label}」（{sample_days} 天），补充同日主观打卡后可观察更清晰的情绪关联。"

        correlations.append(
            ActivityCorrelationItem(
                activity_type=act_type,
                count=len(items),
                sample_days=sample_days,
                confidence=confidence,
                total_minutes=sum(a.duration_minutes or 0 for a in items),
                avg_mood=avg_m,
                avg_energy=avg_e,
                avg_stress=avg_s,
                mood_delta=mood_delta,
                insight=insight,
            )
        )

    # 兴趣亲和度排行
    interests = (
        db.query(Interest)
        .filter(Interest.user_id == user.id, Interest.status != "archived")
        .order_by(Interest.affinity_score.desc(), Interest.try_count.desc())
        .limit(6)
        .all()
    )
    interest_highlights = [
        InterestHighlightItem(
            id=i.id,
            name=i.name,
            category=i.category,
            affinity_score=i.affinity_score,
            try_count=i.try_count,
            avg_pleasure=i.avg_pleasure,
            avg_engagement=i.avg_engagement,
        )
        for i in interests
    ]

    # 关键洞察（保持克制、非诊断）
    key_findings: list[str] = []
    if summary.avg_sleep_hours is not None:
        if summary.avg_sleep_hours < 6.5:
            key_findings.append(f"近 {days} 天平均睡眠 {summary.avg_sleep_hours} 小时，偏少，可优先留意作息恢复。")
        else:
            key_findings.append(f"近 {days} 天平均睡眠 {summary.avg_sleep_hours} 小时，整体作息相对稳定。")
    if summary.avg_stress is not None:
        key_findings.append(f"穿戴设备记录的平均压力值为 {summary.avg_stress}，建议结合主观打卡一起观察。")
    if correlations and correlations[0].mood_delta is not None and correlations[0].mood_delta > 0:
        top_corr = max(
            (c for c in correlations if c.mood_delta is not None),
            key=lambda c: c.mood_delta,
        )
        key_findings.append(top_corr.insight)
    if interest_highlights:
        top_i = interest_highlights[0]
        key_findings.append(
            f"当前兴趣亲和度最高的是「{top_i.name}」（{round(top_i.affinity_score * 100)}%），已记录 {top_i.try_count} 次体验。"
        )
    if not key_findings:
        key_findings.append("当前统计窗口内样本较少，导入 Garmin 数据或记录几次主观打卡与兴趣体验后，将自动生成趋势洞察。")

    if prefer_demo_active and live_real_checkins_merged:
        data_notice = "当前展示演示剧本趋势（is_demo=True，不混入真实个人基线），已同步展示你刚提交的实时互动打卡；仅供参考，不构成医疗诊断。"
    elif prefer_demo_active:
        data_notice = "当前展示演示剧本趋势（is_demo=True，不混入真实个人基线），切换至「仅看真实记录」可查看真实数据。"
    elif is_demo_data:
        data_notice = "当前报告展示的是体验演示数据（is_demo=True），导入真实 Garmin 数据或手动打卡后将自动切换为真实报告。"
    elif has_real_any and shifted_to_latest_real:
        data_notice = f"近期暂无新同步记录，已自动定位至最近有真实数据的 {days} 天窗口（{start_date} ~ {end_date}，含 {real_days} 天穿戴指标、{len(activities)} 次活动）；仅供参考，不构成医疗诊断。"
    elif has_real_any:
        data_notice = f"基于你近 {days} 天的真实记录生成（含 {real_days} 天穿戴指标、{len(checkins)} 次主观打卡、{len(activities)} 次活动）；仅供参考，不构成医疗诊断。"
    else:
        data_notice = "当前暂无可用记录，可前往「设置与数据」导入 Garmin 数据或加载演示数据。"

    # 陪伴参与度与试用验证指标（真实记录统计）
    window_recs = (
        db.query(Recommendation)
        .filter(
            Recommendation.user_id == user.id,
            Recommendation.created_at >= start_utc,
            Recommendation.created_at < end_utc,
        )
        .all()
    )
    window_feedbacks = (
        db.query(Feedback)
        .filter(
            Feedback.user_id == user.id,
            Feedback.created_at >= start_utc,
            Feedback.created_at < end_utc,
        )
        .all()
    )
    window_completed_actions = (
        db.query(ActionRecord)
        .filter(
            ActionRecord.user_id == user.id,
            ActionRecord.status == "completed",
            ActionRecord.completed_at.is_not(None),
            ActionRecord.completed_at >= start_utc,
            ActionRecord.completed_at < end_utc,
        )
        .count()
    )
    acc_cnt = sum(1 for r in window_recs if r.status == "accepted")
    mod_cnt = sum(1 for r in window_recs if r.status == "modified")
    rej_cnt = sum(1 for r in window_recs if r.status == "rejected")
    decided_cnt = acc_cnt + mod_cnt + rej_cnt
    adopted_cnt = acc_cnt + mod_cnt
    rec_fb_cnt = sum(1 for f in window_feedbacks if f.recommendation_id is not None)

    engagement_metrics = EvaluationMetricsSummary(
        recommendations_total=len(window_recs),
        accepted_count=acc_cnt,
        modified_count=mod_cnt,
        rejected_count=rej_cnt,
        acceptance_rate_pct=round((adopted_cnt / decided_cnt) * 100, 1) if decided_cnt > 0 else None,
        feedback_count=len(window_feedbacks),
        feedback_completion_rate_pct=round((rec_fb_cnt / adopted_cnt) * 100, 1) if adopted_cnt > 0 else None,
        avg_feedback_pleasure=_avg([f.pleasure_score for f in window_feedbacks]),
        avg_feedback_engagement=_avg([f.engagement_score for f in window_feedbacks]),
        actions_completed_count=window_completed_actions,
    )

    return WeeklyReportResponse(
        days=days,
        start_date=start_date,
        end_date=end_date,
        is_demo_data=is_demo_data,
        real_days=real_days,
        data_notice=data_notice,
        summary=summary,
        daily_series=daily_series,
        activity_correlations=correlations,
        interest_highlights=interest_highlights,
        key_findings=key_findings,
        engagement_metrics=engagement_metrics,
    )
