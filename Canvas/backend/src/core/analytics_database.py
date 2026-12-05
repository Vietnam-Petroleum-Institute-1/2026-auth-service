"""Read-only access to the per-app analytics SQLite files.

Stdlib sqlite3 (not SQLAlchemy) is used deliberately: it exposes `mode=ro` URIs, `query_only`
and `set_progress_handler`, which together give a hard read-only guarantee and a per-query time
budget (ADR-006). Calls run on a worker thread so the event loop never blocks.
"""

import asyncio
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_PROGRESS_STEPS = 2_000


class QueryTimeoutError(Exception):
    pass


class AnalyticsDatabaseMissingError(Exception):
    pass


@dataclass(frozen=True)
class RawResult:
    columns: list[str]
    rows: list[tuple[Any, ...]]
    truncated: bool
    duration_ms: float


def _connect(path: Path) -> sqlite3.Connection:
    if not path.is_file():
        raise AnalyticsDatabaseMissingError(path.name)
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, check_same_thread=False)
    conn.execute("PRAGMA query_only = ON")
    return conn


def _execute(
    path: Path, sql: str, params: dict[str, Any], max_rows: int, timeout_ms: int
) -> RawResult:
    started = time.perf_counter()
    deadline = started + timeout_ms / 1000
    conn = _connect(path)
    try:
        # Returning non-zero from the progress handler aborts the running statement.
        conn.set_progress_handler(lambda: int(time.perf_counter() > deadline), _PROGRESS_STEPS)
        try:
            cursor = conn.execute(sql, params)
            rows = cursor.fetchmany(max_rows + 1)
        except sqlite3.OperationalError as exc:
            if "interrupted" in str(exc):
                raise QueryTimeoutError(f"exceeded {timeout_ms} ms") from exc
            raise
        columns = [d[0] for d in cursor.description or []]
    finally:
        conn.close()
    truncated = len(rows) > max_rows
    return RawResult(
        columns=columns,
        rows=rows[:max_rows],
        truncated=truncated,
        duration_ms=round((time.perf_counter() - started) * 1000, 2),
    )


async def run_readonly(
    path: Path, sql: str, params: dict[str, Any], max_rows: int, timeout_ms: int
) -> RawResult:
    return await asyncio.to_thread(_execute, path, sql, params, max_rows, timeout_ms)
