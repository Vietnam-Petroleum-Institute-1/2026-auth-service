import asyncio
import sqlite3
from datetime import date
from pathlib import Path

import pytest

from src.core.analytics_database import QueryTimeoutError, run_readonly
from src.modules.query.compiler import SqlCompiler
from src.modules.query.schemas import PlanFilter, QueryPlan, TimeRange
from src.modules.query.validator import QueryPlanValidator
from tests.helpers import catalog_for

INJECTION = "SITE_A'); DROP TABLE site; --"


def _resolved(filters: list[PlanFilter]):  # type: ignore[no-untyped-def]
    plan = QueryPlan(
        request_id="t",
        app_id="operations",
        dataset_id="production",
        metric_ids=["variance_pct"],
        filters=[PlanFilter(dimension_id="site", operator="eq", values=["SITE_A"])],
        time_range=TimeRange(start=date(2026, 1, 1), end=date(2026, 6, 30)),
        time_grain="quarter",
    )
    resolved = QueryPlanValidator(1830).validate(plan, catalog_for("operations"), "operations")
    # Simulate a value that slipped past validation: it must still only ever be a bound parameter.
    resolved.filters = [(resolved.filters[0][0], f) for f in filters]
    return resolved


def test_user_values_are_bound_parameters_never_sql_text() -> None:
    compiled = SqlCompiler().compile(
        _resolved([PlanFilter(dimension_id="site", operator="eq", values=[INJECTION])])
    )
    assert INJECTION not in compiled.sql
    assert "DROP" not in compiled.sql
    assert INJECTION in compiled.params.values()
    assert "2026-01-01" not in compiled.sql


def test_derived_metric_uses_null_safe_division_and_key_union() -> None:
    compiled = SqlCompiler().compile(
        _resolved([PlanFilter(dimension_id="site", operator="eq", values=["SITE_A"])])
    )
    assert "CASE WHEN plan_qty IS NULL OR plan_qty = 0 THEN NULL" in compiled.sql
    assert "UNION" in compiled.sql and "LEFT JOIN s_plan" in compiled.sql
    assert compiled.output_columns == ["period", "variance_pct"]


def test_same_plan_has_stable_fingerprint() -> None:
    filters = [PlanFilter(dimension_id="site", operator="eq", values=["SITE_A"])]
    first = SqlCompiler().compile(_resolved(filters)).fingerprint
    assert first == SqlCompiler().compile(_resolved(filters)).fingerprint


def test_analytics_connection_is_read_only(data_dir: Path) -> None:
    with pytest.raises(sqlite3.OperationalError, match="readonly|read-only|query_only"):
        asyncio.run(
            run_readonly(data_dir / "operations_demo.sqlite", "DELETE FROM site", {}, 10, 1000)
        )


def test_multiple_statements_are_refused(data_dir: Path) -> None:
    with pytest.raises(sqlite3.ProgrammingError):
        asyncio.run(
            run_readonly(data_dir / "operations_demo.sqlite", "SELECT 1; SELECT 2", {}, 10, 1000)
        )


def test_row_cap_marks_result_truncated(data_dir: Path) -> None:
    raw = asyncio.run(
        run_readonly(data_dir / "sales_demo.sqlite", "SELECT * FROM sales_daily", {}, 25, 2000)
    )
    assert len(raw.rows) == 25 and raw.truncated


def test_time_budget_interrupts_long_queries(data_dir: Path) -> None:
    heavy = (
        "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < 50000000) "
        "SELECT SUM(i) FROM n"
    )
    with pytest.raises(QueryTimeoutError):
        asyncio.run(run_readonly(data_dir / "sales_demo.sqlite", heavy, {}, 1, 50))
