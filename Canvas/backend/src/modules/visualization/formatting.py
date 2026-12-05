"""Human-readable labels for periods, numbers and filters (shared by titles and insights)."""

import calendar
from datetime import date

from src.modules.apps.schemas import DatasetCatalog
from src.modules.query.schemas import PlanFilter, TimeRange

_MONTHS = list(calendar.month_abbr)


def period_label(value: str) -> str:
    """'2026-05' → 'May 2026'; other grains pass through."""
    if len(value) == 7 and value[4] == "-":
        return f"{_MONTHS[int(value[5:7])]} {value[:4]}"
    return value


def range_label(time_range: TimeRange) -> str:
    start, end = time_range.start, time_range.end
    last_day = calendar.monthrange(end.year, end.month)[1]
    if start.month == 1 and start.day == 1 and end.month == 12 and end.day == 31:
        return str(start.year) if start.year == end.year else f"{start.year}–{end.year}"
    if start.day == 1 and end.day == last_day:
        first = f"{_MONTHS[start.month]} {start.year}"
        last = f"{_MONTHS[end.month]} {end.year}"
        return first if first == last else f"{first} – {last}"
    return f"{_fmt_date(start)} – {_fmt_date(end)}"


def _fmt_date(value: date) -> str:
    return f"{value.day} {_MONTHS[value.month]} {value.year}"


def number(value: float | None, unit: str | None = None) -> str:
    if value is None:
        return "n/a"
    if unit == "%":
        return f"{value:+.1f}%" if value < 0 else f"{value:.1f}%"
    text = f"{value:,.0f}" if abs(value) >= 100 else f"{value:,.2f}"
    if unit == "USD":
        return f"${text}"
    return f"{text} {unit}" if unit else text


def filter_labels(filters: list[PlanFilter], catalog: DatasetCatalog) -> list[str]:
    labels: list[str] = []
    dims = {d.id: d for d in catalog.dataset.dimensions}
    for flt in filters:
        names = {m.value: m.label for m in catalog.members.get(flt.dimension_id, [])}
        values = ", ".join(names.get(v, v) for v in flt.values)
        prefix = "not " if flt.operator in ("neq", "not_in") else ""
        dim = dims.get(flt.dimension_id)
        label = dim.label if dim else flt.dimension_id
        labels.append(f"{label}: {prefix}{values}")
    return labels
