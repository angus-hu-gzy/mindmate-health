from datetime import datetime, timezone
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    """用户主表：所有个人健康、情绪、建议与兴趣数据均严格绑定 user_id。"""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    nickname: Mapped[str] = mapped_column(String(64), nullable=False)
    email: Mapped[str | None] = mapped_column(String(120), unique=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Shanghai", nullable=False)
    # 仅项目开发者本人账号可标记为 True，用于受限开启 Garmin Personal API 个人同步
    is_developer: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    preference: Mapped["UserPreference | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    import_batches: Mapped[list["DataImportBatch"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    wearable_metrics: Mapped[list["WearableMetric"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    wearable_samples: Mapped[list["WearableSample"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    activities: Mapped[list["Activity"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    mood_checkins: Mapped[list["MoodCheckin"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    interests: Mapped[list["Interest"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    recommendations: Mapped[list["Recommendation"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    action_records: Mapped[list["ActionRecord"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    feedbacks: Mapped[list["Feedback"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class UserPreference(Base):
    """用户偏好与自主授权表：支持控制 AI 陪伴风格、屏蔽建议类别与随时关闭分析。"""

    __tablename__ = "user_preferences"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    companion_style: Mapped[str] = mapped_column(
        String(32), default="gentle_practical", nullable=False
    )
    muted_categories: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    quiet_hours: Mapped[dict] = mapped_column(
        JSON, default=lambda: {"start": "23:30", "end": "07:30"}, nullable=False
    )
    preferred_durations: Mapped[list[int]] = mapped_column(
        JSON, default=lambda: [10, 20, 30], nullable=False
    )
    allow_ai_analysis: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    garmin_file_import_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    user: Mapped["User"] = relationship(back_populates="preference")
