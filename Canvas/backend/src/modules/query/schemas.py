"""The typed QueryPlan contract every planner must produce, and query-run results."""

from datetime import date
from typing import Any, Literal

from pydantic import Field

from src.core.schemas import ApiModel
from src.modules.apps.schemas import FilterOperator

TimeGrain = Literal["none", "day", "month", "quarter", "year"]
PlanAggregation = Literal["sum", "avg", "min", "max", "count", "count_null", "avg_ratio_pct"]
Intent = Literal[
    "create_visualization",
    "add_kpi",
    "add_table",
    "change_chart_type",
    "modify_query",
    "explain",
    "rename_widget",
    "help",
    "unsupported",
]

ID_PATTERN = r"^[a-z][a-z0-9_]{0,63}$"


class PlanFilter(ApiModel):
    dimension_id: str = Field(pattern=ID_PATTERN)
    operator: FilterOperator = "in"
    values: list[str] = Field(min_length=1, max_length=20)


class TimeRange(ApiModel):
    start: date
    end: date


class SortSpec(ApiModel):
    field: str = Field(pattern=ID_PATTERN)
    direction: Literal["asc", "desc"] = "asc"


class QueryPlan(ApiModel):
    request_id: str = Field(min_length=1, max_length=64)
    app_id: str = Field(pattern=r"^[a-z][a-z0-9_-]*$")
    dataset_id: str = Field(pattern=ID_PATTERN)
    metric_ids: list[str] = Field(min_length=1, max_length=6)
    dimension_ids: list[str] = Field(default_factory=list, max_length=2)
    filters: list[PlanFilter] = Field(default_factory=list, max_length=8)
    time_range: TimeRange
    time_grain: TimeGrain = "month"
    aggregation: PlanAggregation | None = None
    sort: list[SortSpec] = Field(default_factory=list, max_length=3)
    limit: int = Field(default=500, ge=1, le=1000)
    intent: Intent = "create_visualization"
    clarification_required: bool = False
    clarification_question: str | None = None


class ResultColumn(ApiModel):
    name: str
    label: str
    role: Literal["time", "dimension", "metric"]
    data_type: Literal["string", "number"]
    unit: str | None = None
    format: Literal["text", "number", "integer", "percent", "currency"] = "text"


class QueryResult(ApiModel):
    query_run_id: str
    columns: list[ResultColumn]
    rows: list[list[Any]]
    row_count: int
    truncated: bool
    null_counts: dict[str, int]
    unit: str | None
    warnings: list[str]


class CompiledQuery(ApiModel):
    sql: str
    params: dict[str, Any]
    fingerprint: str
    output_columns: list[str]


class QueryExecution(ApiModel):
    query_plan: QueryPlan
    compiled: CompiledQuery
    result: QueryResult
    duration_ms: float
    stage_ms: dict[str, float] = Field(default_factory=dict)
    assumptions: list[str] = Field(default_factory=list)


class QueryRunRequest(ApiModel):
    query_plan: QueryPlan
