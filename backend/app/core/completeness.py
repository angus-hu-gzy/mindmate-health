from dataclasses import dataclass
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.models.health import MoodCheckin, WearableMetric


@dataclass
class DataCompletenessReport:
    """数据完整度评估结果：有效数据不足时阻止生成虚假基线或确定性结论。"""

    valid_real_days: int
    demo_days: int
    real_checkin_count: int
    min_required_days: int
    baseline_ready: bool
    status: str
    message: str


def evaluate_data_completeness(db: Session, user_id: str) -> DataCompletenessReport:
    """
    评估指定用户的真实数据完整度。
    规则：仅统计 is_demo == False 的真实穿戴天数，演示数据绝不计入个人真实基线。
    """
    valid_real_days = (
        db.query(func.count(func.distinct(WearableMetric.metric_date)))
        .filter(
            WearableMetric.user_id == user_id,
            WearableMetric.is_demo.is_(False),
        )
        .scalar()
        or 0
    )

    demo_days = (
        db.query(func.count(func.distinct(WearableMetric.metric_date)))
        .filter(
            WearableMetric.user_id == user_id,
            WearableMetric.is_demo.is_(True),
        )
        .scalar()
        or 0
    )

    real_checkin_count = (
        db.query(func.count(MoodCheckin.id))
        .filter(
            MoodCheckin.user_id == user_id,
            MoodCheckin.is_demo.is_(False),
        )
        .scalar()
        or 0
    )

    min_days = settings.min_baseline_valid_days
    baseline_ready = valid_real_days >= min_days

    if valid_real_days == 0:
        status = "no_real_data"
        message = (
            f"暂无真实穿戴数据（演示数据天数：{demo_days}）。"
            "当前不能计算个人生理基线，仅可查看已有记录或导入 Garmin 数据。"
        )
    elif not baseline_ready:
        status = "insufficient_data"
        message = (
            f"当前仅有 {valid_real_days} 天真实穿戴数据，低于个人基线最低要求（{min_days} 天）。"
            "暂不生成个人基线对比与确定性趋势结论。"
        )
    else:
        status = "ready"
        message = f"已累计 {valid_real_days} 天真实穿戴数据，满足个人基线分析最低要求。"

    return DataCompletenessReport(
        valid_real_days=valid_real_days,
        demo_days=demo_days,
        real_checkin_count=real_checkin_count,
        min_required_days=min_days,
        baseline_ready=baseline_ready,
        status=status,
        message=message,
    )
