"""Rule-based narrative computed strictly from result rows — no free text is invented."""

from typing import Any

from src.modules.query.schemas import QueryResult
from src.modules.visualization.formatting import number, period_label
from src.modules.visualization.schemas import InsightContent


def _column(result: QueryResult, name: str) -> int | None:
    return next((i for i, c in enumerate(result.columns) if c.name == name), None)


def _category_index(result: QueryResult) -> int | None:
    return next((i for i, c in enumerate(result.columns) if c.role in ("time", "dimension")), None)


def _label(row: list[Any], index: int | None, is_time: bool) -> str:
    if index is None:
        return "Total"
    value = str(row[index])
    return period_label(value) if is_time else value


class InsightGenerator:
    def generate(self, result: QueryResult, scope: str) -> InsightContent:
        if not result.rows:
            return InsightContent(
                headline=f"No data for {scope}.",
                bullets=["The query returned no rows; try a wider period or fewer filters."],
            )
        if _column(result, "actual_qty") is not None and _column(result, "plan_qty") is not None:
            return self._plan_attainment(result, scope)
        return self._metric_profile(result, scope)

    def _plan_attainment(self, result: QueryResult, scope: str) -> InsightContent:
        a, p = _column(result, "actual_qty"), _column(result, "plan_qty")
        assert a is not None and p is not None
        cat = _category_index(result)
        is_time = cat is not None and result.columns[cat].role == "time"
        unit = result.columns[a].unit
        reported = [r for r in result.rows if r[a] is not None and r[p] is not None]
        missed = [r for r in reported if r[a] < r[p]]
        pending = [_label(r, cat, is_time) for r in result.rows if r[a] is None]
        noun = "periods" if is_time else "items"
        if not reported:
            return InsightContent(
                headline=f"No comparable actual and plan figures for {scope}.",
                bullets=[f"No actuals reported yet for: {', '.join(pending)}."] if pending else [],
            )
        bullets: list[str] = []
        for row in sorted(missed, key=lambda r: (r[a] - r[p]) / r[p] if r[p] else 0):
            gap = row[a] - row[p]
            pct = gap * 100 / row[p] if row[p] else None
            bullets.append(
                f"{_label(row, cat, is_time)}: {number(gap, unit)} vs plan ({number(pct, '%')})"
            )
        total_actual = sum(r[a] for r in reported)
        total_plan = sum(r[p] for r in reported)
        attainment = total_actual * 100 / total_plan if total_plan else None
        bullets.append(
            f"Across {len(reported)} reported {noun}: actual {number(total_actual, unit)} vs "
            f"plan {number(total_plan, unit)} ({number(attainment, '%')} of plan)."
        )
        if pending:
            bullets.append(f"No actuals yet for {', '.join(pending)} (plan only).")
        headline = (
            f"{len(missed)} of {len(reported)} {noun} missed plan — {scope}"
            if missed
            else f"All {len(reported)} reported {noun} met or beat plan — {scope}"
        )
        return InsightContent(
            headline=headline, bullets=bullets, tone="negative" if missed else "positive"
        )

    def _metric_profile(self, result: QueryResult, scope: str) -> InsightContent:
        m = next(i for i, c in enumerate(result.columns) if c.role == "metric")
        metric = result.columns[m]
        cat = _category_index(result)
        is_time = cat is not None and result.columns[cat].role == "time"
        rows = [r for r in result.rows if r[m] is not None]
        if not rows:
            return InsightContent(headline=f"{metric.label} is empty for {scope}.", bullets=[])
        if cat is None:
            return InsightContent(
                headline=f"{metric.label}: {number(rows[0][m], metric.unit)} — {scope}", bullets=[]
            )
        top = max(rows, key=lambda r: r[m])
        low = min(rows, key=lambda r: r[m])
        total = sum(r[m] for r in rows)
        bullets = [
            f"Highest: {_label(top, cat, is_time)} at {number(top[m], metric.unit)}.",
            f"Lowest: {_label(low, cat, is_time)} at {number(low[m], metric.unit)}.",
        ]
        if is_time and len(rows) > 1 and rows[0][m]:
            change = (rows[-1][m] - rows[0][m]) * 100 / rows[0][m]
            bullets.append(
                f"From {_label(rows[0], cat, is_time)} to {_label(rows[-1], cat, is_time)}: "
                f"{number(change, '%')}."
            )
        elif metric.format not in ("percent",) and total:
            bullets.append(
                f"{_label(top, cat, is_time)} contributes {top[m] * 100 / total:.1f}% of the total."
            )
        return InsightContent(headline=f"{metric.label} — {scope}", bullets=bullets)
