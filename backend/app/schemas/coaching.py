from datetime import datetime
from typing import Literal

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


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
    duration_minutes: int = Field(ge=3, le=120)
    rationale: str = Field(min_length=1, max_length=300)
    style_tag: str | None = Field(default=None, max_length=40)


class AgentPerceptionStep(BaseModel):
    alert_level: Literal["normal", "attention", "burnout_alert"] = "normal"
    headline: str = Field(min_length=1, max_length=160)
    triggers: list[str] = Field(default_factory=list, max_length=8)
    data_basis: str = Field(min_length=1, max_length=240)


class AgentReasoningStep(BaseModel):
    headline: str = Field(min_length=1, max_length=160)
    factors: list[str] = Field(default_factory=list, max_length=8)


class AgentInterventionStep(BaseModel):
    micro_action_title: str = Field(min_length=1, max_length=120)
    category: SuggestionCategory = "rest"
    duration_minutes: int = Field(ge=3, le=120)
    style_tag: str = Field(default="通用微行动", max_length=40)
    action_guide: str = Field(min_length=1, max_length=300)
    earphone_script: str = Field(min_length=1, max_length=220)
    pet_mood_hint: Literal["calm", "stressed", "sleepy", "energetic", "spark"] = "calm"
    pet_bubble: str = Field(min_length=1, max_length=120)


class AgentTrace(BaseModel):
    mode: Literal["llm", "rules"] = "rules"
    perception: AgentPerceptionStep
    reasoning: AgentReasoningStep
    intervention: AgentInterventionStep
    disclaimer: str = "仅作日常健康生活方式与自我调节参考，不构成医疗诊断或治疗建议。"


class GeneratedInsight(BaseModel):
    observation: str = Field(min_length=1, max_length=1000)
    evidence: list[str] = Field(default_factory=list, max_length=8)
    uncertainty: str = Field(min_length=1, max_length=500)
    suggestions: list[SuggestionItem] = Field(default_factory=list, max_length=5)
    agent_trace: AgentTrace | None = None

    @field_validator("evidence", mode="before")
    @classmethod
    def coerce_evidence(cls, value):
        """兼容模型把 evidence 返回成一整段字符串的情况：按句号/分号/换行拆分。"""
        if isinstance(value, str):
            parts = [p.strip(" ；;。\n") for p in re.split(r"[。；;\n]+", value)]
            return [p for p in parts if p][:8]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()][:8]
        return value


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
    agent_trace: AgentTrace | None = None


class RecommendationGenerateRequest(BaseModel):
    available_minutes: int | None = Field(default=None, ge=3, le=120)
    trigger_source: Literal["manual", "watch_anomaly", "today_card"] = "manual"
    focus_tag: Literal["auto", "tcm_wellness", "movement", "rest", "creative"] = "auto"
    prefer_demo: bool = False


class RecommendationDecisionRequest(BaseModel):
    decision: Literal["accepted", "modified", "rejected"]
    suggestion_index: int | None = Field(default=None, ge=0, le=4)
    modified_title: str | None = Field(default=None, min_length=1, max_length=120)
    modified_duration_minutes: int | None = Field(default=None, ge=3, le=120)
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


class CompanionTTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=600)
    voice: str = Field(default="zh-CN-XiaoxiaoNeural", max_length=80)
