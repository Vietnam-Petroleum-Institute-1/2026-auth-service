from typing import Literal

from pydantic import Field

from src.core.schemas import ApiModel
from src.modules.query.schemas import Intent, QueryPlan
from src.modules.visualization.schemas import WidgetSpec


class CanvasPoint(ApiModel):
    x: float
    y: float


class ConversationContext(ApiModel):
    """What the canvas tells the planner. Plans inside widgets are re-validated server-side."""

    selected_widget_id: str | None = None
    widgets: list[WidgetSpec] = Field(default_factory=list, max_length=60)
    row_counts: dict[str, int] = Field(default_factory=dict)
    last_query_plan: QueryPlan | None = None
    anchor: CanvasPoint | None = None


class TraceEntry(ApiModel):
    rule: str
    detail: str


class PlannedStep(ApiModel):
    intent: Intent
    query_plan: QueryPlan | None = None
    component_hint: str | None = None
    style_hints: list[str] = Field(default_factory=list)
    target_widget_ids: list[str] = Field(default_factory=list)
    target_plans: dict[str, QueryPlan] = Field(default_factory=dict)
    new_title: str | None = None


class PlannerResult(ApiModel):
    status: Literal["planned", "needs_clarification"]
    intent: Intent
    steps: list[PlannedStep] = Field(default_factory=list)
    clarification_question: str | None = None
    clarification_code: str | None = None
    choices: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    mapping: dict[str, list[str]] = Field(default_factory=dict)
    trace: list[TraceEntry] = Field(default_factory=list)
