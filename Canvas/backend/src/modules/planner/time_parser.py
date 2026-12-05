"""Deterministic period and grain extraction (English and unaccented Vietnamese)."""

import calendar
import re
from dataclasses import dataclass
from datetime import date

MONTHS = {
    name: i
    for i in range(1, 13)
    for name in (calendar.month_name[i].lower(), calendar.month_abbr[i].lower())
}
_MONTH_NAMES = "|".join(sorted(MONTHS, key=len, reverse=True))
_YEAR = r"(20\d\d)"

GRAIN_PATTERNS: list[tuple[str, str]] = [
    ("day", r"\b(?:by|per|theo|moi|each)\s+(?:day|date|ngay)\b|\bdaily\b|\bhang ngay\b"),
    ("month", r"\b(?:by|per|theo|moi|each)\s+(?:month|thang)\b|\bmonthly\b|\bhang thang\b"),
    ("quarter", r"\b(?:by|per|theo|moi|each)\s+(?:quarter|quy)\b|\bquarterly\b|\bhang quy\b"),
    ("year", r"\b(?:by|per|theo|moi|each)\s+(?:year|nam)\b|\byearly\b|\bannual\b|\bhang nam\b"),
]
TREND = r"\btrend\b|\bover time\b|\bxu huong\b|\bdien bien\b"


@dataclass(frozen=True)
class TimeSpec:
    start: date | None = None
    end: date | None = None
    grain: str | None = None
    matched: tuple[str, ...] = ()

    @property
    def has_range(self) -> bool:
        return self.start is not None and self.end is not None


def month_end(year: int, month: int) -> date:
    return date(year, month, calendar.monthrange(year, month)[1])


def _shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


def parse_time(text: str, reference: date) -> TimeSpec:
    grain, grain_hit = _parse_grain(text)
    start, end, hit = _parse_range(text, reference)
    matched = tuple(x for x in (grain_hit, hit) if x)
    return TimeSpec(start=start, end=end, grain=grain, matched=matched)


def _parse_grain(text: str) -> tuple[str | None, str | None]:
    for grain, pattern in GRAIN_PATTERNS:
        found = re.search(pattern, text)
        if found:
            return grain, found.group(0)
    found = re.search(TREND, text)
    if found:
        return "month", found.group(0)
    return None, None


def _parse_range(text: str, ref: date) -> tuple[date | None, date | None, str | None]:
    parsers = (
        _quarter,
        _month_name,
        _numeric_month,
        _last_n_months,
        _year_span,
        _relative_year,
        _single_year,
    )
    for parser in parsers:
        result = parser(text, ref)
        if result:
            return result
    return None, None, None


def _quarter(text: str, ref: date) -> tuple[date, date, str] | None:
    found = re.search(rf"\b(?:q|quy\s*)([1-4])\s*(?:/|-|nam)?\s*{_YEAR}\b", text)
    if not found:
        return None
    q, year = int(found.group(1)), int(found.group(2))
    return date(year, 3 * q - 2, 1), month_end(year, 3 * q), found.group(0)


def _month_name(text: str, ref: date) -> tuple[date, date, str] | None:
    found = re.search(rf"\b({_MONTH_NAMES})\s*{_YEAR}\b", text)
    if not found:
        return None
    month, year = MONTHS[found.group(1)], int(found.group(2))
    return date(year, month, 1), month_end(year, month), found.group(0)


def _numeric_month(text: str, ref: date) -> tuple[date, date, str] | None:
    found = re.search(rf"\bthang\s*(\d{{1,2}})\s*(?:/|-|nam)?\s*{_YEAR}\b", text) or re.search(
        rf"\b(\d{{1,2}})/{_YEAR}\b", text
    )
    if found:
        month, year = int(found.group(1)), int(found.group(2))
    else:
        found = re.search(rf"\b{_YEAR}-(\d{{2}})\b", text)
        if not found:
            return None
        year, month = int(found.group(1)), int(found.group(2))
    if not 1 <= month <= 12:
        return None
    return date(year, month, 1), month_end(year, month), found.group(0)


def _last_n_months(text: str, ref: date) -> tuple[date, date, str] | None:
    found = re.search(r"\b(?:last|past|previous)\s+(\d{1,2})\s+months?\b", text) or re.search(
        r"\b(\d{1,2})\s+thang\s+(?:gan\s+(?:nhat|day)|qua|vua qua)\b", text
    )
    if not found:
        return None
    n = max(1, min(int(found.group(1)), 60))
    y, m = _shift_month(ref.year, ref.month, -(n - 1))
    return date(y, m, 1), month_end(ref.year, ref.month), found.group(0)


def _year_span(text: str, ref: date) -> tuple[date, date, str] | None:
    found = re.search(
        rf"\b(?:from\s+|tu\s+(?:nam\s+)?)?{_YEAR}\s*(?:-|to|until|through|den|toi)\s*(?:nam\s+)?{_YEAR}\b",
        text,
    )
    if not found:
        return None
    a, b = sorted((int(found.group(1)), int(found.group(2))))
    return date(a, 1, 1), date(b, 12, 31), found.group(0)


def _relative_year(text: str, ref: date) -> tuple[date, date, str] | None:
    found = re.search(r"\blast year\b|\bnam (?:ngoai|truoc)\b", text)
    if found:
        return date(ref.year - 1, 1, 1), date(ref.year - 1, 12, 31), found.group(0)
    found = re.search(r"\bthis year\b|\bnam nay\b|\bytd\b|\byear to date\b|\btu dau nam\b", text)
    if found:
        return date(ref.year, 1, 1), month_end(ref.year, ref.month), found.group(0)
    return None


def _single_year(text: str, ref: date) -> tuple[date, date, str] | None:
    years = re.findall(rf"\b{_YEAR}\b", text)
    if len(set(years)) != 1:
        return None
    year = int(years[0])
    return date(year, 1, 1), date(year, 12, 31), years[0]
