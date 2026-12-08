from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


SuggestionCategory = Literal[
    "rest",
    "movement",
    "study_break",
    "social",
    "self_checkin",
    "creative",
]


class SuggestionItem(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    category: SuggestionCategory
    duration_minutes: int = Field(ge=5, le=120)
    rationale: str = Field(min_length=1, max_length=300)


class GeneratedInsight(BaseModel):
    observation: str = Field(min_length=1, max_length=1000)
    evidence: list[str] = Field(default_factory=list, max_length=8)
    uncertainty: str = Field(min_length=1, max_length=500)
    suggestions: list[SuggestionItem] = Field(default_factory=list, max_length=5)


class RecommendationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    created_at: datetime
    observation: str
    evidence: list[str]
    uncertainty: str
    suggestions: list[dict]
    reason: str
    status: str
    user_modified_data: dict | None
    reject_reason: str | None
    is_fallback: bool


class RecommendationDecisionRequest(BaseModel):
    decision: Literal["accepted", "modified", "rejected"]
    suggestion_index: int | None = Field(default=None, ge=0, le=4)
    modified_title: str | None = Field(default=None, min_length=1, max_length=120)
    modified_duration_minutes: int | None = Field(default=None, ge=5, le=120)
    reject_reason: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_decision_fields(self):
        if self.decision in {"accepted", "modified"} and self.suggestion_index is None:
            raise ValueError("接受或修改建议时必须指定 suggestion_index")
        if self.decision == "modified" and not (
            self.modified_title or self.modified_duration_minutes
        ):
            raise ValueError("修改建议时必须提供修改后的标题或时长")
        return self


class FeedbackCreateRequest(BaseModel):
    recommendation_id: str
    pleasure_score: int = Field(ge=1, le=5)
    engagement_score: int = Field(ge=1, le=5)
    recovery_effect: Literal["helped", "neutral", "worse"]
    would_repeat: bool
    comment: str | None = Field(default=None, max_length=1000)


class FeedbackResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    recommendation_id: str | None
    pleasure_score: int
    engagement_score: int
    recovery_effect: str
    would_repeat: bool
    comment: str | None
    created_at: datetime


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=600)


class CompanionChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)
    history: list[ChatTurn] = Field(default_factory=list, max_length=10)
    mode: Literal["text", "earphone_brief"] = "text"


class CompanionChatResponse(BaseModel):
    reply: str
    follow_up_question: str
    suggested_actions: list[SuggestionItem] = Field(default_factory=list)
    source: Literal["llm", "local_companion"]
    evidence_used: list[str] = Field(default_factory=list)
    device_mode: Literal["text", "earphone_brief"] = "text"
