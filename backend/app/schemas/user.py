from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class UserRegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(..., min_length=6, max_length=128)
    nickname: str = Field(..., min_length=1, max_length=64)
    email: str | None = Field(default=None, max_length=120)
    timezone: str = Field(default="Asia/Shanghai", max_length=64)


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
    companion_style: str | None = Field(default=None, max_length=32)
    muted_categories: list[str] | None = None
    quiet_hours: dict[str, str] | None = None
    preferred_durations: list[int] | None = None
    allow_ai_analysis: bool | None = None
    garmin_file_import_enabled: bool | None = None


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
