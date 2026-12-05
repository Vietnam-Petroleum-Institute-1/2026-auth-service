"""The Mock Planner contract: every golden prompt maps to the expected plan or clarification,
and every oracle query equals the governed pipeline result."""

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from src.modules.apps.dependencies import get_registry
from src.modules.planner.mock_provider import MockPlannerProvider
from src.modules.planner.schemas import ConversationContext
from src.modules.query.repository import QueryRepository
from src.modules.query.service import QueryService
from tests.helpers import catalog_for, context_for, independent_rows

GOLDEN = json.loads(
    (Path(__file__).parents[2] / "fixtures" / "golden_prompts.json").read_text(encoding="utf-8")
)["cases"]
DB_FILES = {"operations": "operations_demo.sqlite", "sales": "sales_demo.sqlite"}


def _plan(case: dict[str, Any]) -> Any:
    return asyncio.run(
        MockPlannerProvider().plan(
            case["prompt"], case["id"], catalog_for(case["app"]), ConversationContext()
        )
    )


@pytest.mark.parametrize("case", GOLDEN, ids=[c["id"] for c in GOLDEN])
def test_golden_prompt_maps_to_expected_plan(case: dict[str, Any]) -> None:
    result = _plan(case)
    expect = case["expect"]
    assert result.status == expect["status"], result.trace
    if result.status == "needs_clarification":
        assert result.clarification_code == expect["code"]
        assert result.steps == []
        return
    step = result.steps[0]
    plan = step.query_plan
    assert plan is not None
    assert plan.app_id == case["app"]
    if "intent" in expect:
        assert step.intent == expect["intent"]
    if "dataset" in expect:
        assert plan.dataset_id == expect["dataset"]
    assert plan.metric_ids == expect["metrics"]
    if "dimensions" in expect:
        assert plan.dimension_ids == expect["dimensions"]
    if "grain" in expect:
        assert plan.time_grain == expect["grain"]
    if "range" in expect:
        assert [plan.time_range.start.isoformat(), plan.time_range.end.isoformat()] == expect[
            "range"
        ]
    if "filters" in expect:
        actual = {
            (f.dimension_id + ("!" if f.operator in ("neq", "not_in") else "")): f.values
            for f in plan.filters
        }
        assert actual == expect["filters"]


@pytest.mark.parametrize("case", [c for c in GOLDEN if "oracle_sql" in c], ids=lambda c: c["id"])
def test_pipeline_numbers_equal_independent_sql(case: dict[str, Any], data_dir: Path) -> None:
    plan = _plan(case).steps[0].query_plan
    service = QueryService(get_registry(), QueryRepository())
    execution = asyncio.run(service.run(plan, context_for(case["app"])))
    expected = independent_rows(data_dir / DB_FILES[case["app"]], case["oracle_sql"])
    actual = [tuple(row) for row in execution.result.rows]
    assert len(actual) == len(expected)
    for got, want in zip(actual, expected, strict=True):
        for g, w in zip(got, want, strict=True):
            if isinstance(w, float) and g is not None:
                assert g == pytest.approx(w, abs=0.011)
            else:
                assert g == w
