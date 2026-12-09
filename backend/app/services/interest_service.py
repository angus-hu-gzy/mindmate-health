from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.coaching import ActionRecord, Feedback, Interest
from app.models.health import MoodCheckin
from app.models.user import User
from app.schemas.interests import (
    InterestCreateRequest,
    InterestResponse,
    InterestSuggestionItem,
    InterestSuggestionsResponse,
    InterestTryRequest,
    InterestTryResponse,
    InterestUpdateRequest,
)

STARTER_PRESETS: list[dict] = [
    {"name": "校园慢跑", "category": "movement", "suggested_minutes": 25},
    {"name": "轻音乐冥想", "category": "mindfulness", "suggested_minutes": 10},
    {"name": "黄昏散步摄影", "category": "outdoors", "suggested_minutes": 20},
    {"name": "手账与涂鸦", "category": "creative", "suggested_minutes": 20},
    {"name": "咖啡馆闲读", "category": "learning", "suggested_minutes": 30},
    {"name": "羽毛球/飞盘社交", "category": "social", "suggested_minutes": 40},
]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def list_interests(db: Session, user_id: str, include_archived: bool = False) -> list[Interest]:
    query = db.query(Interest).filter(Interest.user_id == user_id)
    if not include_archived:
        query = query.filter(Interest.status != "archived")
    return (
        query.order_by(Interest.affinity_score.desc(), Interest.try_count.desc(), Interest.created_at.desc())
        .all()
    )


def create_interest(db: Session, user_id: str, payload: InterestCreateRequest) -> Interest:
    clean_name = payload.name.strip()
    if not clean_name:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="兴趣名称不能为空")

    existing = (
        db.query(Interest)
        .filter(Interest.user_id == user_id, Interest.name == clean_name)
        .first()
    )
    if existing:
        if existing.status == "archived":
            existing.status = "active"
            existing.category = payload.category
            db.commit()
            db.refresh(existing)
            return existing
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="该兴趣已在你的探索列表中")

    interest = Interest(
        user_id=user_id,
        name=clean_name,
        category=payload.category,
        origin=payload.origin,
        affinity_score=0.5,
        try_count=0,
        status="active",
    )
    db.add(interest)
    db.commit()
    db.refresh(interest)
    return interest


def update_interest(
    db: Session, user_id: str, interest_id: str, payload: InterestUpdateRequest
) -> Interest:
    interest = (
        db.query(Interest)
        .filter(Interest.id == interest_id, Interest.user_id == user_id)
        .first()
    )
    if not interest:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到对应兴趣项")

    if payload.name is not None:
        clean_name = payload.name.strip()
        if not clean_name:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="兴趣名称不能为空")
        interest.name = clean_name
    if payload.category is not None:
        interest.category = payload.category
    if payload.status is not None:
        interest.status = payload.status

    db.commit()
    db.refresh(interest)
    return interest


def delete_interest(db: Session, user_id: str, interest_id: str) -> None:
    interest = (
        db.query(Interest)
        .filter(Interest.id == interest_id, Interest.user_id == user_id)
        .first()
    )
    if not interest:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到对应兴趣项")
    db.delete(interest)
    db.commit()


def record_interest_try(
    db: Session, user_id: str, interest_id: str, payload: InterestTryRequest
) -> InterestTryResponse:
    interest = (
        db.query(Interest)
        .filter(Interest.id == interest_id, Interest.user_id == user_id)
        .first()
    )
    if not interest:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到对应兴趣项")

    now = _utc_now()
    action = ActionRecord(
        user_id=user_id,
        interest_id=interest.id,
        title=interest.name,
        category=interest.category,
        planned_minutes=payload.actual_minutes,
        actual_minutes=payload.actual_minutes,
        status="completed",
        started_at=now - timedelta(minutes=payload.actual_minutes),
        completed_at=now,
    )
    db.add(action)
    db.flush()

    feedback = Feedback(
        user_id=user_id,
        action_record_id=action.id,
        pleasure_score=payload.pleasure_score,
        engagement_score=payload.engagement_score,
        recovery_effect=payload.recovery_effect,
        would_repeat=payload.would_repeat,
        comment=payload.comment,
    )
    db.add(feedback)
    db.flush()

    prev_count = interest.try_count
    new_count = prev_count + 1
    prev_affinity = float(interest.affinity_score)

    interest.avg_pleasure = round(
        ((interest.avg_pleasure or 0.0) * prev_count + payload.pleasure_score) / new_count, 2
    )
    interest.avg_engagement = round(
        ((interest.avg_engagement or 0.0) * prev_count + payload.engagement_score) / new_count, 2
    )
    interest.try_count = new_count
    interest.last_tried_at = now
    if interest.status == "paused":
        interest.status = "active"

    # 基于快乐感(55%) + 投入感(45%) + 恢复感与复试意愿动态演化亲和度
    session_norm = ((payload.pleasure_score * 0.55 + payload.engagement_score * 0.45) - 1.0) / 4.0
    recovery_adj = {"recharged": 0.08, "neutral": 0.0, "drained": -0.08}[payload.recovery_effect]
    repeat_adj = 0.04 if payload.would_repeat else -0.10
    target_score = max(0.0, min(1.0, session_norm + recovery_adj + repeat_adj))
    new_affinity = round(max(0.05, min(0.99, prev_affinity * 0.6 + target_score * 0.4)), 3)
    interest.affinity_score = new_affinity

    db.commit()
    db.refresh(interest)

    return InterestTryResponse(
        interest=InterestResponse.model_validate(interest),
        action_record_id=action.id,
        feedback_id=feedback.id,
        previous_affinity=round(prev_affinity, 3),
        affinity_delta=round(new_affinity - prev_affinity, 3),
    )


def get_interest_suggestions(db: Session, user: User) -> InterestSuggestionsResponse:
    active_interests = (
        db.query(Interest)
        .filter(Interest.user_id == user.id, Interest.status == "active")
        .order_by(Interest.affinity_score.desc(), Interest.try_count.desc())
        .all()
    )
    all_names = {
        row.name
        for row in db.query(Interest.name).filter(Interest.user_id == user.id).all()
    }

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

    low_energy = bool(
        latest_checkin
        and (
            latest_checkin.energy_level <= 2
            or (latest_checkin.stress_feeling is not None and latest_checkin.stress_feeling >= 4)
        )
    )

    if low_energy:
        context_note = "结合最近一次主观打卡，你当前精力偏低或紧绷感偏高，优先推荐低门槛、偏恢复感的轻度兴趣。"
    elif latest_checkin:
        context_note = "结合你近期的兴趣亲和度与主观状态，推荐兼顾高愉悦体验与新鲜探索的组合。"
    else:
        context_note = "尚未检测到近期主观打卡，以下基于你的兴趣亲和度与探索频次生成推荐。"

    suggestions: list[InterestSuggestionItem] = []
    used_ids: set[str] = set()

    # 1. 高亲和恢复项
    if active_interests:
        preferred_pool = (
            [i for i in active_interests if i.category in {"mindfulness", "outdoors", "creative"}]
            if low_energy
            else active_interests
        )
        favorite = preferred_pool[0] if preferred_pool else active_interests[0]
        used_ids.add(favorite.id)
        suggestions.append(
            InterestSuggestionItem(
                kind="favorite",
                name=favorite.name,
                category=favorite.category,
                interest_id=favorite.id,
                affinity_score=favorite.affinity_score,
                suggested_minutes=15 if low_energy else 25,
                reason=(
                    f"当前亲和度 {round(favorite.affinity_score * 100)}%，"
                    + (
                        f"历史平均快乐感 {favorite.avg_pleasure}/5、投入感 {favorite.avg_engagement}/5。"
                        if favorite.try_count > 0
                        else "适合用来快速建立正向反馈循环。"
                    )
                ),
            )
        )

    # 2. 待探索 / 久未尝试项
    stale_cutoff = _utc_now() - timedelta(days=5)
    revisit_candidates = [
        i
        for i in active_interests
        if i.id not in used_ids
        and (i.try_count == 0 or (i.last_tried_at is not None and i.last_tried_at < stale_cutoff))
    ]
    if revisit_candidates:
        pick = revisit_candidates[0]
        used_ids.add(pick.id)
        suggestions.append(
            InterestSuggestionItem(
                kind="revisit",
                name=pick.name,
                category=pick.category,
                interest_id=pick.id,
                affinity_score=pick.affinity_score,
                suggested_minutes=15,
                reason=(
                    "尚未记录过体验，做一次 15 分钟小尝试即可校准它的真实亲和度。"
                    if pick.try_count == 0
                    else "已经超过 5 天没尝试了，重新体验一次看看感受是否变化。"
                ),
            )
        )

    # 3. 新鲜灵感推荐（尚未加入列表的预设）
    for preset in STARTER_PRESETS:
        if preset["name"] not in all_names:
            suggestions.append(
                InterestSuggestionItem(
                    kind="new_idea",
                    name=preset["name"],
                    category=preset["category"],
                    suggested_minutes=preset["suggested_minutes"],
                    reason="适合大学生课余的轻量化探索项目，可一键加入列表并记录反馈。",
                )
            )
            if len(suggestions) >= 3:
                break

    return InterestSuggestionsResponse(
        context_note=context_note,
        suggestions=suggestions,
        presets=STARTER_PRESETS,
    )
