from datetime import date

import pytest

from src.modules.planner.text import normalize
from src.modules.planner.time_parser import parse_time

REF = date(2026, 10, 31)


def test_normalize_strips_vietnamese_diacritics_and_punctuation() -> None:
    assert (
        normalize("Sản lượng THỰC TẾ của Đơn vị, năm 2026!")
        == "san luong thuc te cua don vi nam 2026"
    )


@pytest.mark.parametrize(
    ("text", "start", "end", "grain"),
    [
        ("production by month in 2026", date(2026, 1, 1), date(2026, 12, 31), "month"),
        ("revenue q2 2025", date(2025, 4, 1), date(2025, 6, 30), None),
        ("revenue for march 2026", date(2026, 3, 1), date(2026, 3, 31), None),
        ("doanh thu thang 3/2026", date(2026, 3, 1), date(2026, 3, 31), None),
        ("san luong quy 1 nam 2026", date(2026, 1, 1), date(2026, 3, 31), None),
        ("last 6 months by day", date(2026, 5, 1), date(2026, 10, 31), "day"),
        ("3 thang gan nhat", date(2026, 8, 1), date(2026, 10, 31), None),
        ("from 2024 to 2025 yearly", date(2024, 1, 1), date(2025, 12, 31), "year"),
        ("ytd production", date(2026, 1, 1), date(2026, 10, 31), None),
        ("last year", date(2025, 1, 1), date(2025, 12, 31), None),
        ("trend of revenue", None, None, "month"),
        ("revenue by quarter", None, None, "quarter"),
    ],
)
def test_parse_time_resolves_ranges_and_grains(
    text: str, start: date | None, end: date | None, grain: str | None
) -> None:
    spec = parse_time(normalize(text), REF)
    assert (spec.start, spec.end, spec.grain) == (start, end, grain)


def test_parse_time_ignores_ambiguous_multiple_years() -> None:
    spec = parse_time("compare 2024 and 2026", REF)
    assert spec.start is None
