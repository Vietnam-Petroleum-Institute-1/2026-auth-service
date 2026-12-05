"""Shared helpers: catalog loading, a canvas-context simulator and independent SQL checks."""

import asyncio
import sqlite3
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from src.modules.apps.dependencies import get_registry
from src.modules.apps.schemas import AppContext, SemanticCatalog


def catalog_for(app_id: str) -> SemanticCatalog:
    return asyncio.run(get_registry().get_catalog(app_id))


def context_for(app_id: str, role: str = "analyst") -> AppContext:
    return AppContext(app_id=app_id, user_id="tester", role=role, display_name="Tester")  # type: ignore[arg-type]


def independent_rows(db: Path, sql: str, params: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    """Hand-written SQL used as the oracle for pipeline numbers."""
    with sqlite3.connect(db) as conn:
        return conn.execute(sql, params).fetchall()


class CanvasSession:
    """Mimics what the frontend sends: widgets, row counts, last plan, selection."""

    def __init__(self, client: TestClient, headers: dict[str, str]) -> None:
        self.client = client
        self.headers = headers
        self.widgets: list[dict[str, Any]] = []
        self.row_counts: dict[str, int] = {}
        self.last_plan: dict[str, Any] | None = None
        self.results: dict[str, dict[str, Any]] = {}

    def ask(self, prompt: str, selected: str | None = None) -> dict[str, Any]:
        context = {
            "widgets": self.widgets,
            "rowCounts": self.row_counts,
            "lastQueryPlan": self.last_plan,
            "selectedWidgetId": selected,
        }
        response = self.client.post(
            "/api/v1/agent-runs", json={"prompt": prompt, "context": context}, headers=self.headers
        )
        assert response.status_code == 201, response.text
        body: dict[str, Any] = response.json()
        updated = {w["widgetId"]: w for w in body["widgetsUpdated"]}
        self.widgets = [updated.get(w["widgetId"], w) for w in self.widgets] + body[
            "widgetsCreated"
        ]
        self.results.update(body["results"])
        for widget in self.widgets:
            result = body["results"].get(widget.get("datasetRef"))
            if result:
                self.row_counts[widget["widgetId"]] = result["rowCount"]
        for query in body["queries"]:
            if not query["reusedResult"]:
                self.last_plan = query["queryPlan"]
        return body

    def result_of(self, widget: dict[str, Any]) -> dict[str, Any]:
        return self.results[widget["datasetRef"]]
