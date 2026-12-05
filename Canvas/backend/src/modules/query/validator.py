"""Validates a QueryPlan against the app's semantic catalog and resolves it to profile objects.

Everything the SQL compiler later touches must pass through here: unknown or cross-app IDs,
filter values outside the live member list, unsupported aggregations and grains are rejected.
"""

import calendar
from dataclasses import dataclass, field

from src.core.exceptions import ForbiddenError, UnprocessableError
from src.modules.apps.schemas import (
    DatasetCatalog,
    DimensionDef,
    MetricDef,
    SemanticCatalog,
    SourceDef,
)
from src.modules.query.schemas import PlanFilter, QueryPlan

GRAIN_ORDER = {"day": 0, "month": 1, "quarter": 2, "year": 3, "none": 4}


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    message: str
    choices: list[str] = field(default_factory=list)


class QueryPlanValidationError(UnprocessableError):
    def __init__(self, issues: list[ValidationIssue]) -> None:
        super().__init__(
            "; ".join(i.message for i in issues),
            issues[0].code,
            {
                "issues": [
                    {"code": i.code, "message": i.message, "choices": i.choices} for i in issues
                ]
            },
        )
        self.issues = issues


@dataclass
class ResolvedPlan:
    plan: QueryPlan
    catalog: DatasetCatalog
    metrics: list[MetricDef]
    base_metrics: list[MetricDef]
    dimensions: list[DimensionDef]
    filters: list[tuple[DimensionDef, PlanFilter]]
    sources: list[SourceDef]
    unit_code: str | None
    unit_label: str | None
    assumptions: list[str]

    def metric_unit(self, metric: MetricDef) -> str | None:
        if metric.unit == "{unit}":
            return self.unit_label
        return metric.unit


class QueryPlanValidator:
    def __init__(self, max_range_days: int) -> None:
        self._max_range_days = max_range_days

    def validate(self, plan: QueryPlan, catalog: SemanticCatalog, app_id: str) -> ResolvedPlan:
        if plan.app_id != app_id:
            raise ForbiddenError(
                "The query plan targets another application than the current context.",
                "CROSS_APP_ACCESS",
            )
        dataset = next((d for d in catalog.datasets if d.dataset.id == plan.dataset_id), None)
        if dataset is None:
            raise QueryPlanValidationError(
                [
                    ValidationIssue(
                        "UNKNOWN_DATASET",
                        f"Dataset '{plan.dataset_id}' is not available in {catalog.app_name}.",
                        [d.dataset.id for d in catalog.datasets],
                    )
                ]
            )
        issues: list[ValidationIssue] = []
        metrics = self._resolve_metrics(plan, dataset, issues)
        dimensions = self._resolve_dimensions(plan, dataset, issues)
        filters = self._resolve_filters(plan, dataset, issues)
        base = self._expand_base(metrics, dataset)
        self._check_aggregation(plan, metrics, issues)
        sources = self._sources_for(base, dataset)
        self._check_time(plan, sources, issues)
        output = {"period"} | {d.id for d in dimensions} | {m.id for m in metrics}
        for s in plan.sort:
            if s.field not in output:
                issues.append(ValidationIssue("UNKNOWN_SORT_FIELD", f"Cannot sort by '{s.field}'."))
        if issues:
            raise QueryPlanValidationError(issues)
        unit_code, unit_label, assumptions = self._resolve_unit(dataset, filters)
        return ResolvedPlan(
            plan=plan,
            catalog=dataset,
            metrics=metrics,
            base_metrics=base,
            dimensions=dimensions,
            filters=filters,
            sources=sources,
            unit_code=unit_code,
            unit_label=unit_label,
            assumptions=assumptions,
        )

    @staticmethod
    def _resolve_metrics(
        plan: QueryPlan, dataset: DatasetCatalog, issues: list[ValidationIssue]
    ) -> list[MetricDef]:
        by_id = {m.id: m for m in dataset.dataset.metrics}
        resolved: list[MetricDef] = []
        for metric_id in dict.fromkeys(plan.metric_ids):
            metric = by_id.get(metric_id)
            if metric is None:
                issues.append(
                    ValidationIssue(
                        "UNKNOWN_METRIC",
                        f"Metric '{metric_id}' does not exist in dataset '{dataset.dataset.id}'.",
                        list(by_id),
                    )
                )
            else:
                resolved.append(metric)
        return resolved

    @staticmethod
    def _resolve_dimensions(
        plan: QueryPlan, dataset: DatasetCatalog, issues: list[ValidationIssue]
    ) -> list[DimensionDef]:
        by_id = {d.id: d for d in dataset.dataset.dimensions}
        resolved: list[DimensionDef] = []
        for dim_id in dict.fromkeys(plan.dimension_ids):
            dim = by_id.get(dim_id)
            if dim is None or not dim.groupable:
                issues.append(
                    ValidationIssue(
                        "UNKNOWN_DIMENSION",
                        f"Cannot group by '{dim_id}'.",
                        [d.id for d in by_id.values() if d.groupable],
                    )
                )
            else:
                resolved.append(dim)
        return resolved

    @staticmethod
    def _resolve_filters(
        plan: QueryPlan, dataset: DatasetCatalog, issues: list[ValidationIssue]
    ) -> list[tuple[DimensionDef, PlanFilter]]:
        by_id = {d.id: d for d in dataset.dataset.dimensions}
        resolved: list[tuple[DimensionDef, PlanFilter]] = []
        for flt in plan.filters:
            dim = by_id.get(flt.dimension_id)
            if dim is None:
                issues.append(
                    ValidationIssue(
                        "UNKNOWN_FILTER_DIMENSION",
                        f"Cannot filter by '{flt.dimension_id}'.",
                        list(by_id),
                    )
                )
                continue
            if flt.operator in ("eq", "neq") and len(flt.values) != 1:
                issues.append(
                    ValidationIssue("BAD_FILTER_OPERATOR", f"'{flt.operator}' takes one value.")
                )
                continue
            members = dataset.members.get(dim.id, [])
            valid = {m.value for m in members}
            unknown = [v for v in flt.values if v not in valid]
            if unknown:
                issues.append(
                    ValidationIssue(
                        "UNKNOWN_FILTER_VALUE",
                        f"Unknown {dim.label.lower()} value(s): {', '.join(unknown)}.",
                        [
                            f"{m.value} ({m.label})" if m.label != m.value else m.value
                            for m in members
                        ],
                    )
                )
                continue
            resolved.append((dim, flt))
        return resolved

    @staticmethod
    def _expand_base(metrics: list[MetricDef], dataset: DatasetCatalog) -> list[MetricDef]:
        by_id = {m.id: m for m in dataset.dataset.metrics}
        ordered: dict[str, MetricDef] = {}
        for metric in metrics:
            if metric.kind == "base":
                ordered.setdefault(metric.id, metric)
            for operand in metric.operands:
                ordered.setdefault(operand, by_id[operand])
        return list(ordered.values())

    @staticmethod
    def _check_aggregation(
        plan: QueryPlan, metrics: list[MetricDef], issues: list[ValidationIssue]
    ) -> None:
        if plan.aggregation is None:
            return
        for metric in metrics:
            if plan.aggregation not in metric.allowed_aggregations:
                issues.append(
                    ValidationIssue(
                        "UNSUPPORTED_AGGREGATION",
                        f"'{plan.aggregation}' is not allowed for {metric.label}.",
                        list(metric.allowed_aggregations),
                    )
                )

    @staticmethod
    def _sources_for(base: list[MetricDef], dataset: DatasetCatalog) -> list[SourceDef]:
        used = {m.source for m in base}
        return [s for s in dataset.dataset.sources if s.id in used]

    def _check_time(
        self, plan: QueryPlan, sources: list[SourceDef], issues: list[ValidationIssue]
    ) -> None:
        start, end = plan.time_range.start, plan.time_range.end
        if start > end:
            issues.append(ValidationIssue("BAD_TIME_RANGE", "Time range start is after its end."))
            return
        if (end - start).days > self._max_range_days:
            issues.append(
                ValidationIssue(
                    "TIME_RANGE_TOO_LONG",
                    f"Time range is limited to {self._max_range_days} days.",
                )
            )
        if any(s.date_kind == "month" for s in sources):
            if plan.time_grain == "day":
                issues.append(
                    ValidationIssue(
                        "GRAIN_TOO_FINE",
                        "Plan figures are monthly; use month, quarter or year.",
                        ["month", "quarter", "year"],
                    )
                )
            month_end = calendar.monthrange(end.year, end.month)[1]
            if start.day != 1 or end.day != month_end:
                issues.append(
                    ValidationIssue(
                        "RANGE_NOT_MONTH_ALIGNED",
                        "Plan comparisons need whole months (start on day 1, end on month end).",
                    )
                )

    @staticmethod
    def _resolve_unit(
        dataset: DatasetCatalog, filters: list[tuple[DimensionDef, PlanFilter]]
    ) -> tuple[str | None, str | None, list[str]]:
        policy = dataset.dataset.unit_policy
        if policy is None:
            return None, None, []
        members = {m.value: m for m in dataset.members.get(policy.dimension_id, [])}
        units: set[str] = set()
        for dim, flt in filters:
            if dim.id == policy.dimension_id and flt.operator in ("eq", "in"):
                units |= {members[v].attributes.get(policy.unit_attribute, "") for v in flt.values}
        if len(units) == 1:
            unit = units.pop()
            return unit, policy.unit_labels.get(unit, unit), []
        excluded = sorted(
            {
                m.label
                for m in members.values()
                if m.attributes.get(policy.unit_attribute) != policy.default_unit
            }
        )
        unit = policy.default_unit
        note = []
        if excluded:
            note.append(
                f"Quantities are in {policy.unit_labels.get(unit, unit)}; {', '.join(excluded)} "
                "uses another unit and is only included when selected on its own."
            )
        return unit, policy.unit_labels.get(unit, unit), note
