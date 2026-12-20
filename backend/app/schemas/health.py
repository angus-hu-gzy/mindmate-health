from datetime import date, datetime
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field


DemoScenario = Literal["default", "exam_burnout", "recovery_progress"]


class ImportBatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    source: str
    file_name: str | None
    status: str
    total_records: int
    inserted_count: int
    updated_count: int
    skipped_count: int
    error_count: int
    error_summary: list[dict]
    is_demo: bool
    started_at: datetime
    completed_at: datetime | None


class WearableMetricResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    metric_date: date
    sleep_minutes: int | None
    sleep_score: int | None
    deep_sleep_minutes: int | None
    light_sleep_minutes: int | None
    rem_sleep_minutes: int | None
    resting_hr: int | None
    avg_hr: int | None
    steps: int | None
    body_battery_high: int | None
    body_battery_low: int | None
    body_battery_current: int | None
    stress_avg: int | None
    source: str
    is_demo: bool
    measured_at: datetime
    synced_at: datetime
    missing_fields: list[str]


class WearableSampleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    sample_type: str
    sample_time: datetime
    value_num: float | None
    value_text: str | None
    unit: str | None
    source: str
    is_demo: bool
    measured_at: datetime
    synced_at: datetime


class ActivityCreateRequest(BaseModel):
    idempotency_key: str | None = Field(default=None, max_length=128)
    activity_type: str = Field(..., min_length=1, max_length=64)
    title: str = Field(..., min_length=1, max_length=160)
    started_at: datetime
    ended_at: datetime | None = None
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    avg_hr: int | None = Field(default=None, ge=30, le=240)
    calories: int | None = Field(default=None, ge=0, le=10000)
    notes: str | None = Field(default=None, max_length=1000)


class ActivityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    external_id: str | None
    idempotency_key: str | None
    activity_type: str
    title: str
    started_at: datetime
    ended_at: datetime | None
    duration_minutes: int | None
    avg_hr: int | None
    calories: int | None
    notes: str | None
    source: str
    is_demo: bool
    measured_at: datetime
    synced_at: datetime


class MoodCheckinCreateRequest(BaseModel):
    checked_at: datetime | None = None
    energy_level: int = Field(..., ge=1, le=5)
    mood_valence: int = Field(..., ge=1, le=5)
    stress_feeling: int | None = Field(default=None, ge=1, le=5)
    mood_tags: list[Annotated[str, Field(max_length=40)]] = Field(default_factory=list, max_length=20)
    note: str | None = Field(default=None, max_length=1000)
    context_activity_id: str | None = None


class MoodCheckinResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    checked_at: datetime
    energy_level: int
    mood_valence: int
    stress_feeling: int | None
    mood_tags: list[str]
    note: str | None
    context_activity_id: str | None
    source: str
    is_demo: bool
    measured_at: datetime
    synced_at: datetime


class BaselineSummaryResponse(BaseModel):
    window_days: int
    sample_days: int
    avg_sleep_minutes: float | None
    avg_resting_hr: float | None
    avg_steps: float | None
    avg_body_battery_high: float | None
    avg_stress: float | None


class CompletenessSummary(BaseModel):
    valid_real_days: int
    demo_days: int
    real_checkin_count: int
    min_required_days: int
    baseline_ready: bool
    status: str
    message: str


class BodyMeasurementCreateRequest(BaseModel):
    weight_kg: float | None = Field(default=None, ge=25.0, le=250.0)
    body_fat_pct: float | None = Field(default=None, ge=3.0, le=65.0)
    measured_at: datetime | None = None
    note: str | None = Field(default=None, max_length=200)


class BodyMeasurementResponse(BaseModel):
    measured_at: datetime
    weight_kg: float | None = None
    body_fat_pct: float | None = None
    source: str = "manual"
    is_demo: bool = False
    note: str | None = None


class WellnessDimensionScore(BaseModel):
    key: str
    label: str
    base_weight_pct: int
    effective_weight_pct: int
    score: int | None = None
    available: bool
    basis: str


class WellnessScoreSummary(BaseModel):
    total_score: int | None = None
    level: str
    is_demo_based: bool
    available_dimensions: int
    total_dimensions: int = 4
    formula_note: str
    disclaimer: str
    dimensions: list[WellnessDimensionScore] = Field(default_factory=list)


class SparkDayItem(BaseModel):
    date: date
    weekday_label: str
    lit: bool
    is_today: bool = False
    bridged_by_shield: bool = False


class SparkSummaryResponse(BaseModel):
    current_streak: int
    longest_streak: int
    lit_today: bool
    shields_available: int
    total_lit_days: int
    stage_label: str
    encouragement: str
    recent_7d: list[SparkDayItem] = Field(default_factory=list)


class TodayStatusResponse(BaseModel):
    target_date: date
    completeness: CompletenessSummary
    latest_metric: WearableMetricResponse | None
    recent_samples: list[WearableSampleResponse]
    baseline_7d: BaselineSummaryResponse | None
    timeline_activities: list[ActivityResponse]
    mood_checkins: list[MoodCheckinResponse]
    has_demo_data: bool
    wellness_score: WellnessScoreSummary | None = None
    latest_body_measurement: BodyMeasurementResponse | None = None
    spark: SparkSummaryResponse | None = None


class DemoSeedRequest(BaseModel):
    scenario: DemoScenario = "default"


class DemoSeedResponse(BaseModel):
    is_demo: bool = True
    source: str = "demo"
    scenario: str = "default"
    seeded_metrics: int
    seeded_samples: int
    seeded_activities: int
    seeded_checkins: int
    message: str


class DemoClearResponse(BaseModel):
    cleared: bool
    deleted_metrics: int
    deleted_samples: int
    deleted_activities: int
    deleted_checkins: int
    deleted_batches: int
