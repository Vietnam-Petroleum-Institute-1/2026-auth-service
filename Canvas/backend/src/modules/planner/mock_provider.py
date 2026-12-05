"""MockPlannerProvider — a deterministic rule engine, NOT a language model.

It recognises a documented set of intents and phrasings (EN + unaccented VI), maps them to the
app's semantic catalog and emits typed QueryPlans. Anything it cannot map becomes a clarification
question; it never fabricates data and never writes SQL.
"""

import re
from dataclasses import dataclass, field
from datetime import date

from src.modules.apps.schemas import DatasetCatalog, SemanticCatalog
from src.modules.planner.schemas import (
    ConversationContext,
    PlannedStep,
    PlannerResult,
    TraceEntry,
)
from src.modules.planner.semantic_mapper import DatasetMatch, SemanticMapper, find_foreign_terms
from src.modules.planner.text import normalize
from src.modules.planner.time_parser import TimeSpec, month_end, parse_time
from src.modules.query.schemas import Intent, PlanFilter, QueryPlan, TimeRange
from src.modules.visualization.formatting import range_label
from src.modules.visualization.schemas import CHART_TYPES, WidgetSpec

SQL_GUARD = re.compile(
    r"\bselect\b[\s\S]+\bfrom\b|\b(?:insert\s+into|update\s+\w+\s+set|delete\s+from|"
    r"drop\s+(?:table|view|database)|alter\s+table|create\s+table|union\s+(?:all\s+)?select|"
    r"pragma|attach\s+database|exec(?:ute)?\s*\()",
    re.IGNORECASE,
)
HELP = re.compile(r"^\s*(?:help|\?|what can you do|examples?|huong dan|tro giup|giup toi)\s*$")
EXPLAIN = re.compile(
    r"\b(?:explain|why|insights?|analy[sz]e|analysis|summari[sz]e|missed|fell short|"
    r"giai thich|phan tich|tai sao|nhan xet|khong dat|tom tat)\b"
)
RENAME = re.compile(
    r"(?:rename|retitle|(?:change|set) the title|đổi tên|đặt tên|đổi tiêu đề|doi ten|doi tieu de)"
    r"(?:\s+(?:it|this|the chart|the widget|widget|chart|biểu đồ|bieu do))?\s+"
    r"(?:to|as|thành|là|thanh|la)\s+[\"“']?(?P<title>[^\"”']{1,120})[\"”']?\s*$",
    re.IGNORECASE,
)
EDIT_VERBS = re.compile(
    r"\b(?:change|switch|convert|turn|make|instead|filter|only|limit|restrict|update|apply|"
    r"show only|doi|chuyen|thay|loc|chi|cap nhat|ap dung)\b"
)
ADD_VERBS = re.compile(r"\b(?:add|also|plus|another|them|bo sung)\b")
CLEAR_FILTERS = re.compile(
    r"\b(?:remove|clear|reset)\s+(?:all\s+)?(?:the\s+)?filters?\b|\bbo (?:het )?loc\b|"
    r"\ball (?:sites|products|regions|categories)\b|\btat ca (?:nha may|san pham|khu vuc)\b"
)
KPI = re.compile(
    r"\bkpis?\b|\bscorecard\b|\bthe chi so\b|\bchi so\b|\bheadline (?:number|figure)\b"
)
TABLE = re.compile(
    r"\btable\b|\bgrid\b|\bbang du lieu\b|\bbang chi tiet\b|\bdang bang\b|\bmot bang\b|"
    r"\b1 bang\b|\bthem bang\b|\bbang (?:chenh lech|so lieu|tong hop)\b"
)
CHART_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("stacked_bar", re.compile(r"\bstacked(?: bar| column)?\b|\bcot chong\b|\bbieu do chong\b")),
    ("horizontal_bar", re.compile(r"\bhorizontal(?: bar)?\b|\b(?:cot|thanh) ngang\b")),
    ("donut", re.compile(r"\bdo(?:ugh)?nut\b|\bvanh khuyen\b")),
    ("pie", re.compile(r"\bpie\b|\bbieu do tron\b|\b(?:sang|dang) tron\b")),
    ("combo", re.compile(r"\bcombo\b|\bcombination\b|\bket hop\b")),
    ("area", re.compile(r"\barea\b|\bbieu do mien\b")),
    ("line", re.compile(r"\bline\b|\bbieu do duong\b|\b(?:sang|dang) duong\b")),
    ("bar", re.compile(r"\bbar\b|\bcolumns?\b|\bbieu do cot\b|\b(?:sang|dang) cot\b")),
]
SHARE = re.compile(
    r"\bshare\b|\bproportion\b|\bmix\b|\bbreakdown\b|\bcontribution\b|\bty trong\b|\bco cau\b"
)
TREND = re.compile(r"\btrend\b|\bover time\b|\bxu huong\b")
COMPOUND_SPLIT = re.compile(
    r"\s+(?:and|va|,)\s+(?:also\s+)?(?:add\s+|them\s+)?(?:a\s+|an\s+|one\s+|mot\s+)?"
    r"(?=(?:kpi|table|bang|chart|bieu do|line|bar|pie)\b)"
)
ORDINAL = re.compile(
    r"\b(?P<ord>first|1st|second|2nd|third|3rd|last|latest|previous)\s+"
    r"(?P<kind>chart|graph|table|kpi|widget)\b|"
    r"\b(?P<kind_vi>bieu do|bang|kpi|widget)\s+(?P<ord_vi>dau tien|thu nhat|thu hai|thu ba|"
    r"cuoi cung|cuoi|moi nhat)\b"
)
ORDINAL_INDEX = {
    "first": 0,
    "1st": 0,
    "dau tien": 0,
    "thu nhat": 0,
    "second": 1,
    "2nd": 1,
    "thu hai": 1,
    "third": 2,
    "3rd": 2,
    "thu ba": 2,
    "last": -1,
    "latest": -1,
    "previous": -1,
    "cuoi": -1,
    "cuoi cung": -1,
    "moi nhat": -1,
}
CHART_COMPONENTS = set(CHART_TYPES)
PLAN_DETAIL_METRICS = ["actual_qty", "plan_qty", "variance", "variance_pct"]

EXAMPLES = {
    "operations": [
        "Show actual and plan production by month for Site A in 2026",
        "Add a KPI showing total actual production",
        "Compare production by site in 2025",
        "Average inventory by product for the last 6 months",
    ],
    "sales": [
        "Show revenue by month for 2026",
        "Compare revenue by region",
        "Add a KPI for average order value",
        "Revenue share by category in 2025",
    ],
}


@dataclass
class _Fragment:
    text: str
    match: DatasetMatch
    catalog: DatasetCatalog
    time: TimeSpec
    component: str | None
    style: list[str]
    trace: list[TraceEntry] = field(default_factory=list)


class _ClarifyError(Exception):
    def __init__(self, code: str, question: str, choices: list[str] | None = None) -> None:
        super().__init__(question)
        self.code = code
        self.question = question
        self.choices = choices or []


class MockPlannerProvider:
    mode = "mock"

    async def plan(
        self,
        prompt: str,
        request_id: str,
        catalog: SemanticCatalog,
        context: ConversationContext,
    ) -> PlannerResult:
        trace: list[TraceEntry] = []
        assumptions: list[str] = []
        try:
            steps, mapping = self._plan(prompt, request_id, catalog, context, trace, assumptions)
        except _ClarifyError as clarify:
            trace.append(TraceEntry(rule="clarify", detail=clarify.code))
            return PlannerResult(
                status="needs_clarification",
                intent="help" if clarify.code == "HELP" else "unsupported",
                clarification_question=clarify.question,
                clarification_code=clarify.code,
                choices=clarify.choices,
                trace=trace,
            )
        return PlannerResult(
            status="planned",
            intent=steps[0].intent,
            steps=steps,
            assumptions=assumptions,
            mapping=mapping,
            trace=trace,
        )

    # ── top-level routing ──────────────────────────────────────────────────────────────
    def _plan(
        self,
        prompt: str,
        request_id: str,
        catalog: SemanticCatalog,
        context: ConversationContext,
        trace: list[TraceEntry],
        assumptions: list[str],
    ) -> tuple[list[PlannedStep], dict[str, list[str]]]:
        if SQL_GUARD.search(prompt):
            trace.append(TraceEntry(rule="raw_sql_guard", detail="prompt contains SQL syntax"))
            raise _ClarifyError(
                "RAW_SQL_REJECTED",
                "I can't run SQL typed into the chat. Ask in business terms instead, "
                "for example one of these:",
                EXAMPLES.get(catalog.app_id, []),
            )
        norm = normalize(prompt)
        trace.append(TraceEntry(rule="normalize", detail=norm))
        if not norm or HELP.match(norm):
            raise _ClarifyError(
                "HELP", "Here are questions I can answer:", EXAMPLES.get(catalog.app_id, [])
            )

        target = self._resolve_target(norm, context, trace)
        rename = RENAME.search(prompt.strip())
        if rename and target:
            trace.append(TraceEntry(rule="rename_widget", detail=target.widget_id))
            title = rename.group("title").strip()
            return [
                PlannedStep(
                    intent="rename_widget", target_widget_ids=[target.widget_id], new_title=title
                )
            ], {"title": [title]}

        steps: list[PlannedStep] = []
        mapping: dict[str, list[str]] = {}
        fragments = [f for f in COMPOUND_SPLIT.split(norm) if f.strip()]
        if len(fragments) > 1:
            trace.append(TraceEntry(rule="compound_split", detail=" | ".join(fragments)))
        for index, text in enumerate(fragments):
            fragment = self._analyse(text, prompt, catalog, context, target)
            trace.extend(fragment.trace)
            step = self._route(fragment, index, request_id, catalog, context, target, assumptions)
            trace.append(TraceEntry(rule=f"intent:{step.intent}", detail=text))
            steps.append(step)
            self._merge_mapping(mapping, fragment, step)
        return steps, mapping

    def _route(
        self,
        frag: _Fragment,
        index: int,
        request_id: str,
        catalog: SemanticCatalog,
        context: ConversationContext,
        target: WidgetSpec | None,
        assumptions: list[str],
    ) -> PlannedStep:
        match = frag.match
        has_changes = bool(
            match.filters or frag.time.has_range or frag.time.grain or match.dimension_ids
        ) or bool(CLEAR_FILTERS.search(frag.text))
        rid = f"{request_id}-{index}"

        if EXPLAIN.search(frag.text):
            return self._explain(frag, rid, catalog, context, target, assumptions)

        if match.unknown_entities and not match.filters:
            self._raise_unknown_entity(frag)

        is_type_change = frag.component in CHART_COMPONENTS | {"table"} and not (
            match.metric_ids or has_changes
        )
        if is_type_change and not ADD_VERBS.search(frag.text):
            chart_target = target or self._only_chart(context)
            if chart_target is None:
                raise _ClarifyError(
                    "TARGET_REQUIRED",
                    "Which widget should I change? Right-click it and choose "
                    "'Ask about this widget', or say 'the first chart'.",
                )
            frag.trace.append(TraceEntry(rule="change_chart_type", detail=str(frag.component)))
            return PlannedStep(
                intent="change_chart_type",
                component_hint=frag.component,
                target_widget_ids=[chart_target.widget_id],
            )

        edit_like = bool(EDIT_VERBS.search(frag.text)) and not ADD_VERBS.search(frag.text)
        if (
            has_changes
            and (target is not None or edit_like)
            and (not match.metric_ids or target is not None)
        ):
            targets = [target] if target else self._data_widgets(context, frag.catalog)
            if targets:
                return self._modify(frag, rid, targets, assumptions)

        if match.metric_ids:
            return self._create(frag, rid, catalog, context, assumptions)

        foreign = find_foreign_terms(frag.text, catalog.foreign_terms)
        if foreign:
            hit = foreign[0]
            frag.trace.append(TraceEntry(rule="cross_app_term", detail=hit.term))
            raise _ClarifyError(
                "CROSS_APP_METRIC",
                f"'{hit.term}' belongs to {hit.app_name}, which is not available in "
                f"{catalog.app_name}. Open the {hit.app_name} canvas to analyse it, or ask about:",
                [m.label for d in catalog.datasets for m in d.dataset.metrics][:8],
            )
        if frag.component and not match.metric_ids and context.last_query_plan:
            return self._create(frag, rid, catalog, context, assumptions, reuse_metrics=True)
        raise _ClarifyError(
            "UNMAPPED_REQUEST",
            "I couldn't match that to a known measure. Try one of these:",
            EXAMPLES.get(catalog.app_id, []),
        )

    # ── fragment analysis ──────────────────────────────────────────────────────────────
    def _analyse(
        self,
        text: str,
        original: str,
        catalog: SemanticCatalog,
        context: ConversationContext,
        target: WidgetSpec | None,
    ) -> _Fragment:
        preferred = target.query_plan.dataset_id if target and target.query_plan else None
        if preferred is None and context.last_query_plan:
            preferred = context.last_query_plan.dataset_id
        candidates = [(SemanticMapper(d).map(text, original), d) for d in catalog.datasets]
        # Highest score wins; ties go to the dataset already in use on the canvas.
        match, dataset = max(
            candidates,
            key=lambda c: (c[0].score, c[1].dataset.id == preferred),
        )
        if target and target.query_plan and not match.metric_ids:
            match, dataset = next(
                (c for c in candidates if c[1].dataset.id == target.query_plan.dataset_id),
                (match, dataset),
            )
        reference = date.fromisoformat(dataset.max_date)
        time = parse_time(text, reference)
        component = self._component(text)
        style = [s for s, rx in (("share", SHARE), ("trend", TREND)) if rx.search(text)]
        trace = [
            TraceEntry(
                rule="semantic_mapping", detail=f"dataset={dataset.dataset.id} {match.terms}"
            ),
            TraceEntry(
                rule="time_parse",
                detail=f"{time.start}..{time.end} grain={time.grain} hits={list(time.matched)}",
            ),
        ]
        if component:
            trace.append(TraceEntry(rule="component", detail=component))
        return _Fragment(text, match, dataset, time, component, style, trace)

    @staticmethod
    def _component(text: str) -> str | None:
        if KPI.search(text):
            return "kpi"
        if TABLE.search(text):
            return "table"
        for name, pattern in CHART_PATTERNS:
            if pattern.search(text):
                return name
        return None

    # ── intent builders ────────────────────────────────────────────────────────────────
    def _create(
        self,
        frag: _Fragment,
        rid: str,
        catalog: SemanticCatalog,
        context: ConversationContext,
        assumptions: list[str],
        reuse_metrics: bool = False,
    ) -> PlannedStep:
        dataset = frag.catalog
        base = context.last_query_plan
        if base and base.dataset_id != dataset.dataset.id:
            base = None
        metric_ids = list(frag.match.metric_ids)
        if reuse_metrics and base:
            metric_ids = list(base.metric_ids)
            assumptions.append("Using the measures from your previous request.")
        available = {m.id for m in dataset.dataset.metrics}
        has_plan = {"actual_qty", "plan_qty"} <= available

        intent: Intent = "create_visualization"
        dims = list(frag.match.dimension_ids)
        grain = frag.time.grain
        if frag.component == "kpi":
            intent, dims, grain = "add_kpi", [], "none"
            if metric_ids == ["actual_qty"] and has_plan:
                metric_ids = ["actual_qty", "completion_rate"]
                frag.trace.append(TraceEntry(rule="kpi_with_attainment", detail="+completion_rate"))
        elif frag.component == "table":
            intent = "add_table"
            if has_plan and {"variance", "variance_pct"} & set(metric_ids):
                metric_ids = list(dict.fromkeys(PLAN_DETAIL_METRICS + metric_ids))
                frag.trace.append(TraceEntry(rule="variance_table_detail", detail=str(metric_ids)))
        if grain is None:
            grain = "none" if dims else "month"

        is_add = bool(ADD_VERBS.search(frag.text)) or frag.component in ("kpi", "table")
        filters = self._filters(frag.match)
        if not filters and base and is_add and base.filters:
            filters = list(base.filters)
            assumptions.append("Kept the filters from your previous request.")
        start, end = self._range(frag, base, dataset, assumptions)
        start, end = self._align_for_plan(metric_ids, dataset, start, end)
        if intent == "add_kpi" and self._uses_plan(metric_ids, dataset):
            latest = date.fromisoformat(dataset.max_date)
            if end > month_end(latest.year, latest.month):
                end = month_end(latest.year, latest.month)
                through = range_label(TimeRange(start=end.replace(day=1), end=end))
                assumptions.append(
                    f"KPI compares actual with plan through {through}, "
                    "the latest month with actuals."
                )
        plan = QueryPlan(
            request_id=rid,
            app_id=catalog.app_id,
            dataset_id=dataset.dataset.id,
            metric_ids=metric_ids,
            dimension_ids=dims,
            filters=filters,
            time_range=TimeRange(start=start, end=end),
            time_grain=grain,
            intent=intent,
        )
        component = frag.component if frag.component != "kpi" or not dims else None
        return PlannedStep(
            intent=intent, query_plan=plan, component_hint=component, style_hints=frag.style
        )

    def _modify(
        self, frag: _Fragment, rid: str, targets: list[WidgetSpec], assumptions: list[str]
    ) -> PlannedStep:
        plans: dict[str, QueryPlan] = {}
        for widget in targets:
            assert widget.query_plan is not None
            plans[widget.widget_id] = self._apply_changes(widget.query_plan, frag, rid)
        if len(targets) > 1:
            assumptions.append(
                f"Applied the change to all {len(targets)} data widgets on the canvas."
            )
        frag.trace.append(TraceEntry(rule="modify_query", detail=",".join(plans)))
        return PlannedStep(
            intent="modify_query",
            query_plan=next(iter(plans.values())),
            component_hint=frag.component,
            target_widget_ids=list(plans),
            target_plans=plans,
        )

    def _apply_changes(self, base: QueryPlan, frag: _Fragment, rid: str) -> QueryPlan:
        filters = {f.dimension_id: f for f in base.filters}
        if CLEAR_FILTERS.search(frag.text):
            filters = {}
        for flt in self._filters(frag.match):
            filters[flt.dimension_id] = flt
        metric_ids = frag.match.metric_ids or base.metric_ids
        start, end = base.time_range.start, base.time_range.end
        if frag.time.has_range:
            assert frag.time.start and frag.time.end
            start, end = frag.time.start, frag.time.end
        start, end = self._align_for_plan(metric_ids, frag.catalog, start, end)
        grain = frag.time.grain or base.time_grain
        dims = frag.match.dimension_ids or base.dimension_ids
        if base.time_grain == "none" and not frag.time.grain and not frag.match.dimension_ids:
            dims = base.dimension_ids
        return base.model_copy(
            update={
                "request_id": rid,
                "metric_ids": metric_ids,
                "dimension_ids": dims,
                "filters": list(filters.values()),
                "time_range": TimeRange(start=start, end=end),
                "time_grain": grain,
                "intent": "modify_query",
            }
        )

    def _explain(
        self,
        frag: _Fragment,
        rid: str,
        catalog: SemanticCatalog,
        context: ConversationContext,
        target: WidgetSpec | None,
        assumptions: list[str],
    ) -> PlannedStep:
        base = target.query_plan if target and target.query_plan else context.last_query_plan
        if base is None or base.dataset_id != frag.catalog.dataset.id:
            if not frag.match.metric_ids:
                raise _ClarifyError(
                    "EXPLAIN_NEEDS_CONTEXT",
                    "What should I explain? Select a widget first or name a measure, e.g.:",
                    EXAMPLES.get(frag.catalog.dataset.id, [])[:2],
                )
            base = self._create(frag, rid, catalog, context, assumptions).query_plan
            assert base is not None
        plan = self._apply_changes(base, frag, rid)
        available = {m.id for m in frag.catalog.dataset.metrics}
        if {"actual_qty", "plan_qty"} <= available and (
            {"actual_qty", "plan_qty", "variance", "variance_pct", "completion_rate"}
            & set(plan.metric_ids)
            or "plan" in frag.text
        ):
            grain = plan.time_grain if plan.time_grain != "none" else "month"
            start, end = self._align_for_plan(
                PLAN_DETAIL_METRICS, frag.catalog, plan.time_range.start, plan.time_range.end
            )
            plan = plan.model_copy(
                update={
                    "metric_ids": PLAN_DETAIL_METRICS,
                    "dimension_ids": [],
                    "time_grain": grain,
                    "time_range": TimeRange(start=start, end=end),
                }
            )
        plan = plan.model_copy(update={"intent": "explain"})
        frag.trace.append(TraceEntry(rule="explain", detail=plan.dataset_id))
        return PlannedStep(
            intent="explain",
            query_plan=plan,
            component_hint="insight",
            target_widget_ids=[target.widget_id] if target else [],
        )

    # ── helpers ────────────────────────────────────────────────────────────────────────
    @staticmethod
    def _filters(match: DatasetMatch) -> list[PlanFilter]:
        filters = []
        for dim_id, (op, values) in match.filters.items():
            operator = "not_in" if op == "not_in" else ("eq" if len(values) == 1 else "in")
            filters.append(PlanFilter(dimension_id=dim_id, operator=operator, values=values))
        return filters

    @staticmethod
    def _range(
        frag: _Fragment, base: QueryPlan | None, dataset: DatasetCatalog, assumptions: list[str]
    ) -> tuple[date, date]:
        if frag.time.has_range:
            assert frag.time.start and frag.time.end
            return frag.time.start, frag.time.end
        if base:
            assumptions.append(
                f"Kept the period from your previous request ({range_label(base.time_range)})."
            )
            return base.time_range.start, base.time_range.end
        latest = date.fromisoformat(dataset.max_date)
        start, end = date(latest.year, 1, 1), month_end(latest.year, latest.month)
        assumptions.append(
            f"No period given — using {range_label(TimeRange(start=start, end=end))}, "
            "the latest year with data."
        )
        return start, end

    @staticmethod
    def _uses_plan(metric_ids: list[str], dataset: DatasetCatalog) -> bool:
        by_id = {m.id: m for m in dataset.dataset.metrics}
        months = {s.id for s in dataset.dataset.sources if s.date_kind == "month"}
        for metric_id in metric_ids:
            metric = by_id.get(metric_id)
            if metric is None:
                continue
            refs = [by_id[o] for o in metric.operands] if metric.kind == "derived" else [metric]
            if any(r.source in months for r in refs):
                return True
        return False

    def _align_for_plan(
        self, metric_ids: list[str], dataset: DatasetCatalog, start: date, end: date
    ) -> tuple[date, date]:
        if not self._uses_plan(metric_ids, dataset):
            return start, end
        return start.replace(day=1), month_end(end.year, end.month)

    @staticmethod
    def _resolve_target(
        norm: str, context: ConversationContext, trace: list[TraceEntry]
    ) -> WidgetSpec | None:
        widgets = context.widgets
        if context.selected_widget_id:
            selected = next((w for w in widgets if w.widget_id == context.selected_widget_id), None)
            if selected:
                trace.append(TraceEntry(rule="target:selected", detail=selected.widget_id))
                return selected
        found = ORDINAL.search(norm)
        if not found:
            return None
        kind = found.group("kind") or found.group("kind_vi")
        ordinal = found.group("ord") or found.group("ord_vi")
        if kind in ("chart", "graph", "bieu do"):
            pool = [w for w in widgets if w.component_type in CHART_COMPONENTS]
        elif kind in ("table", "bang"):
            pool = [w for w in widgets if w.component_type == "table"]
        elif kind == "kpi":
            pool = [w for w in widgets if w.component_type == "kpi"]
        else:
            pool = list(widgets)
        index = ORDINAL_INDEX[ordinal]
        if not pool or index >= len(pool):
            raise _ClarifyError("TARGET_NOT_FOUND", f"There is no {ordinal} {kind} on this canvas.")
        trace.append(TraceEntry(rule="target:ordinal", detail=f"{ordinal} {kind}"))
        return pool[index]

    @staticmethod
    def _only_chart(context: ConversationContext) -> WidgetSpec | None:
        charts = [w for w in context.widgets if w.component_type in CHART_COMPONENTS]
        return charts[0] if len(charts) == 1 else None

    @staticmethod
    def _data_widgets(context: ConversationContext, dataset: DatasetCatalog) -> list[WidgetSpec]:
        return [
            w
            for w in context.widgets
            if w.query_plan is not None
            and w.query_plan.dataset_id == dataset.dataset.id
            and w.component_type != "insight"
        ]

    @staticmethod
    def _raise_unknown_entity(frag: _Fragment) -> None:
        entity = frag.match.unknown_entities[0]
        members = frag.catalog.members.get(entity.dimension_id, [])
        label = entity.dimension_label.lower()
        named = f" '{entity.token}'" if entity.token else ""
        frag.trace.append(TraceEntry(rule="unknown_member", detail=f"{label}{named}"))
        raise _ClarifyError(
            "UNKNOWN_MEMBER",
            f"I couldn't find the {label}{named} in this dataset, so I did not run a query. "
            f"Which {label} do you mean?",
            [f"{m.label} ({m.value})" if m.label != m.value else m.value for m in members],
        )

    @staticmethod
    def _merge_mapping(mapping: dict[str, list[str]], frag: _Fragment, step: PlannedStep) -> None:
        mapping.setdefault("dataset", []).append(frag.catalog.dataset.id)
        for key, values in frag.match.terms.items():
            mapping.setdefault(key, []).extend(values)
        if frag.time.matched:
            mapping.setdefault("time", []).extend(frag.time.matched)
        if step.component_hint:
            mapping.setdefault("component", []).append(step.component_hint)
