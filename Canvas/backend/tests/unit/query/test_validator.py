from datetime import date
from typing import Any

import pytest

from src.core.exceptions import ForbiddenError
from src.modules.query.schemas import PlanFilter, QueryPlan, SortSpec, TimeRange
from src.modules.query.validator import QueryPlanValidationError, QueryPlanValidator
from tests.helpers import catalog_for

VALIDATOR = QueryPlanValidator(max_range_days=1830)


def _plan(**overrides: Any) -> QueryPlan:
    values: dict[str, Any] = {
        "request_id": "t",
        "app_id": "operations",
        "dataset_id": "production",
        "metric_ids": ["actual_qty", "plan_qty"],
        "time_range": TimeRange(start=date(2026, 1, 1), end=date(2026, 12, 31)),
        "time_grain": "month",
    }
    values.update(overrides)
    return QueryPlan(**values)


def _codes(plan: QueryPlan, app_id: str = "operations") -> list[str]:
    with pytest.raises(QueryPlanValidationError) as info:
        VALIDATOR.validate(plan, catalog_for(app_id), app_id)
    return [i.code for i in info.value.issues]


def test_valid_plan_resolves_metrics_sources_and_default_unit() -> None:
    resolved = VALIDATOR.validate(_plan(), catalog_for("operations"), "operations")
    assert [s.id for s in resolved.sources] == ["actual", "plan"]
    assert resolved.unit_code == "TON"


def test_product_filter_selects_that_products_unit() -> None:
    plan = _plan(filters=[PlanFilter(dimension_id="product", operator="eq", values=["NG"])])
    resolved = VALIDATOR.validate(plan, catalog_for("operations"), "operations")
    assert (resolved.unit_code, resolved.unit_label) == ("KSM3", "kSm3")


def test_rejects_plan_for_another_app() -> None:
    with pytest.raises(ForbiddenError):
        VALIDATOR.validate(_plan(app_id="sales"), catalog_for("operations"), "operations")


def test_rejects_unknown_dataset_including_other_apps_dataset() -> None:
    assert _codes(_plan(dataset_id="sales")) == ["UNKNOWN_DATASET"]


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"metric_ids": ["revenue"]}, "UNKNOWN_METRIC"),
        ({"dimension_ids": ["region"]}, "UNKNOWN_DIMENSION"),
        ({"dimension_ids": ["scenario"]}, "UNKNOWN_DIMENSION"),
        (
            {"filters": [PlanFilter(dimension_id="site", operator="in", values=["SITE_Z"])]},
            "UNKNOWN_FILTER_VALUE",
        ),
        (
            {
                "filters": [
                    PlanFilter(dimension_id="site", operator="eq", values=["SITE_A", "SITE_B"])
                ]
            },
            "BAD_FILTER_OPERATOR",
        ),
        ({"aggregation": "avg", "metric_ids": ["variance"]}, "UNSUPPORTED_AGGREGATION"),
        ({"time_grain": "day"}, "GRAIN_TOO_FINE"),
        (
            {"time_range": TimeRange(start=date(2026, 1, 15), end=date(2026, 3, 31))},
            "RANGE_NOT_MONTH_ALIGNED",
        ),
        (
            {"time_range": TimeRange(start=date(2015, 1, 1), end=date(2026, 12, 31))},
            "TIME_RANGE_TOO_LONG",
        ),
        (
            {"time_range": TimeRange(start=date(2026, 5, 1), end=date(2026, 1, 31))},
            "BAD_TIME_RANGE",
        ),
    ],
)
def test_rejects_invalid_plans(overrides: dict[str, Any], code: str) -> None:
    assert code in _codes(_plan(**overrides))


def test_rejects_unknown_sort_field() -> None:
    assert "UNKNOWN_SORT_FIELD" in _codes(_plan(sort=[SortSpec(field="revenue", direction="desc")]))


def test_schema_rejects_unsupported_aggregation_name() -> None:
    with pytest.raises(ValueError):
        _plan(aggregation="median")
