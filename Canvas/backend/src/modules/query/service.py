"""Governed execution: validate → compile → execute (read-only) → normalise → log."""

import time

from src.core.analytics_database import QueryTimeoutError
from src.core.config import get_settings
from src.core.exceptions import DomainError
from src.core.logging import logger
from src.modules.apps.schemas import AppContext, SemanticCatalog
from src.modules.apps.service import AppRegistryService
from src.modules.query.compiler import SqlCompiler
from src.modules.query.normalizer import ResultNormalizer
from src.modules.query.repository import QueryRepository
from src.modules.query.schemas import QueryExecution, QueryPlan
from src.modules.query.validator import QueryPlanValidator


class QueryTimeoutDomainError(DomainError):
    status_code = 504
    title = "Query Timeout"


class QueryService:
    def __init__(self, registry: AppRegistryService, repository: QueryRepository) -> None:
        settings = get_settings()
        self._registry = registry
        self._repository = repository
        self._validator = QueryPlanValidator(settings.query_max_range_days)
        self._compiler = SqlCompiler()
        self._normalizer = ResultNormalizer()
        self._max_rows = settings.query_max_rows
        self._timeout_ms = settings.query_timeout_ms

    async def run(
        self, plan: QueryPlan, context: AppContext, catalog: SemanticCatalog | None = None
    ) -> QueryExecution:
        started = time.perf_counter()
        catalog = catalog or await self._registry.get_catalog(context.app_id)
        stage_ms: dict[str, float] = {}
        mark = time.perf_counter()
        resolved = self._validator.validate(plan, catalog, context.app_id)
        stage_ms["query_plan.validate"], mark = _elapsed(mark), time.perf_counter()
        compiled = self._compiler.compile(resolved)
        stage_ms["sql.compile"], mark = _elapsed(mark), time.perf_counter()
        try:
            raw = await self._repository.execute(
                self._registry.database_path(context.app_id),
                compiled,
                min(plan.limit, self._max_rows),
                self._timeout_ms,
            )
        except QueryTimeoutError as exc:
            logger.error("query.timeout", fingerprint=compiled.fingerprint, app_id=context.app_id)
            raise QueryTimeoutDomainError(
                "The query took too long. Narrow the period or filters.", "QUERY_TIMEOUT"
            ) from exc
        stage_ms["query.execute"], mark = _elapsed(mark), time.perf_counter()
        result = self._normalizer.normalize(raw, resolved)
        stage_ms["result.normalize"] = _elapsed(mark)
        duration = round((time.perf_counter() - started) * 1000, 2)
        logger.info(
            "query.executed",
            app_id=context.app_id,
            dataset_id=plan.dataset_id,
            fingerprint=compiled.fingerprint,
            query_run_id=result.query_run_id,
            row_count=result.row_count,
            truncated=result.truncated,
            sql_ms=raw.duration_ms,
            duration_ms=duration,
        )
        return QueryExecution(
            query_plan=plan,
            compiled=compiled,
            result=result,
            duration_ms=duration,
            stage_ms=stage_ms,
            assumptions=resolved.assumptions,
        )


def _elapsed(mark: float) -> float:
    return round((time.perf_counter() - mark) * 1000, 3)
