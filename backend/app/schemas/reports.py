from datetime import date

from pydantic import BaseModel, Field


class DailyReportPoint(BaseModel):
    date: date
    sleep_hours: float | None = None
    sleep_score: int | None = None
    stress_avg: int | None = None
    resting_hr: int | None = None
    steps: int | None = None
    body_battery_high: int | None = None
    mood_valence: float | None = None
    energy_level: float | None = None
    activity_minutes: int = 0
    activity_count: int = 0


class ActivityCorrelationItem(BaseModel):
    activity_type: str
    count: int
    total_minutes: int
    avg_mood: float | None = None
    avg_energy: float | None = None
    avg_stress: float | None = None
    mood_delta: float | None = None
    insight: str


class InterestHighlightItem(BaseModel):
    id: str
    name: str
    category: str
    affinity_score: float
    try_count: int
    avg_pleasure: float | None = None
    avg_engagement: float | None = None


class ReportSummaryKPIs(BaseModel):
    avg_sleep_hours: float | None = None
    avg_stress: float | None = None
    avg_resting_hr: float | None = None
    avg_steps: int | None = None
    avg_mood: float | None = None
    avg_energy: float | None = None
    total_activity_minutes: int = 0
    activity_count: int = 0
    checkin_count: int = 0
    interest_try_count: int = 0


class WeeklyReportResponse(BaseModel):
    days: int
    start_date: date
    end_date: date
    is_demo_data: bool
    real_days: int
    data_notice: str
    summary: ReportSummaryKPIs
    daily_series: list[DailyReportPoint] = Field(default_factory=list)
    activity_correlations: list[ActivityCorrelationItem] = Field(default_factory=list)
    interest_highlights: list[InterestHighlightItem] = Field(default_factory=list)
    key_findings: list[str] = Field(default_factory=list)
