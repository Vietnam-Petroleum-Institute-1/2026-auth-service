"""Agent orchestration: prompt → planner → governed query → visualization → run log.

The planner only proposes typed steps. Every plan is executed through QueryService (validation,
compilation, read-only execution), and every widget comes out of VisualizationPlanner.
"""

import time
from collections.abc import Awaitable
from dataclasses import dataclass, field
from typing import Any, TypeVar

from src.core.exceptions import DomainError, NotFoundError
from src.core.logging import logger
from src.models.agent_run import AgentRunModel
from src.modules.agent.repository import AgentRunRepository
from src.modules.agent.schemas import (
    AgentRunDetail,
    AgentRunRequest,
    AgentRunResponse,
    AgentRunSummary,
    Clarification,
    QueryTrace,
    RunStatus,
    StageTiming,
)
from src.modules.apps.schemas import AppContext, DatasetCatalog, SemanticCatalog
from src.modules.apps.service import AppRegistryService
from src.modules.planner.provider import PlannerProvider
from src.modules.planner.schemas import ConversationContext, PlannedStep, TraceEntry
from src.modules.query.schemas import Intent, QueryExecution, QueryPlan, QueryResult
from src.modules.query.service import QueryService
from src.modules.query.validator import QueryPlanValidationError
from src.modules.visualization.schemas import WidgetSpec
from src.modules.visualization.service import GAP, VisualizationPlanner, VisualRequest

T = TypeVar("T")
DEFAULT_ANCHOR = (80.0, 80.0)
# New widgets continue to the right until a row is this wide, then start a new row below.
ROW_WIDTH = 1250.0


@dataclass
class _Run:
    request_id: str
    provider_mode: str
    cursor: tuple[float, float]
    intent: Intent = "unsupported"
    status: RunStatus = "completed"
    error_code: str | None = None
    message: str = ""
    clarification: Clarification | None = None
    assumptions: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    created: list[WidgetSpec] = field(default_factory=list)
    updated: list[WidgetSpec] = field(default_factory=list)
    results: dict[str, QueryResult] = field(default_factory=dict)
    queries: list[QueryTrace] = field(default_factory=list)
    mapping: dict[str, list[str]] = field(default_factory=dict)
    trace: list[TraceEntry] = field(default_factory=list)
    stages: list[StageTiming] = field(default_factory=list)

    def clarify(self, code: str, question: str, choices: list[str]) -> None:
        self.status, self.error_code = "needs_clarification", code
        self.clarification = Clarification(code=code, question=question, choices=choices)
        self.message = question


class AgentService:
    def __init__(
        self,
        registry: AppRegistryService,
        query_service: QueryService,
        provider: PlannerProvider,
        repository: AgentRunRepository,
    ) -> None:
        self._registry = registry
        self._queries = query_service
        self._provider = provider
        self._repository = repository
        self._visuals = VisualizationPlanner()

    async def run(
        self, request: AgentRunRequest, context: AppContext, request_id: str
    ) -> AgentRunResponse:
        started = time.perf_counter()
        run = _Run(request_id, self._provider.mode, self._initial_cursor(request.context))
        logger.info(
            "agent.request_received", prompt_chars=len(request.prompt), app_id=context.app_id
        )
        try:
            await self._process(run, request, context)
        except QueryPlanValidationError as exc:
            choices = [c for issue in exc.issues for c in issue.choices]
            run.clarify(exc.code, exc.detail, choices[:12])
        except DomainError as exc:
            run.status, run.error_code, run.message = "failed", exc.code, exc.detail
        except Exception:
            run.status, run.error_code = "failed", "INTERNAL_ERROR"
            await self._record(run, request, context, started)
            raise
        response = await self._record(run, request, context, started)
        return response

    async def _process(self, run: _Run, request: AgentRunRequest, context: AppContext) -> None:
        catalog = await self._timed(
            run, "semantic.lookup", self._registry.get_catalog(context.app_id)
        )
        planned = await self._timed(
            run,
            "planner.resolve_intent",
            self._provider.plan(request.prompt, run.request_id, catalog, request.context),
        )
        run.trace, run.mapping, run.intent = planned.trace, planned.mapping, planned.intent
        run.assumptions.extend(planned.assumptions)
        if planned.status == "needs_clarification":
            run.clarify(
                planned.clarification_code or "CLARIFY",
                planned.clarification_question or "Could you rephrase that?",
                planned.choices,
            )
            return
        for step in planned.steps:
            await self._execute_step(run, step, catalog, context, request.context)
        run.message = self._summary(run)

    async def _execute_step(
        self,
        run: _Run,
        step: PlannedStep,
        catalog: SemanticCatalog,
        context: AppContext,
        conversation: ConversationContext,
    ) -> None:
        targets = {w.widget_id: w for w in conversation.widgets}
        if step.intent == "rename_widget":
            for widget_id in step.target_widget_ids:
                run.updated.append(targets[widget_id].model_copy(update={"title": step.new_title}))
            return
        if step.intent == "change_chart_type":
            self._change_type(run, step, targets, conversation)
            return
        if step.intent == "modify_query":
            for widget_id, plan in step.target_plans.items():
                await self._modify(run, step, plan, targets[widget_id], catalog, context)
            return
        assert step.query_plan is not None
        execution = await self._execute(run, step.query_plan, catalog, context)
        dataset = _dataset(catalog, step.query_plan.dataset_id)
        mark = time.perf_counter()
        if step.intent == "explain":
            spec = self._visuals.insight_widget(execution, dataset, run.cursor, run.provider_mode)
        else:
            visual = VisualRequest(
                component_hint=step.component_hint,
                style_hints=set(step.style_hints),
                anchor=run.cursor,
                planner_mode=run.provider_mode,
            )
            spec, notes = self._visuals.build(visual, execution, dataset)
            run.notes.extend(notes)
        run.cursor = (spec.layout.x + spec.layout.w + GAP, spec.layout.y)
        run.created.append(spec)
        run.queries[-1].widget_ids.append(spec.widget_id)
        self._stage(run, "visualization.plan", mark, spec.component_type)

    def _change_type(
        self,
        run: _Run,
        step: PlannedStep,
        targets: dict[str, WidgetSpec],
        conversation: ConversationContext,
    ) -> None:
        mark = time.perf_counter()
        for widget_id in step.target_widget_ids:
            spec = targets[widget_id]
            component = step.component_hint or spec.component_type
            updated = self._visuals.change_type(
                spec, component, conversation.row_counts.get(widget_id, 0)
            )
            run.updated.append(updated)
            if spec.query_plan:
                run.queries.append(
                    QueryTrace(
                        query_plan=spec.query_plan,
                        sql=None,
                        reused_result=True,
                        widget_ids=[widget_id],
                    )
                )
        self._stage(run, "visualization.plan", mark, f"type→{step.component_hint} (no SQL re-run)")

    async def _modify(
        self,
        run: _Run,
        step: PlannedStep,
        plan: QueryPlan,
        target: WidgetSpec,
        catalog: SemanticCatalog,
        context: AppContext,
    ) -> None:
        execution = await self._execute(run, plan, catalog, context)
        mark = time.perf_counter()
        visual = VisualRequest(
            component_hint=step.component_hint or target.component_type,
            anchor=(target.layout.x, target.layout.y),
            planner_mode=run.provider_mode,
        )
        if target.component_type == "insight":
            spec = self._visuals.insight_widget(
                execution, _dataset(catalog, plan.dataset_id), visual.anchor, run.provider_mode
            )
        else:
            spec, notes = self._visuals.build(visual, execution, _dataset(catalog, plan.dataset_id))
            run.notes.extend(notes)
        spec = spec.model_copy(update={"widget_id": target.widget_id, "layout": target.layout})
        run.updated.append(spec)
        run.queries[-1].widget_ids.append(spec.widget_id)
        self._stage(run, "visualization.plan", mark, spec.component_type)

    async def _execute(
        self, run: _Run, plan: QueryPlan, catalog: SemanticCatalog, context: AppContext
    ) -> QueryExecution:
        execution = await self._queries.run(plan, context, catalog)
        for stage, duration in execution.stage_ms.items():
            run.stages.append(StageTiming(stage=stage, duration_ms=duration))
        for note in execution.assumptions:
            if note not in run.assumptions:
                run.assumptions.append(note)
        run.results[execution.result.query_run_id] = execution.result
        run.queries.append(
            QueryTrace(
                query_plan=plan,
                sql=execution.compiled.sql,
                params=execution.compiled.params,
                fingerprint=execution.compiled.fingerprint,
                row_count=execution.result.row_count,
                duration_ms=execution.duration_ms,
            )
        )
        return execution

    async def _timed(self, run: _Run, stage: str, awaitable: Awaitable[T]) -> T:
        mark = time.perf_counter()
        try:
            value = await awaitable
        except Exception:
            self._stage(run, stage, mark, status="error")
            raise
        self._stage(run, stage, mark)
        return value

    @staticmethod
    def _stage(
        run: _Run, stage: str, mark: float, detail: str | None = None, status: str = "ok"
    ) -> None:
        duration = round((time.perf_counter() - mark) * 1000, 3)
        run.stages.append(
            StageTiming(stage=stage, duration_ms=duration, detail=detail, status=status)
        )
        logger.info(stage, duration_ms=duration, status=status, detail=detail)

    @staticmethod
    def _initial_cursor(conversation: ConversationContext) -> tuple[float, float]:
        if conversation.anchor:
            return conversation.anchor.x, conversation.anchor.y
        if not conversation.widgets:
            return DEFAULT_ANCHOR
        left = min(w.layout.x for w in conversation.widgets)
        last = conversation.widgets[-1].layout
        if last.x + last.w - left < ROW_WIDTH:
            return last.x + last.w + GAP, last.y
        bottom = max(w.layout.y + w.layout.h for w in conversation.widgets)
        return left, bottom + GAP * 2

    @staticmethod
    def _summary(run: _Run) -> str:
        parts: list[str] = []
        rows = sum(q.row_count for q in run.queries if not q.reused_result)
        if run.created:
            kinds = ", ".join(w.component_type.replace("_", " ") for w in run.created)
            parts.append(f"Added {len(run.created)} widget(s): {kinds}.")
        if run.updated:
            parts.append(f"Updated {len(run.updated)} widget(s).")
        sql_runs = [q for q in run.queries if not q.reused_result]
        if sql_runs:
            noun = "query" if len(sql_runs) == 1 else "queries"
            parts.append(f"Ran {len(sql_runs)} governed SQL {noun} ({rows} rows).")
        elif run.queries:
            parts.append("No SQL re-run needed — reused the existing result.")
        return " ".join(parts) or "Nothing to change."

    async def _record(
        self, run: _Run, request: AgentRunRequest, context: AppContext, started: float
    ) -> AgentRunResponse:
        duration = round((time.perf_counter() - started) * 1000, 2)
        response = AgentRunResponse(
            run_id="",
            request_id=run.request_id,
            status=run.status,
            intent=run.intent,
            provider_mode=run.provider_mode,
            message=run.message or "The request could not be completed.",
            assumptions=run.assumptions,
            notes=run.notes,
            clarification=run.clarification,
            widgets_created=run.created,
            widgets_updated=run.updated,
            results=run.results,
            queries=run.queries,
            mapping=run.mapping,
            trace=run.trace,
            stages=run.stages,
            duration_ms=duration,
        )
        trace = self._log_payload(response)
        model = await self._repository.save(
            AgentRunModel(
                request_id=run.request_id,
                app_id=context.app_id,
                user_id=context.user_id,
                canvas_id=request.canvas_id,
                prompt=request.prompt[:1000],
                intent=run.intent,
                status=run.status,
                provider_mode=run.provider_mode,
                error_code=run.error_code,
                row_count=sum(q.row_count for q in run.queries),
                widget_count=len(run.created) + len(run.updated),
                duration_ms=duration,
                trace=trace,
            )
        )
        await self._repository.append_jsonl(
            {
                "event_name": "agent.run_completed",
                "run_id": model.id,
                "request_id": run.request_id,
                "app_id": context.app_id,
                "user_id": context.user_id,
                "canvas_id": request.canvas_id,
                "prompt": request.prompt[:500],
                "status": run.status,
                "error_code": run.error_code,
                "duration_ms": duration,
                **trace,
            }
        )
        logger.info(
            "agent.run_completed",
            run_id=model.id,
            status=run.status,
            intent=run.intent,
            error_code=run.error_code,
            duration_ms=duration,
        )
        return response.model_copy(update={"run_id": model.id})

    @staticmethod
    def _log_payload(response: AgentRunResponse) -> dict[str, Any]:
        # Rows are never logged — only shapes, SQL, fingerprints and counts.
        return {
            "intent": response.intent,
            "provider_mode": response.provider_mode,
            "mapping": response.mapping,
            "assumptions": response.assumptions,
            "clarification": response.clarification.model_dump()
            if response.clarification
            else None,
            "planner_trace": [t.model_dump() for t in response.trace],
            "queries": [
                {
                    "query_plan": q.query_plan.model_dump(mode="json"),
                    "sql": q.sql,
                    "fingerprint": q.fingerprint,
                    "row_count": q.row_count,
                    "duration_ms": q.duration_ms,
                    "reused_result": q.reused_result,
                    "widget_ids": q.widget_ids,
                }
                for q in response.queries
            ],
            "widgets": [
                {"widget_id": w.widget_id, "component_type": w.component_type, "title": w.title}
                for w in [*response.widgets_created, *response.widgets_updated]
            ],
            "stages": [s.model_dump() for s in response.stages],
        }

    async def list_runs(
        self, context: AppContext, limit: int, offset: int
    ) -> tuple[list[AgentRunSummary], int]:
        rows, total = await self._repository.list_for_app(
            context.app_id, limit, offset, context.user_id
        )
        return [self._summary_of(r) for r in rows], total

    async def get_run(self, run_id: str, context: AppContext) -> AgentRunDetail:
        row = await self._repository.get(run_id, context.app_id, context.user_id)
        if row is None:
            raise NotFoundError("Agent run not found.", "RUN_NOT_FOUND")
        return AgentRunDetail(**self._summary_of(row).model_dump(), trace=row.trace)

    @staticmethod
    def _summary_of(row: AgentRunModel) -> AgentRunSummary:
        return AgentRunSummary(
            run_id=row.id,
            request_id=row.request_id,
            prompt=row.prompt,
            intent=row.intent,
            status=row.status,
            provider_mode=row.provider_mode,
            error_code=row.error_code,
            row_count=row.row_count,
            widget_count=row.widget_count,
            duration_ms=row.duration_ms,
            created_at=row.created_at,
        )


def _dataset(catalog: SemanticCatalog, dataset_id: str) -> DatasetCatalog:
    return next(d for d in catalog.datasets if d.dataset.id == dataset_id)
