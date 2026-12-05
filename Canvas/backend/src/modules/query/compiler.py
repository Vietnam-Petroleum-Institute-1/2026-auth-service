"""Compiles a validated plan into one parameterised SELECT.

Only identifiers from the server-side profile reach the SQL text; every value that originated in a
request (dates, filter members, unit, limit) is a bound parameter.

Shape: one CTE per fact source aggregated to the requested grain/dimensions, then (if more than
one source) a key union with LEFT JOINs so months with plan but no actuals still appear, then
derived metrics with NULL-safe division in the final SELECT.
"""

import hashlib
import re
from datetime import date
from typing import Any

from src.modules.apps.schemas import DimensionDef, MetricDef, SourceDef
from src.modules.query.schemas import CompiledQuery
from src.modules.query.validator import ResolvedPlan

GRAIN_EXPR = {
    "day": "{c}",
    "month": "substr({c}, 1, 7)",
    "quarter": "substr({c}, 1, 4) || '-Q' || ((CAST(substr({c}, 6, 2) AS INTEGER) + 2) / 3)",
    "year": "substr({c}, 1, 4)",
}
AGG_EXPR = {
    "sum": "SUM({col})",
    "avg": "AVG({col})",
    "min": "MIN({col})",
    "max": "MAX({col})",
    "count": "COUNT({col})",
    "count_null": "SUM(CASE WHEN {col} IS NULL THEN 1 ELSE 0 END)",
    "avg_ratio_pct": "AVG({col} * 100.0 / NULLIF({den}, 0))",
}
DERIVED_EXPR = {
    "difference": "({a} - {b})",
    "pct_diff": "CASE WHEN {b} IS NULL OR {b} = 0 THEN NULL ELSE ({a} - {b}) * 100.0 / {b} END",
    "ratio_pct": "CASE WHEN {b} IS NULL OR {b} = 0 THEN NULL ELSE {a} * 100.0 / {b} END",
    "ratio": "CASE WHEN {b} IS NULL OR {b} = 0 THEN NULL ELSE {a} * 1.0 / {b} END",
}
OPERATOR_SQL = {"eq": "=", "neq": "<>", "in": "IN", "not_in": "NOT IN"}


class _Params:
    def __init__(self) -> None:
        self.values: dict[str, Any] = {}

    def bind(self, name: str, value: Any) -> str:
        self.values[name] = value
        return f":{name}"


class SqlCompiler:
    def compile(self, resolved: ResolvedPlan) -> CompiledQuery:
        plan = resolved.plan
        params = _Params()
        group_cols = (["period"] if plan.time_grain != "none" else []) + [
            d.id for d in resolved.dimensions
        ]
        ctes = [
            f"s_{src.id} AS (\n{self._source_cte(resolved, src, params)}\n)"
            for src in resolved.sources
        ]
        base_cte = self._base_cte(resolved, group_cols)
        if base_cte:
            ctes.append(base_cte)
        base_name = "base" if base_cte else f"s_{resolved.sources[0].id}"

        select = [*group_cols, *(self._metric_output(m, resolved) for m in resolved.metrics)]
        sql = (
            "WITH "
            + ",\n".join(ctes)
            + f"\nSELECT {', '.join(select)}\nFROM {base_name}"
            + f"\nORDER BY {self._order_by(resolved, group_cols)}"
            + f"\nLIMIT {params.bind('p_limit', plan.limit)}"
        )
        output = group_cols + [m.id for m in resolved.metrics]
        normalized = re.sub(r"\s+", " ", sql).strip()
        fingerprint = hashlib.sha256(normalized.encode()).hexdigest()[:16]
        return CompiledQuery(
            sql=sql, params=params.values, fingerprint=fingerprint, output_columns=output
        )

    def _source_cte(self, resolved: ResolvedPlan, src: SourceDef, params: _Params) -> str:
        plan = resolved.plan
        joins = self._joined_dimensions(resolved, src)
        select: list[str] = []
        if plan.time_grain != "none":
            select.append(
                f"{GRAIN_EXPR[plan.time_grain].format(c='f.' + src.date_column)} AS period"
            )
        select += [f"d_{d.id}.{d.label_column} AS {d.id}" for d in resolved.dimensions]
        for metric in resolved.base_metrics:
            if metric.source == src.id:
                select.append(f"{self._aggregate(metric, resolved)} AS {metric.id}")

        where = [
            f"f.{src.date_column} BETWEEN "
            f"{params.bind('p_start', _iso(plan.time_range.start))} AND "
            f"{params.bind('p_end', _iso(plan.time_range.end))}"
        ]
        if resolved.unit_code and src.unit_column:
            where.append(f"f.{src.unit_column} = {params.bind('p_unit', resolved.unit_code)}")
        where += self._filter_clauses(resolved, src, params)

        lines = [f"  SELECT {', '.join(select)}", f"  FROM {src.table} AS f"]
        lines += [
            f"  JOIN {d.lookup_table} AS d_{d.id} ON d_{d.id}.{d.fact_key} = f.{d.fact_key}"
            for d in joins
        ]
        lines.append("  WHERE " + "\n    AND ".join(where))
        group_count = (1 if plan.time_grain != "none" else 0) + len(resolved.dimensions)
        if group_count:
            lines.append("  GROUP BY " + ", ".join(str(i + 1) for i in range(group_count)))
        return "\n".join(lines)

    @staticmethod
    def _applies(dim: DimensionDef, src: SourceDef) -> bool:
        return dim.applies_to is None or src.id in dim.applies_to

    def _joined_dimensions(self, resolved: ResolvedPlan, src: SourceDef) -> list[DimensionDef]:
        by_id = {d.id: d for d in resolved.catalog.dataset.dimensions}
        needed: dict[str, DimensionDef] = {d.id: d for d in resolved.dimensions}
        for dim, _ in resolved.filters:
            needed.setdefault(dim.id, dim)
        for default in src.default_filters:
            needed.setdefault(default.dimension_id, by_id[default.dimension_id])
        return [d for d in needed.values() if self._applies(d, src)]

    def _filter_clauses(self, resolved: ResolvedPlan, src: SourceDef, params: _Params) -> list[str]:
        clauses: list[str] = []
        explicit = {dim.id for dim, _ in resolved.filters}
        filters = [(dim, flt.operator, flt.values) for dim, flt in resolved.filters]
        by_id = {d.id: d for d in resolved.catalog.dataset.dimensions}
        filters += [
            (by_id[f.dimension_id], f.operator, f.values)
            for f in src.default_filters
            if f.dimension_id not in explicit
        ]
        for index, (dim, operator, values) in enumerate(filters):
            if not self._applies(dim, src):
                continue
            column = f"d_{dim.id}.{dim.value_column}"
            names = [
                params.bind(f"p_{src.id}_f{index}_{i}", value) for i, value in enumerate(values)
            ]
            if operator in ("eq", "neq"):
                clauses.append(f"{column} {OPERATOR_SQL[operator]} {names[0]}")
            else:
                clauses.append(f"{column} {OPERATOR_SQL[operator]} ({', '.join(names)})")
        return clauses

    @staticmethod
    def _aggregate(metric: MetricDef, resolved: ResolvedPlan) -> str:
        aggregation = metric.aggregation or "sum"
        override = resolved.plan.aggregation
        if override and metric in resolved.metrics and override in metric.allowed_aggregations:
            aggregation = override
        return AGG_EXPR[aggregation].format(
            col=f"f.{metric.column}", den=f"f.{metric.denominator_column}"
        )

    @staticmethod
    def _base_cte(resolved: ResolvedPlan, group_cols: list[str]) -> str | None:
        if len(resolved.sources) == 1:
            return None
        names = [f"s_{s.id}" for s in resolved.sources]
        metric_cols = [f"s_{m.source}.{m.id}" for m in resolved.base_metrics]
        if not group_cols:
            sources = " CROSS JOIN ".join(names)
            return f"base AS (\n  SELECT {', '.join(metric_cols)}\n  FROM {sources}\n)"
        keys = "\n  UNION\n".join(f"  SELECT {', '.join(group_cols)} FROM {n}" for n in names)
        joins = "\n".join(
            f"  LEFT JOIN {n} ON " + " AND ".join(f"{n}.{c} IS k.{c}" for c in group_cols)
            for n in names
        )
        select = [f"k.{c}" for c in group_cols] + metric_cols
        return (
            f"keys AS (\n{keys}\n),\n"
            f"base AS (\n  SELECT {', '.join(select)}\n  FROM keys AS k\n{joins}\n)"
        )

    @staticmethod
    def _metric_output(metric: MetricDef, resolved: ResolvedPlan) -> str:
        if metric.kind == "base":
            return metric.id
        a, b = metric.operands
        assert metric.formula is not None
        return f"{DERIVED_EXPR[metric.formula].format(a=a, b=b)} AS {metric.id}"

    @staticmethod
    def _order_by(resolved: ResolvedPlan, group_cols: list[str]) -> str:
        if resolved.plan.sort:
            return ", ".join(
                f"{s.field} {s.direction.upper()} NULLS LAST" for s in resolved.plan.sort
            )
        if "period" in group_cols:
            return ", ".join(f"{c} ASC" for c in group_cols)
        if group_cols:
            return f"{resolved.metrics[0].id} DESC NULLS LAST, {group_cols[0]} ASC"
        return "1"


def _iso(value: date) -> str:
    return value.isoformat()
