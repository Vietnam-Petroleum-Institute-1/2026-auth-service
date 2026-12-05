"""Visualization planning: choose an approved widget type and fields for a query result."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from src.core.exceptions import UnprocessableError
from src.modules.apps.schemas import DatasetCatalog
from src.modules.query.schemas import QueryExecution, QueryPlan, QueryResult
from src.modules.visualization.formatting import filter_labels, range_label
from src.modules.visualization.insights import InsightGenerator
from src.modules.visualization.schemas import (
    CHART_TYPES,
    InsightContent,
    Interaction,
    KpiConfig,
    SourceInfo,
    WidgetLayout,
    WidgetSpec,
)

SIZES = {"chart": (560, 360), "kpi": (300, 170), "table": (600, 360), "insight": (460, 300)}
GAP = 32
CHART_INTERACTIONS: list[Interaction] = [
    "refresh",
    "change_type",
    "filter",
    "explain",
    "duplicate",
    "delete",
]
KPI_INTERACTIONS: list[Interaction] = ["refresh", "filter", "explain", "duplicate", "delete"]


class IncompatibleChartError(UnprocessableError):
    pass


@dataclass
class VisualRequest:
    component_hint: str | None = None
    style_hints: set[str] = field(default_factory=set)
    title: str | None = None
    anchor: tuple[float, float] = (80.0, 80.0)
    planner_mode: str = "mock"


def new_widget_id() -> str:
    return f"w_{uuid.uuid4().hex[:12]}"


def _size_key(component: str) -> str:
    return component if component in ("kpi", "table", "insight") else "chart"


class VisualizationPlanner:
    def __init__(self) -> None:
        self._insights = InsightGenerator()

    def build(
        self,
        request: VisualRequest,
        execution: QueryExecution,
        catalog: DatasetCatalog,
        offset_index: int = 0,
    ) -> tuple[WidgetSpec, list[str]]:
        plan, result = execution.query_plan, execution.result
        x_field, series_field = self._axes(plan)
        notes: list[str] = []
        component = self._choose(request, plan, result, x_field, series_field)
        if request.component_hint in CHART_TYPES and component != request.component_hint:
            notes.append(
                f"A {request.component_hint.replace('_', ' ')} chart does not fit this result; "
                f"showing a {component.replace('_', ' ')} chart instead."
            )
        metric_cols = [c for c in result.columns if c.role == "metric"]
        primary = [c.name for c in metric_cols if c.format != "percent"]
        secondary = [c.name for c in metric_cols if c.format == "percent"]
        y_fields, secondary_fields = [c.name for c in metric_cols], []
        if component == "combo" and primary and secondary:
            y_fields, secondary_fields = primary, secondary
        spec = WidgetSpec(
            widget_id=new_widget_id(),
            component_type=component,
            title=request.title or self._title(plan, result, component, catalog),
            subtitle=self._subtitle(plan, catalog, result),
            dataset_ref=result.query_run_id,
            x_field=x_field if component != "kpi" else None,
            y_fields=y_fields,
            series_field=series_field if component not in ("kpi", "table") else None,
            secondary_y_fields=secondary_fields,
            unit=result.unit,
            filters=plan.filters,
            filter_labels=filter_labels(plan.filters, catalog),
            layout=self._layout(component, request.anchor, offset_index, result.row_count),
            interactions=self._interactions(component),
            source_info=self._source(execution, request.planner_mode),
            query_plan=plan,
            kpi=self._kpi(result) if component == "kpi" else None,
        )
        return spec, notes

    def change_type(self, spec: WidgetSpec, component: str, result_row_count: int) -> WidgetSpec:
        reason = self.incompatibility(
            component,
            spec.x_field,
            spec.series_field,
            len(spec.y_fields) + len(spec.secondary_y_fields),
            result_row_count,
        )
        if reason:
            raise IncompatibleChartError(reason, "INCOMPATIBLE_CHART_TYPE")
        updates: dict[str, object] = {"component_type": component}
        if spec.component_type in ("table", "kpi") or component in ("table",):
            updates["layout"] = spec.layout
        if component == "combo" and spec.secondary_y_fields == [] and len(spec.y_fields) > 1:
            updates["y_fields"], updates["secondary_y_fields"] = (
                spec.y_fields[:1],
                spec.y_fields[1:],
            )
        elif component != "combo" and spec.secondary_y_fields:
            updates["y_fields"] = spec.y_fields + spec.secondary_y_fields
            updates["secondary_y_fields"] = []
        return spec.model_copy(update=updates)

    def insight_widget(
        self,
        execution: QueryExecution,
        catalog: DatasetCatalog,
        anchor: tuple[float, float],
        planner_mode: str,
    ) -> WidgetSpec:
        plan = execution.query_plan
        scope = " · ".join([*filter_labels(plan.filters, catalog), range_label(plan.time_range)])
        content: InsightContent = self._insights.generate(execution.result, scope)
        return WidgetSpec(
            widget_id=new_widget_id(),
            component_type="insight",
            title="Insight",
            subtitle=scope,
            dataset_ref=execution.result.query_run_id,
            unit=execution.result.unit,
            filters=plan.filters,
            filter_labels=filter_labels(plan.filters, catalog),
            layout=self._layout("insight", anchor, 0, 0),
            interactions=["duplicate", "delete"],
            source_info=self._source(execution, planner_mode),
            query_plan=plan,
            insight=content,
        )

    @staticmethod
    def incompatibility(
        component: str,
        x_field: str | None,
        series_field: str | None,
        measure_count: int,
        row_count: int,
    ) -> str | None:
        if component == "table":
            return None
        if component == "kpi":
            return None if x_field is None else "A KPI needs a single total, not a breakdown."
        if x_field is None:
            return "This result is a single total; it can be shown as a KPI or table only."
        if component in ("pie", "donut"):
            if series_field or measure_count != 1:
                return "Pie and donut charts need exactly one measure and one category."
            if row_count > 24:
                return "Too many slices for a pie chart (max 24)."
        return None

    @staticmethod
    def _axes(plan: QueryPlan) -> tuple[str | None, str | None]:
        dims = plan.dimension_ids
        if plan.time_grain != "none":
            return "period", dims[0] if dims else None
        if not dims:
            return None, None
        return dims[0], dims[1] if len(dims) > 1 else None

    def _choose(
        self,
        request: VisualRequest,
        plan: QueryPlan,
        result: QueryResult,
        x_field: str | None,
        series_field: str | None,
    ) -> str:
        hint = request.component_hint
        if hint in ("kpi", "table"):
            return hint
        metrics = [c for c in result.columns if c.role == "metric"]
        if x_field is None:
            return "kpi" if result.row_count <= 1 else "table"
        if hint in CHART_TYPES:
            reason = self.incompatibility(
                hint, x_field, series_field, len(metrics), result.row_count
            )
            if not reason:
                return hint
        has_pct = any(m.format == "percent" for m in metrics)
        has_qty = any(m.format != "percent" for m in metrics)
        style = request.style_hints
        if plan.time_grain != "none":
            if has_pct and has_qty:
                return "combo"
            if series_field:
                return "stacked_bar" if "stacked" in style else "line"
            return "line" if len(metrics) == 1 or "trend" in style else "bar"
        if series_field:
            return "stacked_bar"
        if "share" in style and len(metrics) == 1:
            return "donut"
        return "horizontal_bar" if result.row_count > 8 else "bar"

    @staticmethod
    def _title(
        plan: QueryPlan, result: QueryResult, component: str, catalog: DatasetCatalog
    ) -> str:
        metrics = [c for c in result.columns if c.role == "metric"]
        ids = {m.name for m in metrics}
        if component == "kpi":
            label = metrics[0].label
            additive = metrics[0].format != "percent" and not label.startswith("Average")
            return f"Total {label.lower()}" if additive else label
        if component == "table" and "variance" in ids:
            base = "Variance detail"
        elif {"actual_qty", "plan_qty"} <= ids:
            base = "Actual vs plan production"
        else:
            base = " & ".join(m.label for m in metrics[:3])
        dims = {d.id: d.label.lower() for d in catalog.dataset.dimensions}
        by = ([plan.time_grain] if plan.time_grain != "none" else []) + [
            dims.get(d, d) for d in plan.dimension_ids
        ]
        return f"{base} by {' & '.join(by)}" if by else base

    @staticmethod
    def _subtitle(plan: QueryPlan, catalog: DatasetCatalog, result: QueryResult) -> str:
        parts = [*filter_labels(plan.filters, catalog), range_label(plan.time_range)]
        if result.unit:
            parts.append(result.unit)
        return " · ".join(parts)

    @staticmethod
    def _layout(
        component: str, anchor: tuple[float, float], index: int, row_count: int
    ) -> WidgetLayout:
        w, h = SIZES[_size_key(component)]
        if component == "table":
            h = min(520, max(220, 96 + 34 * min(row_count, 12)))
        return WidgetLayout(x=anchor[0] + index * (w + GAP), y=anchor[1], w=w, h=h)

    @staticmethod
    def _interactions(component: str) -> list[Interaction]:
        return KPI_INTERACTIONS if component == "kpi" else CHART_INTERACTIONS

    @staticmethod
    def _kpi(result: QueryResult) -> KpiConfig:
        metrics = [c for c in result.columns if c.role == "metric"]
        pct = next((c for c in metrics if c.format == "percent"), None)
        return KpiConfig(
            value_field=metrics[0].name,
            comparison_field=pct.name if pct and pct.name != metrics[0].name else None,
            comparison_label=pct.label if pct and pct.name != metrics[0].name else None,
        )

    @staticmethod
    def _source(execution: QueryExecution, planner_mode: str) -> SourceInfo:
        return SourceInfo(
            app_id=execution.query_plan.app_id,
            dataset_id=execution.query_plan.dataset_id,
            query_run_id=execution.result.query_run_id,
            sql_fingerprint=execution.compiled.fingerprint,
            planner_mode=planner_mode,
            generated_at=datetime.now(UTC),
        )
