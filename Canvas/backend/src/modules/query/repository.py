"""The only layer that executes analytics SQL — on a read-only connection with limits."""

from pathlib import Path

from src.core.analytics_database import RawResult, run_readonly
from src.modules.query.schemas import CompiledQuery


class QueryRepository:
    async def execute(
        self, db_path: Path, compiled: CompiledQuery, max_rows: int, timeout_ms: int
    ) -> RawResult:
        return await run_readonly(db_path, compiled.sql, compiled.params, max_rows, timeout_ms)
