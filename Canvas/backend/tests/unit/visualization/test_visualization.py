from datetime import date

import pytest

from src.core.analytics_database import RawResult
from src.modules.query.compiler import SqlCompiler
from src.modules.query.normalizer import ResultNormalizer
from src.modules.query.schemas import (
    QueryExecution,
    QueryPlan,
    QueryResult,
    ResultColumn,
    TimeRange,
)
from src.modules.query.validator import QueryPlanValidator
from src.modules.visualization.insights import InsightGenerator
from src.modules.visualization.service import (
    IncompatibleChartError,
    VisualizationPlanner,
    VisualRequest,
)
from tests.helpers import catalog_for


def _execution(
    metrics: list[str], dims: list[str], grain: str, rows: list[tuple[object, ...]]
) -> QueryExecution:
    plan = QueryPlan(
        request_id="t",
        app_id="operations",
        dataset_id="production",
        metric_ids=metrics,
        dimension_ids=dims,
        time_range=TimeRange(start=date(2026, 1, 1), end=date(2026, 12, 31)),
        time_grain=grain,  # type: ignore[arg-type]
    )
    catalog = catalog_for("operations")
    resolved = QueryPlanValidator(1830).validate(plan, catalog, "operations")
    compiled = SqlCompiler().compile(resolved)
    raw = RawResult(columns=compiled.output_columns, rows=rows, truncated=False, duration_ms=1)
    result = ResultNormalizer().normalize(raw, resolved)
    return QueryExecution(query_plan=plan, compiled=compiled, result=result, duration_ms=1)


def _dataset():  # type: ignore[no-untyped-def]
    return catalog_for("operations").datasets[0]


@pytest.mark.parametrize(
    ("metrics", "dims", "grain", "rows", "hint", "style", "expected"),
    [
        (["actual_qty", "plan_qty"], [], "month", [("2026-01", 1.0, 2.0)], None, set(), "bar"),
        (["actual_qty"], [], "month", [("2026-01", 1.0)], None, set(), "line"),
        (
            ["actual_qty", "completion_rate"],
            [],
            "month",
            [("2026-01", 1.0, 99.0)],
            None,
            set(),
            "combo",
        ),
        (["actual_qty"], ["site"], "month", [("2026-01", "Site A", 1.0)], None, set(), "line"),
        (["actual_qty"], ["site"], "none", [("Site A", 1.0)], None, set(), "bar"),
        (["actual_qty"], ["site"], "none", [("Site A", 1.0)], None, {"share"}, "donut"),
        (
            ["actual_qty"],
            ["site", "product"],
            "none",
            [("Site A", "Diesel oil", 1.0)],
            None,
            set(),
            "stacked_bar",
        ),
        (["actual_qty"], [], "none", [(5.0,)], None, set(), "kpi"),
        (["actual_qty"], [], "month", [("2026-01", 1.0)], "table", set(), "table"),
        (["actual_qty"], [], "month", [("2026-01", 1.0)], "area", set(), "area"),
    ],
)
def test_chooses_chart_type_from_result_shape(  # noqa: PLR0913
    metrics: list[str],
    dims: list[str],
    grain: str,
    rows: list[tuple[object, ...]],
    hint: str | None,
    style: set[str],
    expected: str,
) -> None:
    spec, _ = VisualizationPlanner().build(
        VisualRequest(component_hint=hint, style_hints=style),
        _execution(metrics, dims, grain, rows),
        _dataset(),
    )
    assert spec.component_type == expected
    assert spec.dataset_ref and spec.source_info.sql_fingerprint


def test_incompatible_hint_falls_back_with_note() -> None:
    execution = _execution(["actual_qty", "plan_qty"], [], "month", [("2026-01", 1.0, 2.0)])
    spec, notes = VisualizationPlanner().build(
        VisualRequest(component_hint="pie"), execution, _dataset()
    )
    assert spec.component_type == "bar"
    assert notes and "pie" in notes[0]


def test_change_type_rejects_pie_for_two_measures() -> None:
    execution = _execution(["actual_qty", "plan_qty"], [], "month", [("2026-01", 1.0, 2.0)])
    planner = VisualizationPlanner()
    spec, _ = planner.build(VisualRequest(), execution, _dataset())
    assert planner.change_type(spec, "line", 1).component_type == "line"
    with pytest.raises(IncompatibleChartError):
        planner.change_type(spec, "pie", 1)


def _result(columns: list[tuple[str, str, str]], rows: list[list[object]]) -> QueryResult:
    return QueryResult(
        query_run_id="qr_x",
        columns=[
            ResultColumn(
                name=n,
                label=n,
                role=r,  # type: ignore[arg-type]
                data_type="string" if r != "metric" else "number",
                unit="t" if r == "metric" else None,
                format=f,  # type: ignore[arg-type]
            )
            for n, r, f in columns
        ],
        rows=rows,
        row_count=len(rows),
        truncated=False,
        null_counts={},
        unit="t",
        warnings=[],
    )


def test_insight_lists_missed_months_from_rows_only() -> None:
    result = _result(
        [
            ("period", "time", "text"),
            ("actual_qty", "metric", "number"),
            ("plan_qty", "metric", "number"),
        ],
        [["2026-01", 110.0, 100.0], ["2026-02", 80.0, 100.0], ["2026-03", None, 100.0]],
    )
    insight = InsightGenerator().generate(result, "Site A")
    assert insight.headline.startswith("1 of 2 periods missed plan")
    assert insight.bullets[0] == "Feb 2026: -20.00 t vs plan (-20.0%)"
    assert any("Mar 2026" in b for b in insight.bullets)
    assert insight.tone == "negative"


def test_insight_profiles_single_metric_breakdown() -> None:
    result = _result(
        [("site", "dimension", "text"), ("actual_qty", "metric", "number")],
        [["Site A", 300.0], ["Site B", 100.0]],
    )
    insight = InsightGenerator().generate(result, "2025")
    assert "Highest: Site A" in insight.bullets[0]
    assert "75.0% of the total" in insight.bullets[2]


def test_insight_handles_empty_result() -> None:
    assert (
        InsightGenerator()
        .generate(_result([("x", "metric", "number")], []), "x")
        .headline.startswith("No data")
    )
