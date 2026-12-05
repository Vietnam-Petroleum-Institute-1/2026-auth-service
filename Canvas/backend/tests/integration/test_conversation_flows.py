"""Multi-turn demo flows through the real API (planner + pipeline + visualization)."""

from fastapi.testclient import TestClient

from tests.helpers import CanvasSession


def test_operations_demo_flow_builds_and_refines_widgets(
    client: TestClient, ops_headers: dict[str, str]
) -> None:
    canvas = CanvasSession(client, ops_headers)

    chart = canvas.ask("Show actual and plan production by month for Site A in 2026.")
    assert chart["status"] == "completed"
    assert chart["widgetsCreated"][0]["componentType"] == "bar"
    assert canvas.result_of(chart["widgetsCreated"][0])["rowCount"] == 12

    kpi = canvas.ask("Add a KPI showing total actual production.")
    kpi_widget = kpi["widgetsCreated"][0]
    assert kpi_widget["componentType"] == "kpi"
    assert kpi_widget["filterLabels"] == ["Site: Site A"]
    assert kpi_widget["queryPlan"]["timeRange"]["end"] == "2026-10-31"

    table = canvas.ask("Add a table showing monthly variance and variance percent.")
    table_widget = table["widgetsCreated"][0]
    assert table_widget["componentType"] == "table"
    assert table_widget["yFields"] == ["actual_qty", "plan_qty", "variance", "variance_pct"]

    retype = canvas.ask("Change the first chart to a line chart.")
    assert retype["intent"] == "change_chart_type"
    assert retype["widgetsUpdated"][0]["componentType"] == "line"
    assert retype["queries"][0]["reusedResult"] is True
    assert retype["queries"][0]["sql"] is None

    filtered = canvas.ask("Filter to product DO only.")
    assert filtered["intent"] == "modify_query"
    assert len(filtered["widgetsUpdated"]) == 3
    for widget in filtered["widgetsUpdated"]:
        assert {"dimensionId": "product", "operator": "eq", "values": ["DO"]} in widget["filters"]
    assert filtered["widgetsUpdated"][0]["componentType"] == "line"

    explained = canvas.ask("Explain which months missed plan.")
    insight = explained["widgetsCreated"][0]
    assert insight["componentType"] == "insight"
    assert "missed plan" in insight["insight"]["headline"]
    assert any("May 2026" in b for b in insight["insight"]["bullets"])


def test_widget_scoped_edit_only_changes_selected_widget(
    client: TestClient, ops_headers: dict[str, str]
) -> None:
    canvas = CanvasSession(client, ops_headers)
    first = canvas.ask("Show actual production by site in 2025")["widgetsCreated"][0]
    canvas.ask("Show plan production by month for Site B in 2025")
    body = canvas.ask("Show 2024 instead", selected=first["widgetId"])
    assert [w["widgetId"] for w in body["widgetsUpdated"]] == [first["widgetId"]]
    assert body["widgetsUpdated"][0]["queryPlan"]["timeRange"]["start"] == "2024-01-01"


def test_incompatible_chart_type_is_reported_not_applied(
    client: TestClient, ops_headers: dict[str, str]
) -> None:
    canvas = CanvasSession(client, ops_headers)
    chart = canvas.ask("Show actual and plan production by month for Site A in 2026.")
    widget_id = chart["widgetsCreated"][0]["widgetId"]
    body = canvas.ask("Change it to a pie chart", selected=widget_id)
    assert body["status"] == "failed"
    assert "Pie" in body["message"]


def test_rename_widget(client: TestClient, sales_headers: dict[str, str]) -> None:
    canvas = CanvasSession(client, sales_headers)
    widget = canvas.ask("Show revenue by month for 2026")["widgetsCreated"][0]
    body = canvas.ask('Rename it to "Monthly revenue 2026"', selected=widget["widgetId"])
    assert body["widgetsUpdated"][0]["title"] == "Monthly revenue 2026"


def test_sales_demo_flow(client: TestClient, sales_headers: dict[str, str]) -> None:
    canvas = CanvasSession(client, sales_headers)
    assert (
        canvas.ask("Show revenue by month for 2026.")["widgetsCreated"][0]["componentType"]
        == "line"
    )
    region = canvas.ask("Compare revenue by region.")["widgetsCreated"][0]
    assert region["xField"] == "region"
    kpi = canvas.ask("Add a KPI for average order value.")["widgetsCreated"][0]
    assert kpi["title"] == "Average order value"
    missing = canvas.ask("Filter to a region that does not exist.")
    assert missing["status"] == "needs_clarification"
    assert "North (NORTH)" in missing["clarification"]["choices"]


def test_compound_request_creates_kpi_and_table(
    client: TestClient, ops_headers: dict[str, str]
) -> None:
    canvas = CanvasSession(client, ops_headers)
    canvas.ask("Show actual and plan production by month for Site A in 2026.")
    body = canvas.ask("Add a KPI showing total actual production and a table with monthly variance")
    assert [w["componentType"] for w in body["widgetsCreated"]] == ["kpi", "table"]
    assert len([q for q in body["queries"] if not q["reusedResult"]]) == 2
    kpi, table = body["widgetsCreated"]
    assert table["layout"]["x"] >= kpi["layout"]["x"] + kpi["layout"]["w"]
