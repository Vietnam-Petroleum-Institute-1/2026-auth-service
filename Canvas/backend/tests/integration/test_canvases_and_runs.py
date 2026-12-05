from typing import Any

from fastapi.testclient import TestClient

from tests.helpers import CanvasSession


def _document(widgets: list[dict[str, Any]]) -> dict[str, Any]:
    return {"schemaVersion": 1, "viewport": {"x": 10, "y": 20, "zoom": 0.8}, "widgets": widgets}


def test_save_list_reopen_update_and_delete_canvas(
    client: TestClient, ops_headers: dict[str, str]
) -> None:
    session = CanvasSession(client, ops_headers)
    session.ask("Show actual and plan production by month for Site A in 2026.")
    session.ask("Add a KPI showing total actual production.")
    session.widgets[0]["layout"]["x"] = 333

    created = client.post(
        "/api/v1/canvases",
        json={"title": "Site A review", "document": _document(session.widgets)},
        headers=ops_headers,
    )
    assert created.status_code == 201
    canvas = created.json()
    assert created.headers["location"] == f"/api/v1/canvases/{canvas['canvasId']}"
    assert canvas["widgetCount"] == 2 and canvas["version"] == 1

    listed = client.get("/api/v1/canvases?limit=5", headers=ops_headers).json()
    assert listed["limit"] == 5 and any(
        c["canvasId"] == canvas["canvasId"] for c in listed["items"]
    )

    reopened = client.get(f"/api/v1/canvases/{canvas['canvasId']}", headers=ops_headers).json()
    widgets = reopened["document"]["widgets"]
    assert widgets[0]["layout"]["x"] == 333
    assert [w["componentType"] for w in widgets] == ["bar", "kpi"]
    assert reopened["document"]["viewport"]["zoom"] == 0.8

    # Reopen re-runs each stored plan through the governed pipeline.
    rerun = client.post(
        "/api/v1/query-runs", json={"queryPlan": widgets[0]["queryPlan"]}, headers=ops_headers
    )
    assert rerun.status_code == 201 and rerun.json()["result"]["rowCount"] == 12

    updated = client.put(
        f"/api/v1/canvases/{canvas['canvasId']}",
        json={"title": "Renamed", "version": 1, "document": _document(widgets[:1])},
        headers=ops_headers,
    )
    assert updated.status_code == 200 and updated.json()["version"] == 2
    stale = client.put(
        f"/api/v1/canvases/{canvas['canvasId']}",
        json={"title": "Stale", "version": 1, "document": _document([])},
        headers=ops_headers,
    )
    assert stale.status_code == 409 and stale.json()["code"] == "VERSION_CONFLICT"

    assert (
        client.delete(f"/api/v1/canvases/{canvas['canvasId']}", headers=ops_headers).status_code
        == 204
    )
    assert (
        client.get(f"/api/v1/canvases/{canvas['canvasId']}", headers=ops_headers).status_code == 404
    )


def test_canvas_from_one_app_is_invisible_to_another(
    client: TestClient, ops_headers: dict[str, str], sales_headers: dict[str, str]
) -> None:
    created = client.post(
        "/api/v1/canvases",
        json={"title": "Ops only", "document": _document([])},
        headers=ops_headers,
    ).json()
    assert (
        client.get(f"/api/v1/canvases/{created['canvasId']}", headers=sales_headers).status_code
        == 404
    )


def test_canvas_rejects_unknown_widget_type_and_foreign_widgets(
    client: TestClient, ops_headers: dict[str, str], sales_headers: dict[str, str]
) -> None:
    session = CanvasSession(client, sales_headers)
    widget = session.ask("Show revenue by month for 2026")["widgetsCreated"][0]

    foreign = client.post(
        "/api/v1/canvases",
        json={"title": "x", "document": _document([widget])},
        headers=ops_headers,
    )
    assert foreign.status_code == 403 and foreign.json()["code"] == "CROSS_APP_ACCESS"

    bad = {**widget, "componentType": "iframe"}
    invalid = client.post(
        "/api/v1/canvases", json={"title": "x", "document": _document([bad])}, headers=sales_headers
    )
    assert invalid.status_code == 422 and invalid.json()["code"] == "SCHEMA_VALIDATION"

    script = {**widget, "unexpectedHtml": "<script>alert(1)</script>"}
    assert (
        client.post(
            "/api/v1/canvases",
            json={"title": "x", "document": _document([script])},
            headers=sales_headers,
        ).status_code
        == 422
    )


def test_agent_runs_are_logged_and_paginated(
    client: TestClient, sales_headers: dict[str, str]
) -> None:
    body = client.post(
        "/api/v1/agent-runs",
        json={"prompt": "Compare revenue by region in 2025"},
        headers=sales_headers,
    ).json()
    stages = [s["stage"] for s in body["stages"]]
    assert stages[:2] == ["semantic.lookup", "planner.resolve_intent"]
    assert {"query_plan.validate", "sql.compile", "query.execute", "result.normalize"} <= set(
        stages
    )

    page = client.get("/api/v1/agent-runs?limit=2", headers=sales_headers).json()
    assert page["limit"] == 2 and len(page["items"]) <= 2 and page["total"] >= 1
    detail = client.get(f"/api/v1/agent-runs/{body['runId']}", headers=sales_headers).json()
    assert detail["prompt"] == "Compare revenue by region in 2025"
    assert detail["trace"]["queries"][0]["sql"].startswith("WITH")
    assert "rows" not in str(detail["trace"]["queries"][0])  # result rows are never logged
