"""Deterministic synthetic data for the two demo apps.

Re-runnable: each run rebuilds both SQLite files from scratch with the same RNG seed, so every
number in docs/DATASET.md and the tests stays reproducible.

    python scripts/seed_demo_data.py [--data-dir PATH]
"""

from __future__ import annotations

import argparse
import calendar
import json
import math
import random
import sqlite3
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

SEED = 20261113
START = date(2024, 1, 1)
END = date(2026, 10, 31)  # last day with actuals; plans run to 2026-12
PLAN_END_YEAR = 2026

OPERATIONS_DB = "operations_demo.sqlite"
SALES_DB = "sales_demo.sqlite"

OPS_SCHEMA = """
CREATE TABLE unit (
    unit_code TEXT PRIMARY KEY,
    unit_name TEXT NOT NULL
);
CREATE TABLE site (
    site_code TEXT PRIMARY KEY,
    site_name TEXT NOT NULL,
    site_type TEXT NOT NULL,
    region TEXT NOT NULL,
    commissioned_date TEXT NOT NULL
);
CREATE TABLE product (
    product_code TEXT PRIMARY KEY,
    product_name TEXT NOT NULL,
    product_group TEXT NOT NULL,
    unit_code TEXT NOT NULL REFERENCES unit(unit_code)
);
CREATE TABLE site_product (
    site_code TEXT NOT NULL REFERENCES site(site_code),
    product_code TEXT NOT NULL REFERENCES product(product_code),
    design_capacity_per_day REAL NOT NULL,
    PRIMARY KEY (site_code, product_code)
);
CREATE TABLE scenario (
    scenario_code TEXT PRIMARY KEY,
    scenario_name TEXT NOT NULL,
    scenario_type TEXT NOT NULL CHECK (scenario_type IN ('actual', 'plan'))
);
CREATE TABLE production_daily (
    business_date TEXT NOT NULL,
    site_code TEXT NOT NULL REFERENCES site(site_code),
    product_code TEXT NOT NULL REFERENCES product(product_code),
    scenario_code TEXT NOT NULL DEFAULT 'ACTUAL' REFERENCES scenario(scenario_code),
    quantity REAL,                       -- NULL = meter/report missing for that day
    unit_code TEXT NOT NULL REFERENCES unit(unit_code),
    PRIMARY KEY (business_date, site_code, product_code)
);
CREATE TABLE production_plan (
    plan_month TEXT NOT NULL,            -- first day of month, YYYY-MM-01
    site_code TEXT NOT NULL REFERENCES site(site_code),
    product_code TEXT NOT NULL REFERENCES product(product_code),
    scenario_code TEXT NOT NULL REFERENCES scenario(scenario_code),
    plan_qty REAL,                       -- NULL = plan not submitted
    unit_code TEXT NOT NULL REFERENCES unit(unit_code),
    PRIMARY KEY (plan_month, site_code, product_code, scenario_code)
);
CREATE TABLE inventory_daily (
    business_date TEXT NOT NULL,
    site_code TEXT NOT NULL REFERENCES site(site_code),
    product_code TEXT NOT NULL REFERENCES product(product_code),
    closing_stock_qty REAL,
    tank_capacity_qty REAL NOT NULL,
    unit_code TEXT NOT NULL REFERENCES unit(unit_code),
    PRIMARY KEY (business_date, site_code, product_code)
);
CREATE INDEX ix_production_daily_site_date ON production_daily (site_code, business_date);
CREATE INDEX ix_production_plan_site_month ON production_plan (site_code, plan_month);
CREATE INDEX ix_inventory_daily_site_date ON inventory_daily (site_code, business_date);
"""

SALES_SCHEMA = """
CREATE TABLE region (
    region_code TEXT PRIMARY KEY,
    region_name TEXT NOT NULL
);
CREATE TABLE sales_product (
    product_code TEXT PRIMARY KEY,
    product_name TEXT NOT NULL,
    category TEXT NOT NULL
);
CREATE TABLE sales_daily (
    business_date TEXT NOT NULL,
    region_code TEXT NOT NULL REFERENCES region(region_code),
    product_code TEXT NOT NULL REFERENCES sales_product(product_code),
    revenue REAL,                        -- USD; NULL = POS feed missing
    order_count INTEGER,
    PRIMARY KEY (business_date, region_code, product_code)
);
CREATE INDEX ix_sales_daily_region_date ON sales_daily (region_code, business_date);
"""

UNITS = [("TON", "Tonnes"), ("KSM3", "Thousand standard cubic metres")]
SITES = [
    ("SITE_A", "Site A", "Refinery", "Central coast", "2018-02-22"),
    ("SITE_B", "Site B", "Gas processing plant", "South", "2015-09-01"),
    ("SITE_C", "Site C", "Petrochemical complex", "South", "2020-06-15"),
    ("SITE_D", "Site D", "Blending terminal", "North", "2025-04-01"),
]
PRODUCTS = [
    ("DO", "Diesel oil", "Fuels", "TON"),
    ("RON95", "Gasoline RON95", "Fuels", "TON"),
    ("JETA1", "Jet A-1", "Fuels", "TON"),
    ("FO", "Fuel oil", "Fuels", "TON"),
    ("LPG", "Liquefied petroleum gas", "LPG", "TON"),
    ("PP", "Polypropylene", "Polymers", "TON"),
    ("NG", "Natural gas", "Gas", "KSM3"),
]
# (site, product) -> design capacity per day in the product's unit
CAPACITY = {
    ("SITE_A", "DO"): 6000.0,
    ("SITE_A", "RON95"): 3500.0,
    ("SITE_A", "JETA1"): 1200.0,
    ("SITE_A", "FO"): 700.0,
    ("SITE_A", "LPG"): 900.0,
    ("SITE_B", "LPG"): 1100.0,
    ("SITE_B", "NG"): 15000.0,
    ("SITE_C", "PP"): 1100.0,
    ("SITE_C", "LPG"): 300.0,
    ("SITE_D", "DO"): 2000.0,
    ("SITE_D", "RON95"): 1500.0,
}
SCENARIOS = [
    ("ACTUAL", "Actual", "actual"),
    ("PLAN_BASE", "Base plan", "plan"),
    ("PLAN_REVISED", "Revised plan", "plan"),
]

# Planned turnaround (in the plan) and unplanned outages (not in the plan) — these are what make
# "which months missed plan" a meaningful question.
TURNAROUNDS = [("SITE_A", date(2025, 3, 10), date(2025, 4, 5), 0.25)]
OUTAGES = [
    ("SITE_A", date(2026, 5, 12), date(2026, 5, 20), 0.30),
    ("SITE_A", date(2026, 8, 3), date(2026, 8, 9), 0.55),
    ("SITE_B", date(2025, 11, 18), date(2025, 11, 24), 0.40),
    ("SITE_C", date(2026, 2, 2), date(2026, 2, 6), 0.20),
]
# Whole days with no rows at all (reporting gap) — exercises COUNT and missing-day handling.
REPORTING_GAPS = [("SITE_C", date(2026, 2, 10), date(2026, 2, 14))]
MISSING_PLAN = [("2025-08-01", "SITE_C", "PP", "PLAN_BASE")]

REGIONS = [
    ("NORTH", "North"),
    ("CENTRAL", "Central"),
    ("SOUTH", "South"),
    ("HIGHLANDS", "Highlands"),
    ("MEKONG", "Mekong Delta"),
]
SALES_PRODUCTS = [
    ("LUB-5W30", "Engine oil 5W-30", "Lubricants", 38.0),
    ("LUB-GEAR", "Gear oil 80W-90", "Lubricants", 31.0),
    ("FERT-UREA", "Urea fertilizer 50kg", "Fertilizers", 22.0),
    ("FERT-NPK", "NPK fertilizer 50kg", "Fertilizers", 27.0),
    ("LPG-12KG", "LPG cylinder 12kg", "LPG retail", 18.0),
    ("CHEM-SOLV", "Industrial solvent 20L", "Chemicals", 64.0),
]
REGION_WEIGHT = {"NORTH": 1.25, "CENTRAL": 0.8, "SOUTH": 1.4, "HIGHLANDS": 0.55, "MEKONG": 0.9}


@dataclass(frozen=True)
class SeedSummary:
    operations_db: Path
    sales_db: Path
    row_counts: dict[str, int]


def _days(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def _in_window(windows: list[tuple[str, date, date, float]], site: str, day: date) -> float:
    for w_site, w_start, w_end, factor in windows:
        if w_site == site and w_start <= day <= w_end:
            return factor
    return 1.0


def _in_gap(site: str, day: date) -> bool:
    return any(s == site and a <= day <= b for s, a, b in REPORTING_GAPS)


def _seasonality(day: date) -> float:
    return 1.0 + 0.04 * math.sin(2 * math.pi * (day.timetuple().tm_yday - 80) / 365.0)


def _trend(day: date) -> float:
    return 1.0 + 0.02 * ((day - START).days / 365.0)


def _commissioned(site: str) -> date:
    return next(date.fromisoformat(s[4]) for s in SITES if s[0] == site)


def _product_unit(product: str) -> str:
    return next(p[3] for p in PRODUCTS if p[0] == product)


def _production_rows(rng: random.Random) -> list[tuple[str, str, str, str, float | None, str]]:
    rows: list[tuple[str, str, str, str, float | None, str]] = []
    for day in _days(START, END):
        for (site, product), capacity in CAPACITY.items():
            if day < _commissioned(site) or _in_gap(site, day):
                continue
            utilisation = rng.gauss(0.952, 0.03)
            factor = _in_window(TURNAROUNDS, site, day) * _in_window(OUTAGES, site, day)
            qty: float | None = round(
                capacity * utilisation * factor * _seasonality(day) * _trend(day), 1
            )
            roll = rng.random()
            if roll < 0.008:
                qty = None  # meter failure, value never reported
            elif roll < 0.010:
                qty = 0.0  # unit tripped for the whole day
            rows.append((day.isoformat(), site, product, "ACTUAL", qty, _product_unit(product)))
    return rows


def _plan_rows() -> list[tuple[str, str, str, str, float | None, str]]:
    rows: list[tuple[str, str, str, str, float | None, str]] = []
    for year in range(START.year, PLAN_END_YEAR + 1):
        for month in range(1, 13):
            month_start = date(year, month, 1)
            days_in_month = calendar.monthrange(year, month)[1]
            mid = date(year, month, 15)
            for (site, product), capacity in CAPACITY.items():
                if date(year, month, days_in_month) < _commissioned(site):
                    continue
                active_days = sum(
                    1
                    for d in _days(month_start, date(year, month, days_in_month))
                    if d >= _commissioned(site)
                )
                turnaround_days = sum(
                    1
                    for d in _days(month_start, date(year, month, days_in_month))
                    if _in_window(TURNAROUNDS, site, d) < 1.0
                )
                planned_days = active_days - turnaround_days * 0.75
                base = round(capacity * 0.95 * planned_days * _seasonality(mid) * _trend(mid), 0)
                key = (month_start.isoformat(), site, product)
                unit = _product_unit(product)
                base_value: float | None = None if key + ("PLAN_BASE",) in MISSING_PLAN else base
                rows.append((*key, "PLAN_BASE", base_value, unit))
                if year == PLAN_END_YEAR:
                    revised = base * (0.95 if site == "SITE_A" and month >= 7 else 1.0)
                    rows.append((*key, "PLAN_REVISED", round(revised, 0), unit))
    return rows


def _inventory_rows(
    rng: random.Random, production: list[tuple[str, str, str, str, float | None, str]]
) -> list[tuple[str, str, str, float | None, float, str]]:
    produced = {(r[0], r[1], r[2]): r[4] for r in production}
    stock: dict[tuple[str, str], float] = {}
    rows: list[tuple[str, str, str, float | None, float, str]] = []
    for day in _days(START, END):
        for (site, product), capacity in CAPACITY.items():
            if product == "NG" or day < _commissioned(site) or _in_gap(site, day):
                continue
            tank = capacity * 12
            current = stock.get((site, product), tank * 0.55)
            made = produced.get((day.isoformat(), site, product)) or 0.0
            lifted = capacity * rng.uniform(0.85, 1.07)
            current = min(max(current + made - lifted, tank * 0.08), tank * 0.96)
            stock[(site, product)] = current
            closing: float | None = round(current, 1) if rng.random() > 0.006 else None
            rows.append((day.isoformat(), site, product, closing, tank, _product_unit(product)))
    return rows


def _sales_rows(rng: random.Random) -> list[tuple[str, str, str, float | None, int | None]]:
    rows: list[tuple[str, str, str, float | None, int | None]] = []
    for day in _days(START, END):
        weekday_factor = 0.7 if day.weekday() == 6 else 1.0
        for region, _name in REGIONS:
            for code, _pname, category, unit_price in SALES_PRODUCTS:
                season = 1.0
                if category == "Fertilizers":
                    season = 1.35 if day.month in (3, 4, 8, 9) else 0.85
                elif category == "LPG retail":
                    season = 1.2 if day.month in (12, 1, 2) else 0.95
                base_orders = 40 * REGION_WEIGHT[region] * season * weekday_factor * _trend(day)
                orders = max(0, int(rng.gauss(base_orders, base_orders * 0.18)))
                ticket = unit_price * rng.uniform(6.0, 9.0)
                revenue: float | None = round(orders * ticket, 2)
                order_count: int | None = orders
                roll = rng.random()
                if roll < 0.006:
                    revenue, order_count = None, None
                elif roll < 0.009:
                    revenue, order_count = 0.0, 0
                rows.append((day.isoformat(), region, code, revenue, order_count))
    return rows


def _write_db(path: Path, schema: str, inserts: list[tuple[str, list[tuple[object, ...]]]]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    conn = sqlite3.connect(tmp)
    try:
        conn.executescript(schema)
        for sql, rows in inserts:
            conn.executemany(sql, rows)
        conn.commit()
    finally:
        conn.close()
    tmp.replace(path)


def seed_operations(data_dir: Path, rng: random.Random) -> dict[str, int]:
    production = _production_rows(rng)
    plan = _plan_rows()
    inventory = _inventory_rows(rng, production)
    site_product = [(s, p, c) for (s, p), c in CAPACITY.items()]
    _write_db(
        data_dir / OPERATIONS_DB,
        OPS_SCHEMA,
        [
            ("INSERT INTO unit VALUES (?, ?)", list(UNITS)),
            ("INSERT INTO site VALUES (?, ?, ?, ?, ?)", list(SITES)),
            ("INSERT INTO product VALUES (?, ?, ?, ?)", list(PRODUCTS)),
            ("INSERT INTO site_product VALUES (?, ?, ?)", list(site_product)),
            ("INSERT INTO scenario VALUES (?, ?, ?)", list(SCENARIOS)),
            ("INSERT INTO production_daily VALUES (?, ?, ?, ?, ?, ?)", list(production)),
            ("INSERT INTO production_plan VALUES (?, ?, ?, ?, ?, ?)", list(plan)),
            ("INSERT INTO inventory_daily VALUES (?, ?, ?, ?, ?, ?)", list(inventory)),
        ],
    )
    return {
        "production_daily": len(production),
        "production_plan": len(plan),
        "inventory_daily": len(inventory),
    }


def seed_sales(data_dir: Path, rng: random.Random) -> dict[str, int]:
    sales = _sales_rows(rng)
    _write_db(
        data_dir / SALES_DB,
        SALES_SCHEMA,
        [
            ("INSERT INTO region VALUES (?, ?)", list(REGIONS)),
            (
                "INSERT INTO sales_product VALUES (?, ?, ?)",
                [(c, n, cat) for c, n, cat, _ in SALES_PRODUCTS],
            ),
            ("INSERT INTO sales_daily VALUES (?, ?, ?, ?, ?)", list(sales)),
        ],
    )
    return {"sales_daily": len(sales)}


def seed_all(data_dir: Path) -> SeedSummary:
    data_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    counts = seed_operations(data_dir, rng) | seed_sales(data_dir, rng)
    return SeedSummary(data_dir / OPERATIONS_DB, data_dir / SALES_DB, counts)


def main(argv: list[str] | None = None) -> int:
    default_dir = Path(__file__).resolve().parents[1] / "data"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=default_dir)
    args = parser.parse_args(argv)
    summary = seed_all(args.data_dir)
    payload: dict[str, object] = {
        "event_name": "seed.completed",
        "row_counts": summary.row_counts,
        "databases": [str(summary.operations_db), str(summary.sales_db)],
    }
    sys.stdout.write(json.dumps(payload) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
