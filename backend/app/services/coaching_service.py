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
from app.models.coaching import ActionRecord, Feedback, Interest, Recommendation
from app.models.health import Activity, MoodCheckin, WearableMetric
from app.models.user import User, UserPreference
from app.schemas.coaching import (
    CompanionChatRequest,
    CompanionChatResponse,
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

    # 聚合近 30 天脱敏历史反馈、建议接受/拒绝记录、行动完成率与兴趣画像（不含身份、ID、原始备注）
    history_since = datetime.now(timezone.utc) - timedelta(days=30)
    past_recs = (
        db.query(Recommendation)
        .filter(
            Recommendation.user_id == user.id,
            Recommendation.created_at >= history_since,
        )
        .all()
    )
    past_feedbacks = (
        db.query(Feedback)
        .filter(
            Feedback.user_id == user.id,
            Feedback.created_at >= history_since,
        )
        .all()
    )
    past_actions = (
        db.query(ActionRecord)
        .filter(
            ActionRecord.user_id == user.id,
        )
        .all()
    )
    active_interests = (
        db.query(Interest)
        .filter(Interest.user_id == user.id, Interest.status == "active")
        .order_by(Interest.affinity_score.desc(), Interest.try_count.desc())
        .limit(5)
        .all()
    )

    rec_by_id = {r.id: r for r in past_recs}
    category_stats: dict[str, dict] = {}

    def _cat_bucket(cat: str) -> dict:
        if cat not in category_stats:
            category_stats[cat] = {
                "accepted": 0,
                "rejected": 0,
                "pleasures": [],
                "engagements": [],
                "helped": 0,
                "worse": 0,
                "repeat_yes": 0,
                "repeat_no": 0,
            }
        return category_stats[cat]

    accepted_total = 0
    modified_total = 0
    rejected_total = 0
    for rec in past_recs:
        if rec.status == "accepted":
            accepted_total += 1
            cat = (rec.user_modified_data or {}).get("category")
            if cat:
                _cat_bucket(cat)["accepted"] += 1
        elif rec.status == "modified":
            modified_total += 1
            cat = (rec.user_modified_data or {}).get("category")
            if cat:
                _cat_bucket(cat)["accepted"] += 1
        elif rec.status == "rejected":
            rejected_total += 1
            for s in rec.suggestions or []:
                cat = s.get("category")
                if cat:
                    _cat_bucket(cat)["rejected"] += 1

    action_by_id = {a.id: a for a in past_actions}
    for fb in past_feedbacks:
        cat = None
        if fb.recommendation_id and fb.recommendation_id in rec_by_id:
            rec_obj = rec_by_id[fb.recommendation_id]
            cat = (rec_obj.user_modified_data or {}).get("category")
        elif fb.action_record_id and fb.action_record_id in action_by_id:
            raw_cat = action_by_id[fb.action_record_id].category
            cat = INTEREST_TO_SUGGESTION_CAT.get(raw_cat, raw_cat)
        if not cat:
            continue
        bucket = _cat_bucket(cat)
        bucket["pleasures"].append(fb.pleasure_score)
        bucket["engagements"].append(fb.engagement_score)
        if fb.recovery_effect in {"helped", "recharged"}:
            bucket["helped"] += 1
        elif fb.recovery_effect in {"worse", "drained"}:
            bucket["worse"] += 1
        if fb.would_repeat:
            bucket["repeat_yes"] += 1
        else:
            bucket["repeat_no"] += 1

    summarized_cat_stats = {}
    avoid_categories: list[str] = []
    preferred_categories: list[str] = []
    for cat, b in category_stats.items():
        avg_p = _mean(b["pleasures"])
        avg_e = _mean(b["engagements"])
        summarized_cat_stats[cat] = {
            "accepted": b["accepted"],
            "rejected": b["rejected"],
            "avg_pleasure": avg_p,
            "avg_engagement": avg_e,
            "helped_count": b["helped"],
            "worse_count": b["worse"],
            "repeat_yes": b["repeat_yes"],
            "repeat_no": b["repeat_no"],
        }
        if (b["rejected"] >= 2 and b["accepted"] == 0) or (
            avg_p is not None and avg_p <= 2.0
        ) or (b["worse"] >= 2 and b["helped"] == 0):
            avoid_categories.append(cat)
        elif (avg_p is not None and avg_p >= 4.0) or (b["helped"] >= 1 and b["worse"] == 0):
            preferred_categories.append(cat)

    completed_actions = sum(1 for a in past_actions if a.status == "completed")
    total_actions = len(past_actions)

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
        "learning_profile": {
            "decisions_30d": {
                "accepted": accepted_total,
                "modified": modified_total,
                "rejected": rejected_total,
            },
            "actions_completed": completed_actions,
            "actions_total": total_actions,
            "feedback_count_30d": len(past_feedbacks),
            "preferred_categories": sorted(set(preferred_categories)),
            "deprioritized_categories": sorted(set(avoid_categories)),
            "category_feedback": summarized_cat_stats,
            "interest_preferences": [
                {
                    "title": i.name,
                    "category": INTEREST_TO_SUGGESTION_CAT.get(i.category, "creative"),
                    "affinity_score": round(float(i.affinity_score), 2),
                    "try_count": i.try_count,
                    "avg_pleasure": i.avg_pleasure,
                    "avg_engagement": i.avg_engagement,
                }
                for i in active_interests
            ],
        },
    }


INTEREST_TO_SUGGESTION_CAT = {
    "movement": "movement",
    "creative": "creative",
    "mindfulness": "rest",
    "social": "social",
    "learning": "study_break",
    "outdoors": "movement",
    "other": "creative",
}


def _rule_insight(
    context: dict,
    preference: UserPreference,
    top_interests: list[Interest] | None = None,
    available_minutes: int | None = None,
) -> GeneratedInsight:
    report = context["self_report_7d"]
    learning = context.get("learning_profile") or {}
    deprioritized = set(learning.get("deprioritized_categories") or [])
    preferred_cats = set(learning.get("preferred_categories") or [])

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
    sleep_recent = trends["sleep_minutes"]["recent_7d_mean"]
    bb_recent = trends["body_battery_high"]["recent_7d_mean"]
    if sleep_change is not None:
        observations.append(f"近 7 日平均睡眠时长较前 7 日变化 {sleep_change:+.1f} 分钟。")
        evidence.append(f"睡眠均值变化 {sleep_change:+.1f} 分钟（近期 {sleep_recent} 分钟）")
    elif sleep_recent is not None:
        evidence.append(f"近 7 日平均睡眠 {round(sleep_recent / 60.0, 1)} 小时")
    if bb_recent is not None:
        evidence.append(f"近 7 日 Body Battery 高位均值 {bb_recent}")
    hr_change = trends["resting_hr"]["change"]
    if hr_change is not None:
        observations.append(f"近 7 日静息心率均值较前 7 日变化 {hr_change:+.1f} bpm。")
        evidence.append(f"静息心率均值变化 {hr_change:+.1f} bpm")

    if learning.get("feedback_count_30d"):
        evidence.append(
            f"已结合近 30 天 {learning['feedback_count_30d']} 条行动反馈"
            f"（完成 {learning.get('actions_completed', 0)} 次行动）调整推荐优先级"
        )
    if deprioritized:
        evidence.append(f"根据历史拒绝或低愉悦反馈，已降低 {', '.join(sorted(deprioritized))} 类建议优先级")

    uncertainty = (
        "记录可能不完整，设备指标只描述身体测量，不能据此推断情绪或作医学判断；"
        "你的主观感受优先。"
    )
    if not context["baseline_ready"]:
        uncertainty = "真实穿戴数据不足以建立稳定个人基线；暂不对身体指标作趋势推断或医学判断。你的主观感受优先。"
        evidence = [item for item in evidence if not item.startswith(("睡眠均值", "近 7 日平均睡眠", "近 7 日 Body Battery", "静息心率均值"))]
        observations = [item for item in observations if not item.startswith(("近 7 日平均睡眠", "近 7 日静息心率"))]

    muted = set(preference.muted_categories or [])
    durations = [int(v) for v in (preference.preferred_durations or [10, 20, 30]) if 5 <= int(v) <= 120]
    if available_minutes is not None:
        fitting = [d for d in durations if d <= available_minutes]
        duration = max(fitting) if fitting else min(max(int(available_minutes), 5), 120)
    else:
        duration = min(max(int(durations[0]) if durations else 10, 5), 120)

    candidates: list[SuggestionItem] = []
    if (report["avg_energy"] is not None and report["avg_energy"] < 3) or (
        context["baseline_ready"] and sleep_recent is not None and sleep_recent < 390
    ):
        candidates.append(SuggestionItem(
            title="给自己安排一段轻松休息",
            category="rest",
            duration_minutes=duration,
            rationale="近期精力偏低或睡眠偏少，可以先选择低负担的恢复安排。",
        ))
    if report["avg_mood"] is not None and report["avg_mood"] < 3:
        candidates.append(SuggestionItem(
            title="短暂离开当前任务，走动一下",
            category="movement",
            duration_minutes=duration,
            rationale="用轻量活动给自己一个转换节奏的机会，是否有帮助由你来判断。",
        ))
    if top_interests:
        for interest in top_interests:
            if interest.try_count > 0 or interest.affinity_score >= 0.55:
                mapped_cat = INTEREST_TO_SUGGESTION_CAT.get(interest.category, "creative")
                if mapped_cat not in muted and mapped_cat not in deprioritized:
                    pct = round(interest.affinity_score * 100)
                    candidates.append(
                        SuggestionItem(
                            title=f"安排一段「{interest.name}」小体验",
                            category=mapped_cat,
                            duration_minutes=duration,
                            rationale=(
                                f"结合你的兴趣探索记录，「{interest.name}」当前亲和度为 {pct}%"
                                + (
                                    f"（平均快乐感 {interest.avg_pleasure}/5），适合用来切换节奏。"
                                    if interest.avg_pleasure is not None
                                    else "，适合用来低门槛转换状态。"
                                )
                            ),
                        )
                    )
                    evidence.append(f"兴趣亲和度参考：「{interest.name}」{pct}%（已体验 {interest.try_count} 次）")
                    break

    # 若存在历史正向反馈偏好类别且尚未入选，补充一条对应建议
    fallback_by_cat = {
        "study_break": ("做一次学习间歇，离开屏幕远眺拉伸", "历史反馈显示学习间歇对你较有帮助，适合当前节奏。"),
        "social": ("和信任的朋友聊几句或一起散步", "历史反馈显示轻度社交给你带来了不错的愉悦与恢复感。"),
        "creative": ("花一点时间做一件轻松的小创作或记录", "历史反馈显示创作类活动更能带来投入感。"),
        "movement": ("去校园慢走或做轻量拉伸", "历史反馈显示轻量活动有助于你转换状态。"),
        "rest": ("闭眼深呼吸或听两首轻音乐放空", "历史反馈显示短时休息对你恢复效果较好。"),
    }
    existing_cats = {c.category for c in candidates}
    for pref_cat in sorted(preferred_cats):
        if pref_cat not in muted and pref_cat not in deprioritized and pref_cat not in existing_cats and pref_cat in fallback_by_cat:
            title, rationale = fallback_by_cat[pref_cat]
            candidates.append(SuggestionItem(title=title, category=pref_cat, duration_minutes=duration, rationale=rationale))
            existing_cats.add(pref_cat)

    candidates.append(SuggestionItem(
        title="记录一次此刻的精力与感受",
        category="self_checkin",
        duration_minutes=min(5, duration) if available_minutes is not None else 5,
        rationale="主观记录能补足目前缺少的信息，不需要根据穿戴指标猜测情绪。",
    ))

    # 过滤屏蔽类别，并把历史反馈不佳的类别排到最后（若仍有其他候选项则剔除）
    allowed_candidates = [item for item in candidates if item.category not in muted]
    non_deprioritized = [item for item in allowed_candidates if item.category not in deprioritized]
    ranked = non_deprioritized if non_deprioritized else allowed_candidates
    # 历史高评价类别优先靠前
    ranked.sort(key=lambda item: (0 if item.category in preferred_cats else 1))
    candidates = ranked[:3]
    if not candidates:
        observations.append("你屏蔽了当前可用建议类别，本次不生成行动建议。")

    return GeneratedInsight(
        observation=" ".join(observations),
        evidence=evidence,
        uncertainty=uncertainty,
        suggestions=candidates,
    )


def _call_llm(
    context: dict,
    preference: UserPreference,
    available_minutes: int | None = None,
) -> GeneratedInsight:
    allowed_categories = sorted(ALLOWED_CATEGORIES - set(preference.muted_categories or []))
    durations = [int(v) for v in (preference.preferred_durations or [10, 20, 30]) if 5 <= int(v) <= 120]
    if available_minutes is not None:
        fitting = [d for d in durations if d <= available_minutes]
        durations = fitting or [min(max(int(available_minutes), 5), 120)]
    if not allowed_categories or not durations:
        raise ValueError("No permitted suggestion options")
    user_payload = {
        "structured_context": context,
        "allowed_categories": allowed_categories,
        "preferred_durations_minutes": durations,
        "available_minutes": available_minutes,
        "communication_style": preference.companion_style,
    }
    prompt = (
        "根据给出的脱敏结构化统计，返回 JSON 对象，结构严格如下："
        '{"observation": 字符串, "evidence": [字符串, ...], "uncertainty": 字符串, '
        '"suggestions": [{"title": 字符串, "category": 字符串, "duration_minutes": 整数, "rationale": 字符串}]}。'
        "evidence 必须是数组，每条一句话，最多 5 条。"
        "所有文字使用面向大学生的自然中文，不要出现 checkin_count、avg_energy、baseline_ready 等字段名或代码写法。"
        "rationale 每条不超过 60 字。"
        "必须参考 learning_profile：避免推荐 deprioritized_categories 中的类别，优先结合 preferred_categories 和高亲和度 interest_preferences。"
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


def generate_recommendation(
    db: Session,
    user: User,
    available_minutes: int | None = None,
) -> Recommendation:
    preference = get_or_create_preferences(db, user.id)
    local_tz = _local_tz(user)
    now = datetime.now(timezone.utc)
    today = now.astimezone(local_tz).date()
    context = _build_context(db, user, today)
    quiet = _in_quiet_hours(now, preference.quiet_hours or {}, local_tz)

    top_interests = (
        db.query(Interest)
        .filter(Interest.user_id == user.id, Interest.status == "active")
        .order_by(Interest.affinity_score.desc(), Interest.try_count.desc())
        .limit(3)
        .all()
    )
    insight = _rule_insight(
        context,
        preference,
        top_interests=top_interests,
        available_minutes=available_minutes,
    )
    used_fallback = True
    reason = "规则引擎生成；已结合近期状态、偏好与历史反馈，不作情绪猜测或医学结论。"
    if quiet:
        insight.suggestions = []
        reason = "当前处于用户设置的静默时段；不调用外部模型，也不推送建议。"
    elif preference.allow_ai_analysis and settings.llm_api_key:
        try:
            insight = _call_llm(context, preference, available_minutes=available_minutes)
            used_fallback = False
            reason = "基于脱敏结构化统计与历史反馈画像生成；未向模型发送用户身份、原始记录、备注或原始设备载荷。"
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

    # 接受或修改建议时创建对应的 ActionRecord，打通「建议 -> 行动 -> 反馈 -> 兴趣演化」闭环
    if payload.decision in {"accepted", "modified"} and selected is not None:
        title_str = str(selected.get("title") or "个性化行动")
        matched_interest = None
        for interest in (
            db.query(Interest)
            .filter(Interest.user_id == user_id, Interest.status != "archived")
            .all()
        ):
            if interest.name and interest.name in title_str:
                matched_interest = interest
                break
        now = datetime.now(timezone.utc)
        db.add(
            ActionRecord(
                user_id=user_id,
                recommendation_id=record.id,
                interest_id=matched_interest.id if matched_interest else None,
                title=title_str[:160],
                category=str(selected.get("category") or "other")[:64],
                planned_minutes=selected.get("duration_minutes"),
                status="planned",
                started_at=now,
            )
        )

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

    now = datetime.now(timezone.utc)
    action = (
        db.query(ActionRecord)
        .filter(
            ActionRecord.user_id == user_id,
            ActionRecord.recommendation_id == recommendation.id,
        )
        .order_by(ActionRecord.started_at.desc())
        .first()
    )
    if action is not None:
        action.status = "completed"
        action.completed_at = now
        if action.actual_minutes is None:
            action.actual_minutes = action.planned_minutes

        # 若该行动关联了某个兴趣项，直接用本次反馈演化该兴趣的亲和度
        if action.interest_id:
            interest = (
                db.query(Interest)
                .filter(Interest.id == action.interest_id, Interest.user_id == user_id)
                .first()
            )
            if interest is not None:
                prev_count = interest.try_count
                new_count = prev_count + 1
                prev_aff = float(interest.affinity_score)
                interest.avg_pleasure = round(
                    ((interest.avg_pleasure or 0.0) * prev_count + payload.pleasure_score) / new_count, 2
                )
                interest.avg_engagement = round(
                    ((interest.avg_engagement or 0.0) * prev_count + payload.engagement_score) / new_count, 2
                )
                interest.try_count = new_count
                interest.last_tried_at = now
                session_norm = ((payload.pleasure_score * 0.55 + payload.engagement_score * 0.45) - 1.0) / 4.0
                recovery_adj = {"helped": 0.08, "neutral": 0.0, "worse": -0.08}.get(payload.recovery_effect, 0.0)
                repeat_adj = 0.04 if payload.would_repeat else -0.10
                target_score = max(0.0, min(1.0, session_norm + recovery_adj + repeat_adj))
                interest.affinity_score = round(max(0.05, min(0.99, prev_aff * 0.6 + target_score * 0.4)), 3)

    feedback = Feedback(
        user_id=user_id,
        action_record_id=action.id if action else None,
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


def _local_companion_reply(
    message: str,
    mode: str,
    latest_metric: WearableMetric | None,
    latest_checkin: MoodCheckin | None,
    top_interests: list[Interest],
    preference: UserPreference,
    evidence_used: list[str],
) -> CompanionChatResponse:
    text = message.strip()
    muted = set(preference.muted_categories or [])
    durations = [int(v) for v in (preference.preferred_durations or [10, 15, 20]) if 5 <= int(v) <= 120]
    short_dur = min(durations) if durations else 10
    normal_dur = durations[0] if durations else 15

    top_interest = top_interests[0] if top_interests else None
    interest_hint = (
        f"你之前对「{top_interest.name}」的亲和度有 {round(top_interest.affinity_score * 100)}%"
        if top_interest
        else ""
    )

    actions: list[SuggestionItem] = []

    if any(k in text for k in ("累", "疲惫", "困", "熬夜", "没电", "耗尽")):
        if mode == "earphone_brief":
            reply = f"听起来今天消耗挺大的。先别硬撑，闭眼深呼吸或放下屏幕歇 {short_dur} 分钟，身体电量慢慢回一点再说。"
        else:
            metric_note = (
                f"你最近的身体电量记录是 {latest_metric.body_battery_current}，"
                if latest_metric and latest_metric.body_battery_current is not None
                else ""
            )
            reply = (
                f"听起来你现在确实挺消耗的。{metric_note}先不用逼自己立刻进入高效状态，"
                f"可以给自己一个 {short_dur} 分钟的低负担空档，让大脑和眼睛先缓一下。"
            )
        follow_up = "这种累更像是连续用脑后的发木，还是昨晚没睡够带来的犯困？"
        if "rest" not in muted:
            actions.append(
                SuggestionItem(
                    title="放下屏幕闭眼小憩或轻拉伸",
                    category="rest",
                    duration_minutes=short_dur,
                    rationale="精力偏低时先做零决策成本的短暂恢复。",
                )
            )
    elif any(k in text for k in ("压力", "焦虑", "考试", "ddl", "DDL", "紧张", "烦")):
        if mode == "earphone_brief":
            reply = f"任务堆在一起确实容易紧绷。先挑一件最小的事，或者起身走动 {short_dur} 分钟，把节奏慢半拍。"
        else:
            reply = (
                "面对密集任务或截止日期时感到紧绷很正常。不用一下子把所有事想完，"
                f"先把注意力从脑海里的清单挪开 {short_dur} 分钟，换个环境喘口气，再只定下一步最小动作。"
            )
        follow_up = "此刻最让你心里发紧的是哪一件事？需要把它拆成一个 15 分钟的小起点吗？"
        if "study_break" not in muted:
            actions.append(
                SuggestionItem(
                    title="离开书桌做 5 分钟慢呼吸 + 拆解最小一步",
                    category="study_break",
                    duration_minutes=max(5, short_dur),
                    rationale="短暂抽离能降低紧绷感，再回到具体小任务会更容易启动。",
                )
            )
    elif any(k in text for k in ("兴趣", "投入", "喜欢", "做什么", "推荐", "无聊", "没动力")):
        if top_interest:
            pct = round(top_interest.affinity_score * 100)
            if mode == "earphone_brief":
                reply = f"最近你和「{top_interest.name}」的亲和度最高（{pct}%），要不要花 {normal_dur} 分钟轻轻松松试一下？"
            else:
                reply = (
                    f"从你之前的体验反馈看，「{top_interest.name}」目前亲和度最高（{pct}%），"
                    "往往比硬刷手机更能带来真实的投入感。我们可以从低门槛的小时长开始，不追求完美。"
                )
            follow_up = f"除了「{top_interest.name}」，最近有没有哪件小事让你做完后觉得时间过得特别快？"
        else:
            reply = "没动力的时候，往往是因为眼前的事太大、反馈太慢。可以先从一件 10 分钟就能获得小满足的轻探索开始，比如去校园走一圈或听两首喜欢的歌。"
            follow_up = "你最近一次觉得「整个人放松下来」是在做什么的时候？"
    elif any(k in text for k in ("开心", "不错", "轻松", "成就感", "挺好")):
        if mode == "earphone_brief":
            reply = "真好，把这份轻松和顺手的感觉记下来！顺便留意一下今天是什么让你状态这么稳。"
        else:
            reply = (
                "听到你现在状态不错很为你高兴！这种轻松或有成就感的时刻其实很宝贵，"
                "记下刚刚做了什么，以后状态低谷时就能直接复用这份属于你自己的恢复配方。"
            )
        follow_up = "今天哪一个小片段让你觉得最加分？"
    else:
        if mode == "earphone_brief":
            reply = (
                f"我听到了。{interest_hint + '，' if interest_hint else ''}"
                f"先按你此刻的舒服节奏来，有需要随时给自己留 {short_dur} 分钟喘口气。"
            )
        else:
            checkin_note = (
                f"你最近一次主观打卡的精力是 {latest_checkin.energy_level}/5、心情是 {latest_checkin.mood_valence}/5。"
                if latest_checkin
                else ""
            )
            reply = (
                f"谢谢你愿意跟我说这些。{checkin_note}"
                "不管今天是想推进一点小目标，还是只想安安静静缓一会儿，我都陪你一起按当下的体力来安排。"
            )
        follow_up = "你现在更想「先缓一缓充电」，还是「找一件有意思的小事换换脑子」？"

    # 融合最高亲和度兴趣作为可选微行动
    if top_interest:
        mapped_cat = INTEREST_TO_SUGGESTION_CAT.get(top_interest.category, "creative")
        if mapped_cat not in muted:
            actions.append(
                SuggestionItem(
                    title=f"体验 {normal_dur} 分钟「{top_interest.name}」",
                    category=mapped_cat,
                    duration_minutes=normal_dur,
                    rationale=f"你的历史亲和度为 {round(top_interest.affinity_score * 100)}%，适合低压力切换状态。",
                )
            )
    if not actions and "self_checkin" not in muted:
        actions.append(
            SuggestionItem(
                title="花 5 秒做一次主观状态校准",
                category="self_checkin",
                duration_minutes=5,
                rationale="先记录当下感受，让后续陪伴更贴合你的真实状态。",
            )
        )

    return CompanionChatResponse(
        reply=reply,
        follow_up_question=follow_up,
        suggested_actions=actions[:2],
        source="local_companion",
        evidence_used=evidence_used,
        device_mode=mode,
    )


def chat_with_companion(
    db: Session,
    user: User,
    payload: CompanionChatRequest,
) -> CompanionChatResponse:
    preference = get_or_create_preferences(db, user.id)
    local_tz = _local_tz(user)
    now = datetime.now(timezone.utc)
    quiet = _in_quiet_hours(now, preference.quiet_hours or {}, local_tz)

    latest_metric = (
        db.query(WearableMetric)
        .filter(WearableMetric.user_id == user.id, WearableMetric.is_demo.is_(False))
        .order_by(WearableMetric.metric_date.desc())
        .first()
    )
    if latest_metric is None:
        latest_metric = (
            db.query(WearableMetric)
            .filter(WearableMetric.user_id == user.id, WearableMetric.is_demo.is_(True))
            .order_by(WearableMetric.metric_date.desc())
            .first()
        )

    latest_checkin = (
        db.query(MoodCheckin)
        .filter(MoodCheckin.user_id == user.id, MoodCheckin.is_demo.is_(False))
        .order_by(MoodCheckin.checked_at.desc())
        .first()
    )
    if latest_checkin is None:
        latest_checkin = (
            db.query(MoodCheckin)
            .filter(MoodCheckin.user_id == user.id, MoodCheckin.is_demo.is_(True))
            .order_by(MoodCheckin.checked_at.desc())
            .first()
        )

    top_interests = (
        db.query(Interest)
        .filter(Interest.user_id == user.id, Interest.status == "active")
        .order_by(Interest.affinity_score.desc(), Interest.try_count.desc())
        .limit(3)
        .all()
    )

    evidence_used: list[str] = []
    if latest_metric:
        tag = "（演示数据）" if latest_metric.is_demo else "（穿戴数据）"
        if latest_metric.body_battery_current is not None:
            evidence_used.append(f"身体电量 {latest_metric.body_battery_current}{tag}")
        if latest_metric.sleep_minutes is not None:
            evidence_used.append(f"最近睡眠 {round(latest_metric.sleep_minutes / 60, 1)}h{tag}")
    if latest_checkin:
        c_tag = "（演示数据）" if latest_checkin.is_demo else ""
        evidence_used.append(f"主观打卡{c_tag}：精力 {latest_checkin.energy_level}/5 · 心情 {latest_checkin.mood_valence}/5")
    if top_interests:
        top = top_interests[0]
        evidence_used.append(f"高亲和兴趣：{top.name}（{round(top.affinity_score * 100)}%）")

    if not quiet and preference.allow_ai_analysis and settings.llm_api_key:
        try:
            brief_hint = (
                "这是耳机语音简短陪伴模式，reply 控制在 55 字以内、口语温暖自然。"
                if payload.mode == "earphone_brief"
                else "reply 控制在 120 字以内，温和共情、务实不居高临下。"
            )
            system_prompt = (
                "你是面向大学生的身心健康与生活成长伙伴 MindMate。"
                "严格遵守：不做医疗诊断或心理疾病判断，不把穿戴指标直接等同于情绪，尊重用户自主选择。"
                f"{brief_hint}"
                "返回 JSON 对象：{\"reply\": str, \"follow_up_question\": str}。"
            )
            deidentified_ctx = {
                "evidence_summary": evidence_used,
                "companion_style": preference.companion_style,
                "mode": payload.mode,
            }
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "system", "content": f"用户脱敏状态上下文：{json.dumps(deidentified_ctx, ensure_ascii=False)}"},
            ]
            for turn in payload.history[-6:]:
                messages.append({"role": turn.role, "content": turn.content})
            messages.append({"role": "user", "content": payload.message})

            response = httpx.post(
                settings.llm_base_url.rstrip("/") + "/chat/completions",
                headers={"Authorization": f"Bearer {settings.llm_api_key}"},
                json={
                    "model": settings.llm_model,
                    "temperature": 0.4,
                    "response_format": {"type": "json_object"},
                    "messages": messages,
                },
                timeout=settings.llm_timeout_seconds,
            )
            response.raise_for_status()
            parsed = json.loads(response.json()["choices"][0]["message"]["content"])
            reply_text = str(parsed.get("reply", "")).strip()
            follow_up = str(parsed.get("follow_up_question", "")).strip()
            if reply_text and not MEDICAL_CLAIMS.search(reply_text + " " + follow_up):
                local_fallback = _local_companion_reply(
                    payload.message,
                    payload.mode,
                    latest_metric,
                    latest_checkin,
                    top_interests,
                    preference,
                    evidence_used,
                )
                return CompanionChatResponse(
                    reply=reply_text,
                    follow_up_question=follow_up or local_fallback.follow_up_question,
                    suggested_actions=local_fallback.suggested_actions,
                    source="llm",
                    evidence_used=evidence_used,
                    device_mode=payload.mode,
                )
        except Exception as exc:
            logger.warning("Companion chat fell back to local engine (%s)", type(exc).__name__)

    return _local_companion_reply(
        payload.message,
        payload.mode,
        latest_metric,
        latest_checkin,
        top_interests,
        preference,
        evidence_used,
    )
