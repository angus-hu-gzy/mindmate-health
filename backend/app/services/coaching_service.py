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
    AgentInterventionStep,
    AgentPerceptionStep,
    AgentReasoningStep,
    AgentTrace,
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
COMPLIANCE_DISCLAIMER = "仅作日常健康生活方式与自我调节参考，不构成医疗诊断或治疗建议。"
MEDICAL_CLAIMS = re.compile(
    r"诊断|患有|疾病|抑郁症|焦虑症|治疗|medical diagnosis|depression|anxiety disorder",
    re.IGNORECASE,
)
NEGATED_DISCLAIMER_CLEANER = re.compile(
    r"(不构成|不做|不作|并非|非|不能作为|无法作|不能作|避免|不涉及)[^。；，,\n]{0,16}(医疗|医学)?(诊断|治疗)(建议|结论|依据)?",
    re.IGNORECASE,
)


def _has_prohibited_medical_claim(text: str) -> bool:
    cleaned = NEGATED_DISCLAIMER_CLEANER.sub("", text or "")
    return bool(MEDICAL_CLAIMS.search(cleaned))


def _as_utc_ts(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)

TCM_WELLNESS_LIBRARY = [
    {
        "key": "eye_burnout",
        "title": "3 分钟攒竹/太阳穴轻柔按压 + 闭目养神",
        "category": "rest",
        "duration": 3,
        "style_tag": "中式轻养生",
        "rationale": "针对熬夜与长时看屏后的眼疲劳，轻柔按压与闭目能温和舒缓紧绷感。",
        "guide": "闭眼放松，用指腹轻柔按压眉头攒竹穴与太阳穴各 30 秒，再远眺或静坐呼吸，给双眼留一段缓冲。",
        "earphone_script": "昨晚睡得偏少，现在先闭上眼，用指腹轻轻揉按眉头和太阳穴三分钟，慢吸气、慢呼气，让大脑松一口气。",
        "pet_mood": "sleepy",
        "pet_bubble": "熬夜眼睛累了吧？跟小猫一起闭眼揉揉太阳穴 3 分钟喵～",
    },
    {
        "key": "neck_sedentary",
        "title": "4 分钟肩井/风池轻揉 + 八段锦两手托天拉伸",
        "category": "study_break",
        "duration": 4,
        "style_tag": "中式轻养生",
        "rationale": "久坐自习后肩颈易僵紧，轻量揉按配合舒展动作能切换身体节律。",
        "guide": "起身离开书桌，用指腹轻揉后颈风池与肩井各 1 分钟，再缓慢双手托天舒展脊背 3 次，松开久坐负荷。",
        "earphone_script": "坐挺久啦，站起来轻轻揉一揉后颈和肩膀，再慢慢把双手向上托举伸个大懒腰，让肩颈松下来。",
        "pet_mood": "stressed",
        "pet_bubble": "久坐肩膀邦邦硬啦，起身做个两手托天拉伸喵～",
    },
    {
        "key": "anxiety_breath",
        "title": "3 分钟内关穴轻按 + 4-6 缓慢呼吸吐纳",
        "category": "rest",
        "duration": 3,
        "style_tag": "中式轻养生",
        "rationale": "紧绷感偏高时，轻按穴位搭配长呼气节奏能帮助把心神放慢半拍。",
        "guide": "用拇指指腹轻按腕横纹下三指的内关处，吸气 4 秒、呼气 6 秒重复 6 轮，温和稳住呼吸节奏。",
        "earphone_script": "不用着急，先把节奏放慢。轻按手腕内侧，跟着我吸气四秒，再慢慢呼气六秒，给自己三分钟喘口气。",
        "pet_mood": "stressed",
        "pet_bubble": "有点紧绷呀，来跟小猫做 6 轮 4-6 慢呼吸吐纳吧～",
    },
    {
        "key": "sleep_rhythm",
        "title": "晚间减屏节律微调 + 5 分钟温水足底放松",
        "category": "rest",
        "duration": 5,
        "style_tag": "中式轻养生",
        "rationale": "顺应晚间作息节律，提前减少强光刺激，为夜间恢复留出过渡时间。",
        "guide": "在睡前提前放下屏幕，调暗环境光并做 5 分钟温水泡脚或轻揉足心，帮助身心自然切入休息状态。",
        "earphone_script": "今天辛苦了，等会睡前记得提前放下手机，调暗灯光放松五分钟，顺应作息慢慢蓄电吧。",
        "pet_mood": "calm",
        "pet_bubble": "今晚试着早点减屏泡个温水脚，帮身体慢慢充回电喵～",
    },
]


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


def _build_perception_signals(
    db: Session,
    user: User,
    target: date,
    trigger_source: str = "manual",
    prefer_demo: bool = False,
) -> dict:
    """
    构建严格脱敏的穿戴感知信号（仅包含数值统计与来源枚举，绝不含用户ID/用户名/原始备注文本）。
    默认优先使用真实穿戴与打卡数据；当用户处于演示剧本模式（prefer_demo=True）且存在演示指标时读取演示指标，
    绝不修改 _build_context 的真实基线统计与 baseline_ready 门控。
    """
    start = target - timedelta(days=13)
    demo_metrics = (
        db.query(WearableMetric)
        .filter(
            WearableMetric.user_id == user.id,
            WearableMetric.is_demo.is_(True),
            WearableMetric.metric_date >= start,
            WearableMetric.metric_date <= target,
        )
        .order_by(WearableMetric.metric_date.asc())
        .all()
    )
    real_metrics = (
        db.query(WearableMetric)
        .filter(
            WearableMetric.user_id == user.id,
            WearableMetric.is_demo.is_(False),
            WearableMetric.metric_date >= start,
            WearableMetric.metric_date <= target,
        )
        .order_by(WearableMetric.metric_date.asc())
        .all()
    )
    if prefer_demo and demo_metrics:
        metrics = demo_metrics
        source_kind = "demo"
    elif real_metrics:
        metrics = real_metrics
        source_kind = "real"
    else:
        metrics = demo_metrics
        source_kind = "demo" if demo_metrics else "none"

    c_start, _ = _utc_bounds(target - timedelta(days=6), _local_tz(user))
    _, c_end = _utc_bounds(target, _local_tz(user))
    checkin_query = db.query(MoodCheckin).filter(
        MoodCheckin.user_id == user.id,
        MoodCheckin.checked_at >= c_start,
        MoodCheckin.checked_at < c_end,
    )
    real_checkins: list[MoodCheckin] = []
    if source_kind == "real":
        checkins = (
            checkin_query.filter(MoodCheckin.is_demo.is_(False))
            .order_by(MoodCheckin.checked_at.desc())
            .all()
        )
        real_checkins = checkins
    elif source_kind == "demo":
        raw_real_checkins = (
            checkin_query.filter(MoodCheckin.is_demo.is_(False))
            .order_by(MoodCheckin.checked_at.desc())
            .all()
        )
        demo_checkins = (
            checkin_query.filter(MoodCheckin.is_demo.is_(True))
            .order_by(MoodCheckin.checked_at.desc())
            .all()
        )
        demo_seed_at = max(
            (_as_utc_ts(m.synced_at) for m in metrics if m.synced_at is not None),
            default=None,
        )
        # 仅当真实打卡是在本次演示剧本加载之后新提交的，才优先覆盖当前剧本的主观状态；
        # 避免上一幕剧本留下的疲惫打卡污染新切换的回升剧本
        real_checkins = [
            c
            for c in raw_real_checkins
            if demo_seed_at is None or (_as_utc_ts(c.synced_at) and _as_utc_ts(c.synced_at) >= demo_seed_at)
        ]
        checkins = real_checkins + demo_checkins
    else:
        checkins = (
            checkin_query.filter(MoodCheckin.is_demo.is_(False))
            .order_by(MoodCheckin.checked_at.desc())
            .all()
        )
        real_checkins = checkins

    latest_m = metrics[-1] if metrics else None
    prior_metrics = metrics[:-1][-7:] if len(metrics) > 1 else []
    base_deep = _mean([m.deep_sleep_minutes for m in prior_metrics if m.deep_sleep_minutes is not None])
    base_rhr = _mean([m.resting_hr for m in prior_metrics if m.resting_hr is not None])
    base_sleep = _mean([m.sleep_minutes for m in prior_metrics if m.sleep_minutes is not None])

    latest_deep = latest_m.deep_sleep_minutes if latest_m else None
    latest_sleep = latest_m.sleep_minutes if latest_m else None
    latest_rhr = latest_m.resting_hr if latest_m else None
    latest_stress = latest_m.stress_avg if latest_m else None
    latest_bb = latest_m.body_battery_current if latest_m else None

    deep_change_pct = None
    if latest_deep is not None and base_deep and base_deep > 0:
        deep_change_pct = round(((latest_deep - base_deep) / base_deep) * 100.0, 1)
    rhr_delta = None
    if latest_rhr is not None and base_rhr is not None:
        rhr_delta = round(latest_rhr - base_rhr, 1)

    latest_c = checkins[0] if checkins else None
    latest_energy = latest_c.energy_level if latest_c else None
    latest_mood = latest_c.mood_valence if latest_c else None
    latest_stress_feeling = latest_c.stress_feeling if latest_c else None

    triggers: list[str] = []
    if deep_change_pct is not None and deep_change_pct <= -25.0:
        triggers.append(f"深睡 {latest_deep}m（较基线 {deep_change_pct:+.0f}%）")
    elif latest_deep is not None and latest_deep < 55:
        triggers.append(f"深睡偏短 {latest_deep}m")
    if latest_sleep is not None and latest_sleep < 360:
        triggers.append(f"总睡眠 {round(latest_sleep / 60.0, 1)}h 偏少")
    if rhr_delta is not None and rhr_delta >= 4.0:
        triggers.append(f"静息心率 {latest_rhr} bpm（较基线 {rhr_delta:+.1f}）")
    elif latest_rhr is not None and latest_rhr >= 68:
        triggers.append(f"静息心率偏高 {latest_rhr} bpm")
    if latest_stress is not None and latest_stress >= 55:
        triggers.append(f"压力均值 {latest_stress}/100")
    if latest_bb is not None and latest_bb <= 35:
        triggers.append(f"身体电量仅 {latest_bb}")
    if latest_energy is not None and latest_energy <= 2:
        triggers.append(f"主观精力 {latest_energy}/5 偏低")
    if latest_stress_feeling is not None and latest_stress_feeling >= 4:
        triggers.append(f"主观紧绷 {latest_stress_feeling}/5")

    # 若用户在手表弹窗点击“模拟异常触发”且当前无真实/演示异常，生成明确标记的模拟触发快照
    if trigger_source == "watch_anomaly" and len(triggers) < 2:
        source_kind = "watch_simulated"
        latest_deep = 36
        base_deep = 86.0
        deep_change_pct = -58.1
        latest_sleep = 300
        latest_rhr = 70
        base_rhr = 60.0
        rhr_delta = 10.0
        latest_stress = 72
        latest_bb = 24
        if latest_energy is None or latest_energy > 2:
            latest_energy = 2
        if latest_stress_feeling is None or latest_stress_feeling < 4:
            latest_stress_feeling = 5
        triggers = [
            "深睡 36m（较 7 日基线 -58%）",
            "静息心率 70 bpm（较基线 +10.0）",
            "压力均值 72/100 · 身体电量 24",
            "主观精力 2/5 · 紧绷 5/5",
        ]

    if source_kind == "watch_simulated" or len(triggers) >= 2:
        alert_level = "burnout_alert"
    elif len(triggers) == 1:
        alert_level = "attention"
    else:
        alert_level = "normal"

    return {
        "source_kind": source_kind,
        "alert_level": alert_level,
        "sample_days_seen": len({m.metric_date for m in metrics}),
        "latest_sleep_minutes": latest_sleep,
        "baseline_sleep_minutes": base_sleep,
        "latest_deep_sleep_minutes": latest_deep,
        "baseline_deep_sleep_minutes": base_deep,
        "deep_sleep_change_pct": deep_change_pct,
        "latest_resting_hr": latest_rhr,
        "baseline_resting_hr": base_rhr,
        "resting_hr_delta": rhr_delta,
        "latest_stress_avg": latest_stress,
        "latest_body_battery": latest_bb,
        "latest_energy": latest_energy,
        "latest_mood": latest_mood,
        "latest_stress_feeling": latest_stress_feeling,
        "has_live_real_checkin": bool(real_checkins),
        "triggers": triggers[:5],
    }


def _select_tcm_micro_action(
    perception_signals: dict,
    muted: set[str],
    deprioritized: set[str],
    focus_tag: str = "auto",
    available_minutes: int | None = None,
) -> dict | None:
    deep_drop = perception_signals.get("deep_sleep_change_pct")
    latest_deep = perception_signals.get("latest_deep_sleep_minutes")
    latest_stress = perception_signals.get("latest_stress_avg")
    latest_stress_feel = perception_signals.get("latest_stress_feeling")
    latest_energy = perception_signals.get("latest_energy")

    # 按状态特征匹配最贴切的轻养生微行动顺序
    ordered_keys = ["eye_burnout", "neck_sedentary", "anxiety_breath", "sleep_rhythm"]
    if focus_tag == "tcm_wellness":
        if (latest_stress is not None and latest_stress >= 60) or (latest_stress_feel is not None and latest_stress_feel >= 4):
            ordered_keys = ["anxiety_breath", "eye_burnout", "neck_sedentary", "sleep_rhythm"]
        else:
            ordered_keys = ["neck_sedentary", "eye_burnout", "anxiety_breath", "sleep_rhythm"]
    elif (deep_drop is not None and deep_drop <= -25) or (latest_deep is not None and latest_deep < 55):
        ordered_keys = ["eye_burnout", "sleep_rhythm", "anxiety_breath", "neck_sedentary"]
    elif (latest_stress is not None and latest_stress >= 55) or (latest_stress_feel is not None and latest_stress_feel >= 4):
        ordered_keys = ["anxiety_breath", "neck_sedentary", "eye_burnout", "sleep_rhythm"]
    elif latest_energy is not None and latest_energy >= 4:
        ordered_keys = ["sleep_rhythm", "neck_sedentary", "eye_burnout", "anxiety_breath"]

    by_key = {item["key"]: item for item in TCM_WELLNESS_LIBRARY}
    candidates = [by_key[k] for k in ordered_keys]
    allowed = [item for item in candidates if item["category"] not in muted]
    if not allowed:
        return None
    preferred = [item for item in allowed if item["category"] not in deprioritized]
    chosen = dict((preferred or allowed)[0])
    if available_minutes is not None:
        chosen["duration"] = max(3, min(chosen["duration"], int(available_minutes)))
    return chosen


def _build_rule_agent_trace(
    context: dict,
    perception_signals: dict,
    preference: UserPreference,
    top_interests: list[Interest] | None = None,
    available_minutes: int | None = None,
    focus_tag: str = "auto",
    quiet: bool = False,
) -> AgentTrace:
    source_kind = perception_signals["source_kind"]
    alert_level = perception_signals["alert_level"]
    triggers = list(perception_signals["triggers"])
    if not triggers:
        if perception_signals["latest_sleep_minutes"] is not None:
            triggers.append(f"睡眠 {round(perception_signals['latest_sleep_minutes'] / 60.0, 1)}h 平稳")
        if perception_signals["latest_resting_hr"] is not None:
            triggers.append(f"静息心率 {perception_signals['latest_resting_hr']} bpm 平稳")
        if not triggers:
            triggers.append("当前暂无异常生理偏移，先以主观感受为准")

    basis_map = {
        "real": f"依据近 {perception_signals['sample_days_seen']} 天真实 Garmin 穿戴记录与主观打卡计算（未混入演示数据）",
        "demo": f"依据当前演示剧本（{perception_signals['sample_days_seen']} 天，明确标注 is_demo=True，不计入真实基线）",
        "watch_simulated": "依据手表端手动模拟的异常信号快照（演示触发，非真实诊断）",
        "none": "当前样本不足以建立稳定个人基线，仅结合可用主观记录做低风险参考",
    }
    headline_map = {
        "burnout_alert": "检测到多项连熬/高负荷波动信号",
        "attention": "检测到 1 项轻微负荷波动，值得留意",
        "normal": "近期指标整体平稳，适合维持轻量节奏",
    }

    perception = AgentPerceptionStep(
        alert_level=alert_level,
        headline=headline_map.get(alert_level, headline_map["normal"]),
        triggers=triggers,
        data_basis=basis_map.get(source_kind, basis_map["none"]),
    )

    muted = set(preference.muted_categories or [])
    learning = context.get("learning_profile") or {}
    deprioritized = set(learning.get("deprioritized_categories") or [])
    preferred_cats = set(learning.get("preferred_categories") or [])
    style_labels = {
        "gentle_practical": "温和共情 + 务实",
        "quiet_minimal": "极简少打扰",
        "playful_coach": "轻松鼓励式",
    }
    factors = [f"沟通偏好：{style_labels.get(preference.companion_style, '温和务实')}"]
    if available_minutes is not None:
        factors.append(f"可用时长锁定：{available_minutes} 分钟内可执行微行动")
    else:
        durs = preference.preferred_durations or [10, 20, 30]
        factors.append(f"偏好时长：{', '.join(str(d) for d in durs[:3])} 分钟（优先轻门槛切入）")
    if learning.get("feedback_count_30d") or learning.get("decisions_30d", {}).get("rejected"):
        decs = learning.get("decisions_30d", {})
        factors.append(
            f"历史学习：采纳 {decs.get('accepted', 0) + decs.get('modified', 0)} 次、"
            f"暂不 {decs.get('rejected', 0)} 次，反馈 {learning.get('feedback_count_30d', 0)} 条"
        )
    if deprioritized:
        factors.append(f"已降权历史低反馈类别：{', '.join(sorted(deprioritized))}")
    if preferred_cats:
        factors.append(f"优先倾斜正向反馈类别：{', '.join(sorted(preferred_cats))}")
    if muted:
        factors.append(f"严格避开用户屏蔽类别：{', '.join(sorted(muted))}")
    if top_interests:
        top = top_interests[0]
        factors.append(f"参考高亲和兴趣：「{top.name}」（{round(top.affinity_score * 100)}%）")
    if source_kind == "demo" and perception_signals.get("has_live_real_checkin"):
        factors.append("已融合刚提交的实时主观打卡")
    if quiet:
        factors.append("当前处于免打扰静默时段：不调用外部模型、不主动弹窗推送")

    reasoning = AgentReasoningStep(
        headline="结合个人偏好、历史采纳/屏蔽记录与当下可用时长完成排序",
        factors=factors[:6],
    )

    tcm_pick = _select_tcm_micro_action(
        perception_signals,
        muted,
        deprioritized,
        focus_tag=focus_tag,
        available_minutes=available_minutes,
    )
    if quiet:
        intervention = AgentInterventionStep(
            micro_action_title="静默时段暂不打扰，安心休息",
            category="rest",
            duration_minutes=5,
            style_tag="作息保护",
            action_guide="当前位于你设置的静默时间段内，Agent 已自动暂停外部模型调用和主动打扰。",
            earphone_script="现在是你设置的休息时间，好好放松，先不打扰你啦。",
            pet_mood_hint="sleepy",
            pet_bubble="静默时段到啦，小猫悄悄陪你睡喵～",
        )
    elif tcm_pick is not None and (alert_level != "normal" or focus_tag == "tcm_wellness" or focus_tag == "auto"):
        pet_mood = tcm_pick["pet_mood"]
        if alert_level == "normal" and perception_signals.get("latest_body_battery") is not None and perception_signals["latest_body_battery"] >= 70:
            pet_mood = "energetic"
        intervention = AgentInterventionStep(
            micro_action_title=tcm_pick["title"],
            category=tcm_pick["category"],
            duration_minutes=tcm_pick["duration"],
            style_tag=tcm_pick["style_tag"],
            action_guide=tcm_pick["guide"],
            earphone_script=tcm_pick["earphone_script"],
            pet_mood_hint=pet_mood,
            pet_bubble=tcm_pick["pet_bubble"],
        )
    else:
        fallback_cat = "movement" if ("movement" not in muted and focus_tag == "movement") else ("self_checkin" if "self_checkin" not in muted else "rest")
        dur = min(5, available_minutes) if available_minutes is not None else 5
        intervention = AgentInterventionStep(
            micro_action_title="起身慢走或做 3 分钟主观状态校准",
            category=fallback_cat,
            duration_minutes=max(3, dur),
            style_tag="通用微行动",
            action_guide="离开屏幕短暂活动或记录当下感受，完全由你决定是否尝试。",
            earphone_script="如果现在有一点空隙，不妨起身活动几分钟，按自己的舒服节奏来。",
            pet_mood_hint="calm",
            pet_bubble="有空的时候伸个懒腰，记录一下现在的心情吧喵～",
        )

    return AgentTrace(
        mode="rules",
        perception=perception,
        reasoning=reasoning,
        intervention=intervention,
        disclaimer=COMPLIANCE_DISCLAIMER,
    )


def _rule_insight(
    context: dict,
    preference: UserPreference,
    top_interests: list[Interest] | None = None,
    available_minutes: int | None = None,
    perception_signals: dict | None = None,
    focus_tag: str = "auto",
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
        duration = max(fitting) if fitting else min(max(int(available_minutes), 3), 120)
    else:
        duration = min(max(int(durations[0]) if durations else 10, 5), 120)

    candidates: list[SuggestionItem] = []

    # 补充 1 条贴合当下状态的中式轻养生 / 穴位放松微行动（复用既有 category 以兼容 muted_categories）
    tcm_item: SuggestionItem | None = None
    if perception_signals is not None:
        tcm_pick = _select_tcm_micro_action(
            perception_signals,
            muted,
            deprioritized,
            focus_tag=focus_tag,
            available_minutes=available_minutes,
        )
        if tcm_pick is not None:
            tcm_item = SuggestionItem(
                title=tcm_pick["title"],
                category=tcm_pick["category"],
                duration_minutes=tcm_pick["duration"],
                rationale=tcm_pick["rationale"],
                style_tag=tcm_pick["style_tag"],
            )
            candidates.append(tcm_item)

    if (report["avg_energy"] is not None and report["avg_energy"] < 3) or (
        context["baseline_ready"] and sleep_recent is not None and sleep_recent < 390
    ):
        candidates.append(SuggestionItem(
            title="给自己安排一段轻松休息",
            category="rest",
            duration_minutes=duration,
            rationale="近期精力偏低或睡眠偏少，可以先选择低负担的恢复安排。",
            style_tag="通用微行动",
        ))
    if report["avg_mood"] is not None and report["avg_mood"] < 3:
        candidates.append(SuggestionItem(
            title="短暂离开当前任务，走动一下",
            category="movement",
            duration_minutes=duration,
            rationale="用轻量活动给自己一个转换节奏的机会，是否有帮助由你来判断。",
            style_tag="通用微行动",
        ))
    interest_item: SuggestionItem | None = None
    if top_interests:
        for interest in top_interests:
            if interest.try_count > 0 or interest.affinity_score >= 0.55:
                mapped_cat = INTEREST_TO_SUGGESTION_CAT.get(interest.category, "creative")
                if mapped_cat not in muted and mapped_cat not in deprioritized:
                    pct = round(interest.affinity_score * 100)
                    interest_item = SuggestionItem(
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
                        style_tag="兴趣探索",
                    )
                    candidates.append(interest_item)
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
            candidates.append(SuggestionItem(title=title, category=pref_cat, duration_minutes=duration, rationale=rationale, style_tag="通用微行动"))
            existing_cats.add(pref_cat)

    candidates.append(SuggestionItem(
        title="记录一次此刻的精力与感受",
        category="self_checkin",
        duration_minutes=min(5, duration) if available_minutes is not None else 5,
        rationale="主观记录能补足目前缺少的信息，不需要根据穿戴指标猜测情绪。",
        style_tag="主观校准",
    ))

    # 过滤屏蔽类别，并把历史反馈不佳的类别排到最后（若仍有其他候选项则剔除）
    allowed_candidates = [item for item in candidates if item.category not in muted]
    non_deprioritized = [item for item in allowed_candidates if item.category not in deprioritized]
    ranked = non_deprioritized if non_deprioritized else allowed_candidates

    # 历史高评价类别优先靠前；当明确请求轻养生或处于连熬预警时将轻养生置顶；确保高亲和兴趣稳居前 3
    prefer_tcm_first = (
        focus_tag == "tcm_wellness"
        or (perception_signals is not None and perception_signals.get("alert_level") == "burnout_alert" and focus_tag == "auto")
    )
    def _sort_key(item: SuggestionItem) -> tuple[int, int]:
        if prefer_tcm_first and item.style_tag == "中式轻养生":
            return (-1, 0)
        if item.category in preferred_cats:
            return (0, 0)
        if item.style_tag == "兴趣探索":
            return (0, 1)
        if item.style_tag == "中式轻养生":
            return (1, 0)
        return (1, 1)

    ranked.sort(key=_sort_key)
    candidates = ranked[:3]
    if interest_item is not None and interest_item in ranked and interest_item not in candidates:
        candidates[-1] = interest_item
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
    perception_signals: dict | None = None,
    focus_tag: str = "auto",
) -> GeneratedInsight:
    allowed_categories = sorted(ALLOWED_CATEGORIES - set(preference.muted_categories or []))
    durations = [int(v) for v in (preference.preferred_durations or [10, 20, 30]) if 5 <= int(v) <= 120]
    if available_minutes is not None:
        fitting = [d for d in durations if d <= available_minutes]
        durations = fitting or [min(max(int(available_minutes), 3), 120)]
        micro_durations = [d for d in (3, 4, 5) if d <= available_minutes]
    else:
        micro_durations = [3, 4, 5]
    allowed_durations = sorted(set(durations) | set(micro_durations))
    if not allowed_categories or not allowed_durations:
        raise ValueError("No permitted suggestion options")
    # 严守脱敏边界：只发送脱敏结构化统计与枚举标签，绝不包含用户ID、用户名、自由文本备注
    user_payload = {
        "structured_context": context,
        "perception_signals": perception_signals,
        "focus_tag": focus_tag,
        "allowed_categories": allowed_categories,
        "preferred_durations_minutes": allowed_durations,
        "available_minutes": available_minutes,
        "communication_style": preference.companion_style,
    }
    tcm_focus_instruction = (
        "当前用户明确点击了「中式轻养生」（focus_tag=tcm_wellness）：suggestions[0] 与 agent_trace.intervention 必须给出 style_tag 为「中式轻养生」的 3~5 分钟穴位轻按、4-6 呼吸吐纳或晚间作息节律微调动作，优先于其他兴趣类别。"
        if focus_tag == "tcm_wellness"
        else ""
    )
    prompt = (
        "根据给出的脱敏结构化统计与感知信号，精炼返回 JSON 对象，结构严格如下："
        '{"observation": 字符串, "evidence": [字符串, ...], "uncertainty": 字符串, '
        '"suggestions": [{"title": 字符串, "category": 字符串, "duration_minutes": 整数, "rationale": 字符串, "style_tag": "中式轻养生"|"通用微行动"|"兴趣探索"}], '
        '"agent_trace": {"perception": {"alert_level": "normal"|"attention"|"burnout_alert", "headline": 字符串, "triggers": [字符串], "data_basis": 字符串}, '
        '"reasoning": {"headline": 字符串, "factors": [字符串]}, '
        '"intervention": {"micro_action_title": 字符串, "category": 字符串, "duration_minutes": 整数, "style_tag": "中式轻养生"|"通用微行动", "action_guide": 字符串, "earphone_script": 字符串, "pet_mood_hint": "calm"|"stressed"|"sleepy"|"energetic"|"spark", "pet_bubble": 字符串}}}。'
        "精炼输出：evidence 最多 4 条，suggestions 2~3 条，triggers 最多 3 条，factors 最多 3 条。"
        "所有文字使用面向大学生的自然中文，不要出现字段名或代码写法。"
        "注意 deep_sleep_change_pct 正数代表深睡增加、负数代表深睡减少，切勿把正数解读为下降；agent_trace.perception.alert_level 必须与 perception_signals.alert_level 保持一致。"
        "可适度融入轻量化生活节律或穴位放松微行动（如攒竹/太阳穴/内关/肩井轻柔按压、4-6 呼吸吐纳、晚间减屏泡脚），"
        "作为 style_tag=中式轻养生 的非医疗生活方式参考选项；严禁医学结论或宣称疗效。"
        f"{tcm_focus_instruction}"
        "earphone_script 控制在 45 字以内、温暖口语适合语音播报；pet_bubble 30 字以内；agent_trace.intervention.micro_action_title 必须与 suggestions[0].title 完全一致，且 earphone_script 和 pet_bubble 需围绕该动作展开。"
        "当 perception_signals.source_kind 为 demo 或 watch_simulated 时，请在 observation 与 agent_trace 中基于该演示/模拟信号给出前后一致的状态解读，并在 uncertainty 中说明当前基于演示/模拟数据、真实个人基线尚未建立。"
        "必须参考 learning_profile：避免推荐 deprioritized_categories 中的类别，优先结合 preferred_categories 和高亲和度 interest_preferences。"
        "只能使用允许的 category 和 duration。把用户自我报告与穿戴测量清楚区分；"
        "心率、睡眠、压力、Body Battery 不能直接推断情绪，不要夸大因果。"
        "数据不足时明确说无法判断，并给出低风险、可拒绝的小建议。不要输出身份信息。"
    )
    response = httpx.post(
        settings.llm_base_url.rstrip("/") + "/chat/completions",
        headers={"Authorization": f"Bearer {settings.llm_api_key}"},
        json={
            "model": settings.llm_model,
            "temperature": 0.2,
            "max_tokens": 720,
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
    if any(item.category not in allowed_categories or item.duration_minutes not in allowed_durations for item in generated.suggestions):
        raise ValueError("LLM output violates user preferences")
    trace_texts: list[str] = []
    if generated.agent_trace is not None:
        if generated.agent_trace.intervention.category not in allowed_categories:
            raise ValueError("LLM agent_trace violates muted categories")
        t = generated.agent_trace
        trace_texts = [
            t.perception.headline,
            *t.perception.triggers,
            t.reasoning.headline,
            *t.reasoning.factors,
            t.intervention.micro_action_title,
            t.intervention.action_guide,
            t.intervention.earphone_script,
            t.intervention.pet_bubble,
        ]
    all_text = " ".join(
        [generated.observation, generated.uncertainty, *generated.evidence, *trace_texts]
        + [f"{s.title} {s.rationale}" for s in generated.suggestions]
    )
    if _has_prohibited_medical_claim(all_text):
        raise ValueError("LLM output contains a medical claim")
    return generated


def _build_synced_intervention_copy(lead: SuggestionItem, alert_level: str) -> dict:
    """当最终采纳的首条建议与预设微行动不同时，同步生成匹配的播报词、操作指引与桌宠气泡。"""
    for item in TCM_WELLNESS_LIBRARY:
        if item["title"] == lead.title:
            return {
                "action_guide": item["guide"],
                "earphone_script": item["earphone_script"],
                "pet_bubble": item["pet_bubble"],
                "pet_mood_hint": item["pet_mood"],
            }

    short_title = lead.title[:48]
    dur = int(lead.duration_minutes)
    earphone_script = f"先按舒服的节奏来，不妨花 {dur} 分钟试试「{short_title}」，给自己一个轻松切换的小空档。"
    pet_bubble = f"花 {dur} 分钟试试「{short_title}」吧喵～"
    if _has_prohibited_medical_claim(earphone_script) or _has_prohibited_medical_claim(pet_bubble):
        earphone_script = f"先按舒服的节奏来，给自己留 {dur} 分钟轻松调整一下吧。"
        pet_bubble = f"给自己留 {dur} 分钟放松一下吧喵～"

    if lead.category == "movement" and alert_level == "normal":
        mood_hint = "energetic"
    elif lead.category == "study_break" and alert_level != "normal":
        mood_hint = "stressed"
    elif lead.category == "rest" and alert_level == "burnout_alert":
        mood_hint = "sleepy"
    else:
        mood_hint = "calm"

    return {
        "action_guide": lead.rationale,
        "earphone_script": earphone_script[:200],
        "pet_bubble": pet_bubble[:120],
        "pet_mood_hint": mood_hint,
    }


def generate_recommendation(
    db: Session,
    user: User,
    available_minutes: int | None = None,
    trigger_source: str = "manual",
    focus_tag: str = "auto",
    prefer_demo: bool = False,
) -> Recommendation:
    preference = get_or_create_preferences(db, user.id)
    local_tz = _local_tz(user)
    now = datetime.now(timezone.utc)
    today = now.astimezone(local_tz).date()
    context = _build_context(db, user, today)
    perception_signals = _build_perception_signals(
        db,
        user,
        today,
        trigger_source=trigger_source,
        prefer_demo=prefer_demo,
    )
    quiet = _in_quiet_hours(now, preference.quiet_hours or {}, local_tz)
    interactive_trigger = trigger_source in {"watch_anomaly", "today_card"}
    quiet_passive_block = quiet and not interactive_trigger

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
        perception_signals=perception_signals,
        focus_tag=focus_tag,
    )
    rule_trace = _build_rule_agent_trace(
        context,
        perception_signals,
        preference,
        top_interests=top_interests,
        available_minutes=available_minutes,
        focus_tag=focus_tag,
        quiet=quiet_passive_block,
    )
    if quiet and interactive_trigger:
        extra_factors = [
            *rule_trace.reasoning.factors[:5],
            "静默时段保护：已熔断外部模型调用，仅由本地规则响应主动操作",
        ]
        rule_trace = rule_trace.model_copy(
            update={"reasoning": rule_trace.reasoning.model_copy(update={"factors": extra_factors})}
        )
    final_trace = rule_trace
    used_fallback = True
    reason = "规则引擎生成；已结合近期状态、偏好与历史反馈，不作情绪猜测或医学结论。"
    if quiet_passive_block:
        insight.suggestions = []
        reason = "当前处于用户设置的静默时段；不调用外部模型，也不推送建议。"
    elif quiet and interactive_trigger:
        reason = "当前处于用户设置的静默时段；已暂停外部模型调用，仅由本地规则响应你的主动触发。"
    elif preference.allow_ai_analysis and settings.llm_api_key:
        try:
            insight = _call_llm(
                context,
                preference,
                available_minutes=available_minutes,
                perception_signals=perception_signals,
                focus_tag=focus_tag,
            )
            used_fallback = False
            if insight.agent_trace is not None:
                final_trace = insight.agent_trace.model_copy(
                    update={"mode": "llm", "disclaimer": COMPLIANCE_DISCLAIMER}
                )
            else:
                final_trace = rule_trace
            reason = "基于脱敏结构化统计与历史反馈画像生成；未向模型发送用户身份、原始记录、备注或原始设备载荷。"
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            logger.warning("Coaching model request fell back to rules (%s)", type(exc).__name__)
            final_trace = rule_trace
            reason = "外部模型暂不可用或输出未通过校验，已使用本地规则建议。"
    elif not preference.allow_ai_analysis:
        reason = "用户关闭了 AI 分析；仅使用本地规则生成建议。"
    elif not settings.llm_api_key:
        reason = "未配置 LLM API Key；仅使用本地规则生成建议。"

    # 若用户明确点击了「轻养生微行动」，确保首条建议与干预动作必定带「中式轻养生」标签
    if focus_tag == "tcm_wellness" and not quiet_passive_block:
        tcm_idx = next(
            (i for i, s in enumerate(insight.suggestions) if s.style_tag == "中式轻养生"),
            None,
        )
        if tcm_idx is not None and tcm_idx > 0:
            picked = insight.suggestions.pop(tcm_idx)
            insight.suggestions.insert(0, picked)
        elif tcm_idx is None:
            muted_set = set(preference.muted_categories or [])
            deprio_set = set((context.get("learning_profile") or {}).get("deprioritized_categories") or [])
            tcm_pick = _select_tcm_micro_action(
                perception_signals,
                muted_set,
                deprio_set,
                focus_tag="tcm_wellness",
                available_minutes=available_minutes,
            )
            if tcm_pick is not None:
                insight.suggestions.insert(
                    0,
                    SuggestionItem(
                        title=tcm_pick["title"],
                        category=tcm_pick["category"],
                        duration_minutes=tcm_pick["duration"],
                        rationale=tcm_pick["rationale"],
                        style_tag=tcm_pick["style_tag"],
                    ),
                )
                insight.suggestions = insight.suggestions[:3]

    # 对齐 LLM 可能偏离的 alert_level（例如回升剧本 0 项异常信号时不应误报熬夜负荷预警）
    expected_alert = perception_signals.get("alert_level", "normal")
    if final_trace.perception.alert_level != expected_alert:
        final_trace = final_trace.model_copy(
            update={
                "perception": final_trace.perception.model_copy(
                    update={"alert_level": expected_alert}
                )
            }
        )

    if insight.suggestions and not quiet_passive_block:
        lead = insight.suggestions[0]
        upd = {
            "micro_action_title": lead.title,
            "category": lead.category,
            "duration_minutes": lead.duration_minutes,
            "style_tag": lead.style_tag or final_trace.intervention.style_tag,
        }
        # 规则回退或模型未提供完整一致动作时，重生成匹配的播报词和桌宠气泡；
        # 若 LLM 已为同类别动作生成定制口语播报，仅对齐标题/时长而不覆盖定制文案
        llm_provided_trace = (not used_fallback) and (insight.agent_trace is not None)
        if lead.title != final_trace.intervention.micro_action_title and (
            not llm_provided_trace or lead.category != final_trace.intervention.category
        ):
            upd.update(
                _build_synced_intervention_copy(
                    lead,
                    final_trace.perception.alert_level,
                )
            )
        final_trace = final_trace.model_copy(
            update={"intervention": final_trace.intervention.model_copy(update=upd)}
        )

    # 演示剧本/手表模拟模式下，让 Recommendation 顶层摘要与 3 步推理保持语义一致，避免自相矛盾
    source_kind = perception_signals.get("source_kind")
    if used_fallback and not quiet_passive_block and source_kind in {"demo", "watch_simulated"}:
        tag = "【演示剧本感知】" if source_kind == "demo" else "【手表异常模拟】"
        top_triggers = "；".join(final_trace.perception.triggers[:3])
        insight.observation = (
            f"{tag}{final_trace.perception.headline}"
            + (f"（{top_triggers}）" if top_triggers else "")
            + "，已结合偏好与可用时长为你匹配低门槛微行动。"
        )
        merged_evidence: list[str] = []
        for ev in [
            *[f"{tag}{t}" for t in final_trace.perception.triggers[:3]],
            *insight.evidence,
        ]:
            if ev and ev not in merged_evidence:
                merged_evidence.append(ev)
        insight.evidence = merged_evidence[:8]
        if source_kind == "demo":
            insight.uncertainty = (
                "当前基于演示剧本数据（is_demo=True），真实穿戴数据不足以建立个人真实基线；"
                "仅作日常调节参考，不构成医疗诊断或医学判断。"
            )
        else:
            insight.uncertainty = (
                "当前基于手表异常模拟快照，真实穿戴数据不足以建立个人真实基线；"
                "仅作日常调节参考，不构成医疗诊断或医学判断。"
            )

    context_to_save = {**context, "_agent_trace": final_trace.model_dump()}

    record = Recommendation(
        user_id=user.id,
        context_snapshot=context_to_save,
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
