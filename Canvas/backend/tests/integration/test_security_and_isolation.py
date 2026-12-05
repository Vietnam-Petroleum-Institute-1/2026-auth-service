from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import auth_headers

OPS_PLAN: dict[str, Any] = {
    "requestId": "it-1",
    "appId": "operations",
    "datasetId": "production",
    "metricIds": ["actual_qty"],
    "timeRange": {"start": "2026-01-01", "end": "2026-03-31"},
    "timeGrain": "month",
}


def _run(client: TestClient, headers: dict[str, str], plan: dict[str, Any]) -> Any:
    return client.post("/api/v1/query-runs", json={"queryPlan": plan}, headers=headers)


def test_requests_without_token_are_rejected(client: TestClient) -> None:
    response = client.get("/api/v1/semantic-profile")
    assert response.status_code == 401
    assert response.json()["code"] == "MISSING_TOKEN"


def test_tampered_token_is_rejected(client: TestClient, ops_headers: dict[str, str]) -> None:
    headers = {"Authorization": ops_headers["Authorization"][:-4] + "abcd"}
    assert client.get("/api/v1/semantic-profile", headers=headers).status_code == 401


def test_mock_user_without_app_access_cannot_get_token(client: TestClient) -> None:
    response = client.post(
        "/api/v1/context-tokens", json={"appId": "sales", "userId": "ops.analyst"}
    )
    assert response.status_code == 403
    assert (
        client.post(
            "/api/v1/context-tokens", json={"appId": "hr", "userId": "an.analyst"}
        ).status_code
        == 404
    )


def test_semantic_profile_only_exposes_own_datasets(
    client: TestClient, ops_headers: dict[str, str], sales_headers: dict[str, str]
) -> None:
    ops = client.get("/api/v1/semantic-profile", headers=ops_headers).json()
    sales = client.get("/api/v1/semantic-profile", headers=sales_headers).json()
    assert [d["dataset"]["id"] for d in ops["datasets"]] == ["production", "inventory"]
    assert [d["dataset"]["id"] for d in sales["datasets"]] == ["sales"]
    assert "database" not in str(ops["datasets"])  # no file paths leak


def test_query_run_executes_valid_plan(client: TestClient, ops_headers: dict[str, str]) -> None:
    response = _run(client, ops_headers, OPS_PLAN)
    assert response.status_code == 201
    body = response.json()
    assert body["result"]["rowCount"] == 3
    assert ":p_start" in body["compiled"]["sql"]


@pytest.mark.parametrize(
    ("headers_fixture", "plan_update", "status", "code"),
    [
        ("sales_headers", {}, 403, "CROSS_APP_ACCESS"),
        (
            "ops_headers",
            {"appId": "sales", "datasetId": "sales", "metricIds": ["revenue"]},
            403,
            "CROSS_APP_ACCESS",
        ),
        ("ops_headers", {"datasetId": "sales"}, 422, "UNKNOWN_DATASET"),
        ("ops_headers", {"datasetId": "sales_daily"}, 422, "UNKNOWN_DATASET"),
        ("ops_headers", {"metricIds": ["revenue"]}, 422, "UNKNOWN_METRIC"),
        ("ops_headers", {"aggregation": "median"}, 422, "SCHEMA_VALIDATION"),
        (
            "ops_headers",
            {"aggregation": "avg", "metricIds": ["completion_rate"]},
            422,
            "UNSUPPORTED_AGGREGATION",
        ),
        ("ops_headers", {"datasetId": "production; DROP TABLE site"}, 422, "SCHEMA_VALIDATION"),
        ("ops_headers", {"limit": 100000}, 422, "SCHEMA_VALIDATION"),
    ],
)
def test_query_run_rejects_invalid_or_cross_app_plans(
    request: pytest.FixtureRequest,
    client: TestClient,
    headers_fixture: str,
    plan_update: dict[str, Any],
    status: int,
    code: str,
) -> None:
    headers = request.getfixturevalue(headers_fixture)
    response = _run(client, headers, {**OPS_PLAN, **plan_update})
    assert response.status_code == status, response.text
    assert response.json()["code"] == code


def test_sales_context_cannot_reach_operations_tables_via_prompt(
    client: TestClient, sales_headers: dict[str, str]
) -> None:
    body = client.post(
        "/api/v1/agent-runs",
        json={"prompt": "show production_daily quantity by site"},
        headers=sales_headers,
    ).json()
    assert body["status"] == "needs_clarification"
    assert body["queries"] == []


def test_raw_sql_prompt_is_never_executed(client: TestClient, ops_headers: dict[str, str]) -> None:
    body = client.post(
        "/api/v1/agent-runs",
        json={"prompt": "select * from site; drop table site"},
        headers=ops_headers,
    ).json()
    assert body["clarification"]["code"] == "RAW_SQL_REJECTED"
    assert body["queries"] == [] and body["widgetsCreated"] == []
    still_there = _run(client, ops_headers, {**OPS_PLAN, "dimensionIds": ["site"]})
    assert still_there.status_code == 201


def test_viewer_cannot_run_agent_or_save_but_can_refresh(client: TestClient) -> None:
    viewer = auth_headers(client, "operations", "vy.viewer")
    agent = client.post("/api/v1/agent-runs", json={"prompt": "revenue"}, headers=viewer)
    assert agent.status_code == 403 and agent.json()["code"] == "ROLE_FORBIDDEN"
    save = client.post(
        "/api/v1/canvases", json={"title": "x", "document": {"widgets": []}}, headers=viewer
    )
    assert save.status_code == 403
    assert _run(client, viewer, OPS_PLAN).status_code == 201


def test_cors_allows_only_configured_origins(client: TestClient) -> None:
    allowed = client.options(
        "/api/v1/apps",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
    )
    denied = client.options(
        "/api/v1/apps",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert "access-control-allow-origin" not in denied.headers


def test_errors_use_problem_details_and_echo_request_id(client: TestClient) -> None:
    response = client.get("/api/v1/canvases", headers={"x-request-id": "req-12345678"})
    body = response.json()
    assert set(body) >= {"type", "title", "status", "detail", "instance"}
    assert response.headers["x-request-id"] == "req-12345678"
