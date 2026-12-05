from datetime import date, datetime, time, timedelta, timezone
import json
import logging
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
import pandas as pd
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.config import settings
from app.models.coaching import Feedback, Recommendation
from app.models.health import Activity, MoodCheckin, WearableMetric
from app.models.user import User, UserPreference
from app.schemas.coaching import (
    FeedbackCreateRequest,
    GeneratedInsight,
    RecommendationDecisionRequest,
    SuggestionItem,
)
from app.services.user_service import get_or_create_preferences

logger = logging.getLogger(__name__)
ALLOWED_CATEGORIES = {"rest", "movement", "study_break", "social", "self_checkin", "creative"}
MEDICAL_CLAIMS = re.compile(
    r"诊断|患有|疾病|抑郁症|焦虑症|治疗|medical diagnosis|depression|anxiety disorder",
    re.IGNORECASE,
)


def _local_tz(user: User):
    try:
        return ZoneInfo(user.timezone)
    except (ZoneInfoNotFoundError, TypeError):
        return timezone.utc


def _utc_bounds(day: date, tz) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min, tzinfo=tz).astimezone(timezone.utc)
    end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=tz).astimezone(timezone.utc)
    return start, end


def _in_quiet_hours(now: datetime, quiet_hours: dict, tz) -> bool:
    try:
        start = time.fromisoformat(quiet_hours["start"])
        end = time.fromisoformat(quiet_hours["end"])
    except (KeyError, TypeError, ValueError):
        return False
    current = now.astimezone(tz).time().replace(tzinfo=None)
    if start == end:
        return True
    if start < end:
        return start <= current < end
    return current >= start or current < end


def _mean(values) -> float | None:
    series = pd.to_numeric(pd.Series(values), errors="coerce").dropna()
    return round(float(series.mean()), 1) if not series.empty else None


def _build_context(db: Session, user: User, target: date) -> dict:
    start = target - timedelta(days=13)
    metrics = (
        db.query(WearableMetric)
        .filter(
            WearableMetric.user_id == user.id,
            WearableMetric.is_demo.is_(False),
            WearableMetric.metric_date >= start,
            WearableMetric.metric_date <= target,
        )
        .all()
    )
    df = pd.DataFrame(
        [
            {
                "metric_date": row.metric_date,
                "sleep_minutes": row.sleep_minutes,
                "resting_hr": row.resting_hr,
                "steps": row.steps,
                "body_battery_high": row.body_battery_high,
                "stress_avg": row.stress_avg,
            }
            for row in metrics
        ]
    )
    if not df.empty:
        recent = df[df["metric_date"] >= target - timedelta(days=6)]
        previous = df[
            (df["metric_date"] >= target - timedelta(days=13))
            & (df["metric_date"] < target - timedelta(days=6))
        ]
    else:
        recent = previous = df

    trends = {}
    for field in ("sleep_minutes", "resting_hr", "steps", "body_battery_high", "stress_avg"):
        recent_mean = _mean(recent[field].tolist()) if not recent.empty else None
        previous_mean = _mean(previous[field].tolist()) if not previous.empty else None
        trends[field] = {
            "recent_7d_mean": recent_mean,
            "previous_7d_mean": previous_mean,
            "change": round(recent_mean - previous_mean, 1)
            if recent_mean is not None and previous_mean is not None
            else None,
        }

    activity_start, activity_end = _utc_bounds(target - timedelta(days=6), _local_tz(user))
    _, activity_end = _utc_bounds(target, _local_tz(user))
    activities = (
        db.query(Activity)
        .filter(
            Activity.user_id == user.id,
            Activity.is_demo.is_(False),
            Activity.started_at >= activity_start,
            Activity.started_at < activity_end,
        )
        .all()
    )
    checkin_start, checkin_end = _utc_bounds(target - timedelta(days=6), _local_tz(user))
    _, checkin_end = _utc_bounds(target, _local_tz(user))
    checkins = (
        db.query(MoodCheckin)
        .filter(
            MoodCheckin.user_id == user.id,
            MoodCheckin.is_demo.is_(False),
            MoodCheckin.checked_at >= checkin_start,
            MoodCheckin.checked_at < checkin_end,
        )
        .all()
    )

    # This projection deliberately excludes names, IDs, notes, tags, raw payloads,
    # file paths, timestamps, and all secret configuration.
    baseline_ready = int(df["metric_date"].nunique()) >= settings.min_baseline_valid_days if not df.empty else False
    if not baseline_ready:
        for trend in trends.values():
            trend["recent_7d_mean"] = None
            trend["previous_7d_mean"] = None
            trend["change"] = None

    return {
        "window_days": 14,
        "real_wearable_days": int(df["metric_date"].nunique()) if not df.empty else 0,
        "baseline_ready": baseline_ready,
        "trends": trends,
        "activity_minutes_7d": sum(a.duration_minutes or 0 for a in activities),
        "activity_count_7d": len(activities),
        "self_report_7d": {
            "checkin_count": len(checkins),
            "avg_energy": _mean([c.energy_level for c in checkins]),
            "avg_mood": _mean([c.mood_valence for c in checkins]),
            "avg_stress_feeling": _mean([c.stress_feeling for c in checkins]),
        },
    }


def _rule_insight(context: dict, preference: UserPreference) -> GeneratedInsight:
    report = context["self_report_7d"]
    evidence: list[str] = []
    observations: list[str] = []
    if report["checkin_count"]:
        observations.append(
            f"近 7 天你记录了 {report['checkin_count']} 次主观打卡，"
            f"平均精力 {report['avg_energy']}/5、心情 {report['avg_mood']}/5。"
        )
        evidence.append(f"主观打卡 {report['checkin_count']} 次；精力均值 {report['avg_energy']}/5")
    else:
        observations.append("近 7 天没有主观打卡，因此无法判断你自己的精力和心情变化。")

    trends = context["trends"]
    sleep_change = trends["sleep_minutes"]["change"]
    if sleep_change is not None:
        observations.append(f"近 7 日平均睡眠时长较前 7 日变化 {sleep_change:+.1f} 分钟。")
        evidence.append(f"睡眠均值变化 {sleep_change:+.1f} 分钟（近期 {trends['sleep_minutes']['recent_7d_mean']} 分钟）")
    hr_change = trends["resting_hr"]["change"]
    if hr_change is not None:
        observations.append(f"近 7 日静息心率均值较前 7 日变化 {hr_change:+.1f} bpm。")
        evidence.append(f"静息心率均值变化 {hr_change:+.1f} bpm")

    uncertainty = (
        "记录可能不完整，设备指标只描述身体测量，不能据此推断情绪或作医学判断；"
        "你的主观感受优先。"
    )
    if not context["baseline_ready"]:
        uncertainty = "真实穿戴数据不足以建立稳定个人基线；暂不对身体指标作趋势推断或医学判断。你的主观感受优先。"
        evidence = [item for item in evidence if not item.startswith(("睡眠均值", "静息心率均值"))]
        observations = [item for item in observations if not item.startswith(("近 7 日平均睡眠", "近 7 日静息心率"))]

    muted = set(preference.muted_categories or [])
    durations = preference.preferred_durations or [10, 20, 30]
    duration = min(max(int(durations[0]), 5), 120)
    candidates = []
    if report["avg_energy"] is not None and report["avg_energy"] < 3:
        candidates.append(SuggestionItem(
            title="给自己安排一段轻松休息",
            category="rest",
            duration_minutes=duration,
            rationale="你最近的主观打卡显示精力偏低，可以先选择低负担的休息。",
        ))
    if report["avg_mood"] is not None and report["avg_mood"] < 3:
        candidates.append(SuggestionItem(
            title="短暂离开当前任务，走动一下",
            category="movement",
            duration_minutes=duration,
            rationale="用轻量活动给自己一个转换节奏的机会，是否有帮助由你来判断。",
        ))
    candidates.append(SuggestionItem(
        title="记录一次此刻的精力与感受",
        category="self_checkin",
        duration_minutes=5,
        rationale="主观记录能补足目前缺少的信息，不需要根据穿戴指标猜测情绪。",
    ))
    candidates = [item for item in candidates if item.category not in muted][:3]
    if not candidates:
        observations.append("你屏蔽了当前可用建议类别，本次不生成行动建议。")

    return GeneratedInsight(
        observation=" ".join(observations),
        evidence=evidence,
        uncertainty=uncertainty,
        suggestions=candidates,
    )


def _call_llm(context: dict, preference: UserPreference) -> GeneratedInsight:
    allowed_categories = sorted(ALLOWED_CATEGORIES - set(preference.muted_categories or []))
    durations = [int(v) for v in (preference.preferred_durations or [10, 20, 30]) if 5 <= int(v) <= 120]
    if not allowed_categories or not durations:
        raise ValueError("No permitted suggestion options")
    user_payload = {
        "structured_context": context,
        "allowed_categories": allowed_categories,
        "preferred_durations_minutes": durations,
        "communication_style": preference.companion_style,
    }
    prompt = (
        "根据给出的脱敏结构化统计，返回 JSON 对象，字段为 observation、evidence、uncertainty、suggestions。"
        "suggestions 每项包含 title、category、duration_minutes、rationale。"
        "只能使用允许的 category 和 duration。把用户自我报告与穿戴测量清楚区分；"
        "心率、睡眠、压力、Body Battery 不能直接推断情绪，不得诊断或治疗，不要夸大因果。"
        "数据不足时明确说无法判断，并给出低风险、可拒绝的小建议。不要输出身份信息。"
    )
    response = httpx.post(
        settings.llm_base_url.rstrip("/") + "/chat/completions",
        headers={"Authorization": f"Bearer {settings.llm_api_key}"},
        json={
            "model": settings.llm_model,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
            ],
        },
        timeout=settings.llm_timeout_seconds,
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    generated = GeneratedInsight.model_validate_json(content)
    if any(item.category not in allowed_categories or item.duration_minutes not in durations for item in generated.suggestions):
        raise ValueError("LLM output violates user preferences")
    all_text = " ".join(
        [generated.observation, generated.uncertainty, *generated.evidence]
        + [f"{s.title} {s.rationale}" for s in generated.suggestions]
    )
    if MEDICAL_CLAIMS.search(all_text):
        raise ValueError("LLM output contains a medical claim")
    return generated


def generate_recommendation(db: Session, user: User) -> Recommendation:
    preference = get_or_create_preferences(db, user.id)
    local_tz = _local_tz(user)
    now = datetime.now(timezone.utc)
    today = now.astimezone(local_tz).date()
    context = _build_context(db, user, today)
    quiet = _in_quiet_hours(now, preference.quiet_hours or {}, local_tz)

    insight = _rule_insight(context, preference)
    used_fallback = True
    reason = "规则引擎生成；没有把穿戴指标解释为情绪或医学结论。"
    if quiet:
        insight.suggestions = []
        reason = "当前处于用户设置的静默时段；不调用外部模型，也不推送建议。"
    elif preference.allow_ai_analysis and settings.llm_api_key:
        try:
            insight = _call_llm(context, preference)
            used_fallback = False
            reason = "基于脱敏结构化统计生成；未向模型发送用户身份、原始记录、备注或原始设备载荷。"
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            logger.warning("Coaching model request fell back to rules (%s)", type(exc).__name__)
            reason = "外部模型暂不可用或输出未通过校验，已使用本地规则建议。"
    elif not preference.allow_ai_analysis:
        reason = "用户关闭了 AI 分析；仅使用本地规则生成建议。"
    elif not settings.llm_api_key:
        reason = "未配置 LLM API Key；仅使用本地规则生成建议。"

    record = Recommendation(
        user_id=user.id,
        context_snapshot=context,
        observation=insight.observation,
        evidence=[item for item in insight.evidence],
        uncertainty=insight.uncertainty,
        suggestions=[item.model_dump() for item in insight.suggestions],
        reason=reason,
        status="pending",
        is_fallback=used_fallback,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def list_recommendations(db: Session, user_id: str, limit: int) -> list[Recommendation]:
    return (
        db.query(Recommendation)
        .filter(Recommendation.user_id == user_id)
        .order_by(Recommendation.created_at.desc())
        .limit(limit)
        .all()
    )


def decide_recommendation(
    db: Session,
    user_id: str,
    recommendation_id: str,
    payload: RecommendationDecisionRequest,
) -> Recommendation:
    record = (
        db.query(Recommendation)
        .filter(Recommendation.id == recommendation_id, Recommendation.user_id == user_id)
        .first()
    )
    if record is None:
        raise HTTPException(status_code=404, detail="建议不存在或无权访问")
    if record.status != "pending":
        raise HTTPException(status_code=409, detail="该建议已处理")

    suggestions = record.suggestions or []
    selected = None
    if payload.decision in {"accepted", "modified"}:
        if payload.suggestion_index is None or payload.suggestion_index >= len(suggestions):
            raise HTTPException(status_code=422, detail="所选建议不存在")
        selected = dict(suggestions[payload.suggestion_index])
    if payload.decision == "modified" and selected is not None:
        if payload.modified_title:
            selected["title"] = payload.modified_title
        if payload.modified_duration_minutes is not None:
            selected["duration_minutes"] = payload.modified_duration_minutes
        record.user_modified_data = selected
    elif payload.decision == "accepted":
        record.user_modified_data = selected
    else:
        record.reject_reason = payload.reject_reason
    record.status = payload.decision
    db.commit()
    db.refresh(record)
    return record


def record_feedback(
    db: Session, user_id: str, payload: FeedbackCreateRequest
) -> Feedback:
    recommendation = (
        db.query(Recommendation)
        .filter(
            Recommendation.id == payload.recommendation_id,
            Recommendation.user_id == user_id,
        )
        .first()
    )
    if recommendation is None:
        raise HTTPException(status_code=404, detail="建议不存在或无权访问")
    if recommendation.status not in {"accepted", "modified"}:
        raise HTTPException(status_code=409, detail="请先接受或修改建议，再提交行动反馈")
    feedback = Feedback(
        user_id=user_id,
        recommendation_id=recommendation.id,
        pleasure_score=payload.pleasure_score,
        engagement_score=payload.engagement_score,
        recovery_effect=payload.recovery_effect,
        would_repeat=payload.would_repeat,
        comment=payload.comment,
    )
    db.add(feedback)
    db.commit()
    db.refresh(feedback)
    return feedback


def list_feedback(db: Session, user_id: str, limit: int) -> list[Feedback]:
    return (
        db.query(Feedback)
        .filter(Feedback.user_id == user_id)
        .order_by(Feedback.created_at.desc())
        .limit(limit)
        .all()
    )
