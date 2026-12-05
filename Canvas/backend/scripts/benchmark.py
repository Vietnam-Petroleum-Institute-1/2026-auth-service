"""Latency benchmark against a running API (no LLM involved).

    python scripts/benchmark.py --rounds 20 --out ../artifacts/benchmark

Measures client-observed latency and the server-reported stage timings of /agent-runs for the
golden prompts, plus /query-runs (refresh path). Writes JSON + Markdown summaries.
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

PROMPTS = {
    "operations": [
        "Show actual and plan production by month for Site A in 2026",
        "Compare production by site in 2025",
        "Plan completion rate by product group in 2025",
        "Average inventory by product for the last 6 months",
        "Show production for a product that does not exist",
    ],
    "sales": [
        "Show revenue by month for 2026",
        "Compare revenue by region in 2025",
        "Revenue share by category in Q2 2025",
        "Add a KPI for average order value in 2025",
    ],
}


def percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, round(pct / 100 * (len(ordered) - 1))))
    return round(ordered[index], 2)


def summarize(values: list[float]) -> dict[str, float]:
    return {
        "n": len(values),
        "p50_ms": percentile(values, 50),
        "p95_ms": percentile(values, 95),
        "max_ms": round(max(values), 2),
        "mean_ms": round(statistics.fmean(values), 2),
    }


def token(client: httpx.Client, app_id: str) -> dict[str, str]:
    response = client.post("/api/v1/context-tokens", json={"appId": app_id, "userId": "an.analyst"})
    response.raise_for_status()
    return {"Authorization": f"Bearer {response.json()['accessToken']}"}


def run(base_url: str, rounds: int) -> dict[str, Any]:
    client_ms: list[float] = []
    server_ms: list[float] = []
    sql_ms: list[float] = []
    planner_ms: list[float] = []
    refresh_ms: list[float] = []
    plans: list[tuple[dict[str, str], dict[str, Any]]] = []
    with httpx.Client(base_url=base_url, timeout=30) as client:
        headers = {app: token(client, app) for app in PROMPTS}
        for app, prompts in PROMPTS.items():  # warm-up: catalog cache + connections
            client.post("/api/v1/agent-runs", json={"prompt": prompts[0]}, headers=headers[app])
        for _ in range(rounds):
            for app, prompts in PROMPTS.items():
                for prompt in prompts:
                    started = time.perf_counter()
                    response = client.post(
                        "/api/v1/agent-runs", json={"prompt": prompt}, headers=headers[app]
                    )
                    client_ms.append((time.perf_counter() - started) * 1000)
                    response.raise_for_status()  # 429 means the 120/min agent limit was hit
                    body = response.json()
                    server_ms.append(body["durationMs"])
                    for stage in body["stages"]:
                        if stage["stage"] == "query.execute":
                            sql_ms.append(stage["durationMs"])
                        if stage["stage"] == "planner.resolve_intent":
                            planner_ms.append(stage["durationMs"])
                    if body["queries"]:
                        plans.append((headers[app], body["queries"][0]["queryPlan"]))
        for auth, plan in plans:
            started = time.perf_counter()
            client.post("/api/v1/query-runs", json={"queryPlan": plan}, headers=auth)
            refresh_ms.append((time.perf_counter() - started) * 1000)
    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "base_url": base_url,
        "rounds": rounds,
        "agent_runs_client": summarize(client_ms),
        "agent_runs_server": summarize(server_ms),
        "planner_stage": summarize(planner_ms),
        "sql_execute_stage": summarize(sql_ms),
        "query_runs_refresh_client": summarize(refresh_ms),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--rounds", type=int, default=20)
    parser.add_argument("--out", type=Path, default=Path("../artifacts/benchmark"))
    args = parser.parse_args()
    report = run(args.base_url, args.rounds)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "latency.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    rows = [
        f"| {name} | {v['n']} | {v['p50_ms']} | {v['p95_ms']} | {v['max_ms']} |"
        for name, v in report.items()
        if isinstance(v, dict)
    ]
    table = "| Measure | n | p50 ms | p95 ms | max ms |\n|---|---|---|---|---|\n" + "\n".join(rows)
    (args.out / "latency.md").write_text(table + "\n", encoding="utf-8")
    print(table)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
