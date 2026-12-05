"""Turns raw rows into a typed, rounded result with column metadata and data-quality warnings."""

import uuid
from typing import Any

from src.core.analytics_database import RawResult
from src.modules.query.schemas import QueryResult, ResultColumn
from src.modules.query.validator import ResolvedPlan


class ResultNormalizer:
    def normalize(self, raw: RawResult, resolved: ResolvedPlan) -> QueryResult:
        columns = self._columns(raw.columns, resolved)
        rows = [[self._clean(v, c) for v, c in zip(row, columns, strict=True)] for row in raw.rows]
        null_counts = {
            c.name: sum(1 for r in rows if r[i] is None)
            for i, c in enumerate(columns)
            if c.role == "metric"
        }
        return QueryResult(
            query_run_id=f"qr_{uuid.uuid4().hex[:12]}",
            columns=columns,
            rows=rows,
            row_count=len(rows),
            truncated=raw.truncated,
            null_counts=null_counts,
            unit=resolved.unit_label,
            warnings=self._warnings(rows, columns, null_counts, raw.truncated, resolved),
        )

    @staticmethod
    def _columns(names: list[str], resolved: ResolvedPlan) -> list[ResultColumn]:
        dims = {d.id: d for d in resolved.dimensions}
        metrics = {m.id: m for m in resolved.metrics}
        columns: list[ResultColumn] = []
        for name in names:
            if name == "period":
                label = {"day": "Date", "month": "Month", "quarter": "Quarter", "year": "Year"}
                columns.append(
                    ResultColumn(
                        name=name,
                        label=label.get(resolved.plan.time_grain, "Period"),
                        role="time",
                        data_type="string",
                    )
                )
            elif name in dims:
                columns.append(
                    ResultColumn(
                        name=name, label=dims[name].label, role="dimension", data_type="string"
                    )
                )
            else:
                metric = metrics[name]
                columns.append(
                    ResultColumn(
                        name=name,
                        label=metric.label,
                        role="metric",
                        data_type="number",
                        unit=resolved.metric_unit(metric),
                        format=metric.format,
                    )
                )
        return columns

    @staticmethod
    def _clean(value: Any, column: ResultColumn) -> Any:
        if value is None or column.data_type == "string":
            return value
        if column.format == "integer":
            return int(round(float(value)))
        return round(float(value), 2)

    @staticmethod
    def _warnings(
        rows: list[list[Any]],
        columns: list[ResultColumn],
        null_counts: dict[str, int],
        truncated: bool,
        resolved: ResolvedPlan,
    ) -> list[str]:
        warnings: list[str] = []
        if not rows:
            warnings.append("The query returned no rows for the selected filters and period.")
        if truncated:
            warnings.append(f"Result truncated to {resolved.plan.limit} rows.")
        labels = {c.name: c.label for c in columns}
        for name, count in null_counts.items():
            if count and rows:
                warnings.append(f"{labels[name]} is empty for {count} of {len(rows)} rows.")
        return warnings
