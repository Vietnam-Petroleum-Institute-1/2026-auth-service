"""Widget specification: the only thing the frontend renders. Data, never code."""

from datetime import datetime
from typing import Literal

from pydantic import Field

from src.core.schemas import ApiModel
from src.modules.query.schemas import PlanFilter, QueryPlan

ChartType = Literal["line", "area", "bar", "stacked_bar", "horizontal_bar", "combo", "pie", "donut"]
ComponentType = Literal[
    "line",
    "area",
    "bar",
    "stacked_bar",
    "horizontal_bar",
    "combo",
    "pie",
    "donut",
    "kpi",
    "table",
    "insight",
]
CHART_TYPES: tuple[str, ...] = (
    "line",
    "area",
    "bar",
    "stacked_bar",
    "horizontal_bar",
    "combo",
    "pie",
    "donut",
)
Interaction = Literal["refresh", "change_type", "filter", "explain", "duplicate", "delete"]


class WidgetLayout(ApiModel):
    x: float
    y: float
    w: float = Field(ge=160, le=2400)
    h: float = Field(ge=100, le=1600)


class SourceInfo(ApiModel):
    app_id: str
    dataset_id: str
    query_run_id: str | None
    sql_fingerprint: str | None
    planner_mode: str
    generated_at: datetime


class KpiConfig(ApiModel):
    value_field: str
    comparison_field: str | None = None
    comparison_label: str | None = None


class InsightContent(ApiModel):
    headline: str
    bullets: list[str]
    tone: Literal["neutral", "positive", "negative"] = "neutral"


class WidgetSpec(ApiModel):
    widget_id: str = Field(pattern=r"^w_[a-z0-9]{6,32}$")
    component_type: ComponentType
    title: str = Field(min_length=1, max_length=160)
    subtitle: str | None = Field(default=None, max_length=240)
    dataset_ref: str | None = None
    x_field: str | None = None
    y_fields: list[str] = Field(default_factory=list, max_length=6)
    series_field: str | None = None
    secondary_y_fields: list[str] = Field(default_factory=list, max_length=3)
    unit: str | None = None
    filters: list[PlanFilter] = Field(default_factory=list)
    filter_labels: list[str] = Field(default_factory=list)
    layout: WidgetLayout
    interactions: list[Interaction] = Field(default_factory=list)
    source_info: SourceInfo
    query_plan: QueryPlan | None = None
    kpi: KpiConfig | None = None
    insight: InsightContent | None = None
