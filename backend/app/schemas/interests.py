from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

InterestCategory = Literal[
    "movement",
    "creative",
    "mindfulness",
    "social",
    "learning",
    "outdoors",
    "other",
]
InterestStatus = Literal["active", "paused", "archived"]
RecoveryEffect = Literal["recharged", "neutral", "drained"]


class InterestCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    category: InterestCategory = "other"
    origin: Literal["user_added", "ai_suggested", "preset"] = "user_added"


class InterestUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    category: InterestCategory | None = None
    status: InterestStatus | None = None


class InterestTryRequest(BaseModel):
    actual_minutes: int = Field(default=20, ge=1, le=480)
    pleasure_score: int = Field(ge=1, le=5)
    engagement_score: int = Field(ge=1, le=5)
    recovery_effect: RecoveryEffect = "recharged"
    would_repeat: bool = True
    comment: str | None = Field(default=None, max_length=500)


class InterestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    category: str
    origin: str
    affinity_score: float
    try_count: int
    avg_pleasure: float | None = None
    avg_engagement: float | None = None
    status: str
    last_tried_at: datetime | None = None
    created_at: datetime


class InterestTryResponse(BaseModel):
    interest: InterestResponse
    action_record_id: str
    feedback_id: str
    previous_affinity: float
    affinity_delta: float


class InterestSuggestionItem(BaseModel):
    kind: Literal["favorite", "revisit", "new_idea"]
    name: str
    category: str
    reason: str
    interest_id: str | None = None
    affinity_score: float | None = None
    suggested_minutes: int = 20


class InterestSuggestionsResponse(BaseModel):
    context_note: str
    suggestions: list[InterestSuggestionItem] = Field(default_factory=list)
    presets: list[dict] = Field(default_factory=list)
