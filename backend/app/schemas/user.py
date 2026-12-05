from datetime import datetime, time
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pydantic import BaseModel, ConfigDict, Field, field_validator


class UserRegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(..., min_length=6, max_length=128)
    nickname: str = Field(..., min_length=1, max_length=64)
    email: str | None = Field(default=None, max_length=120)
    timezone: str = Field(default="Asia/Shanghai", max_length=64)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, TypeError) as exc:
            raise ValueError("timezone 必须是有效的 IANA 时区名称") from exc
        return value


class UserLoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    username: str
    nickname: str
    email: str | None
    timezone: str
    is_developer: bool
    created_at: datetime


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class UserPreferenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: str
    companion_style: str
    muted_categories: list[str]
    quiet_hours: dict[str, str]
    preferred_durations: list[int]
    allow_ai_analysis: bool
    garmin_file_import_enabled: bool
    updated_at: datetime


class UserPreferenceUpdateRequest(BaseModel):
    companion_style: Literal["gentle_practical", "quiet_minimal", "playful_coach"] | None = None
    muted_categories: list[str] | None = Field(default=None, max_length=20)
    quiet_hours: dict[str, str] | None = None
    preferred_durations: list[int] | None = Field(default=None, min_length=1, max_length=10)
    allow_ai_analysis: bool | None = None
    garmin_file_import_enabled: bool | None = None

    @field_validator("quiet_hours")
    @classmethod
    def validate_quiet_hours(cls, value: dict[str, str] | None) -> dict[str, str] | None:
        if value is None:
            return value
        if set(value) != {"start", "end"}:
            raise ValueError("quiet_hours 只能包含 start 和 end")
        for clock in value.values():
            try:
                parsed = time.fromisoformat(clock)
            except (TypeError, ValueError) as exc:
                raise ValueError("静默时间必须为 HH:MM") from exc
            if parsed.tzinfo is not None or parsed.second or len(clock) != 5:
                raise ValueError("静默时间必须为 HH:MM")
        return value

    @field_validator("preferred_durations")
    @classmethod
    def validate_preferred_durations(cls, value: list[int] | None) -> list[int] | None:
        if value is not None and any(isinstance(item, bool) or not 5 <= item <= 120 for item in value):
            raise ValueError("建议时长必须在 5 到 120 分钟之间")
        return value


class CompletenessResponse(BaseModel):
    valid_real_days: int
    demo_days: int
    real_checkin_count: int
    min_required_days: int
    baseline_ready: bool
    status: str
    message: str


class DeleteAccountResponse(BaseModel):
    deleted: bool
    user_id: str
    cleared_database: bool
    cleared_uploads: bool
    cleared_cache: bool
    cleared_credentials: bool
