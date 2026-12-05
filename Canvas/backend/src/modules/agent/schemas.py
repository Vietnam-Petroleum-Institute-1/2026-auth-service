from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from src.core.schemas import ApiModel
from src.modules.planner.schemas import ConversationContext, TraceEntry
from src.modules.query.schemas import Intent, QueryPlan, QueryResult
from src.modules.visualization.schemas import WidgetSpec

RunStatus = Literal["completed", "needs_clarification", "failed"]


class AgentRunRequest(ApiModel):
    prompt: str = Field(min_length=1, max_length=1000)
    canvas_id: str | None = Field(default=None, max_length=32)
    context: ConversationContext = Field(default_factory=ConversationContext)


class Clarification(ApiModel):
    code: str
    question: str
    choices: list[str] = Field(default_factory=list)


class StageTiming(ApiModel):
    stage: str
    duration_ms: float
    status: Literal["ok", "skipped", "error"] = "ok"
    detail: str | None = None


class QueryTrace(ApiModel):
    query_plan: QueryPlan
    sql: str | None
    params: dict[str, Any] = Field(default_factory=dict)
    fingerprint: str | None = None
    row_count: int = 0
    duration_ms: float = 0
    reused_result: bool = False
    widget_ids: list[str] = Field(default_factory=list)


class AgentRunResponse(ApiModel):
    run_id: str
    request_id: str
    status: RunStatus
    intent: Intent
    provider_mode: str
    message: str
    assumptions: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    clarification: Clarification | None = None
    widgets_created: list[WidgetSpec] = Field(default_factory=list)
    widgets_updated: list[WidgetSpec] = Field(default_factory=list)
    results: dict[str, QueryResult] = Field(default_factory=dict)
    queries: list[QueryTrace] = Field(default_factory=list)
    mapping: dict[str, list[str]] = Field(default_factory=dict)
    trace: list[TraceEntry] = Field(default_factory=list)
    stages: list[StageTiming] = Field(default_factory=list)
    duration_ms: float = 0


class AgentRunSummary(ApiModel):
    run_id: str
    request_id: str
    prompt: str
    intent: str
    status: str
    provider_mode: str
    error_code: str | None
    row_count: int
    widget_count: int
    duration_ms: float
    created_at: datetime


class AgentRunDetail(AgentRunSummary):
    trace: dict[str, Any]
