import hashlib
import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config
from scripts.seed_demo_data import seed_all

from tests.helpers import independent_rows

BACKEND = Path(__file__).resolve().parents[2]


def _digest(db: Path, table: str) -> str:
    rows = independent_rows(db, f"SELECT * FROM {table} ORDER BY 1, 2, 3")
    return hashlib.sha256(repr(rows).encode()).hexdigest()


def test_seed_is_deterministic_and_rerunnable(tmp_path: Path, data_dir: Path) -> None:
    summary = seed_all(tmp_path)
    seed_all(tmp_path)  # second run must replace, not duplicate
    assert summary.row_counts["production_daily"] == len(
        independent_rows(tmp_path / "operations_demo.sqlite", "SELECT 1 FROM production_daily")
    )
    for table in ("production_daily", "production_plan", "inventory_daily"):
        assert _digest(tmp_path / "operations_demo.sqlite", table) == _digest(
            data_dir / "operations_demo.sqlite", table
        )


def test_seed_covers_required_analysis_cases(data_dir: Path) -> None:
    ops = data_dir / "operations_demo.sqlite"
    months = independent_rows(
        ops, "SELECT COUNT(DISTINCT substr(business_date,1,7)) FROM production_daily"
    )
    assert months[0][0] >= 24
    nulls = independent_rows(ops, "SELECT COUNT(*) FROM production_daily WHERE quantity IS NULL")
    assert nulls[0][0] > 0
    missing_plan = independent_rows(
        ops, "SELECT COUNT(*) FROM production_plan WHERE plan_qty IS NULL"
    )
    assert missing_plan[0][0] == 1
    future_plan = independent_rows(
        ops, "SELECT COUNT(*) FROM production_plan WHERE plan_month > '2026-10-31'"
    )
    assert future_plan[0][0] > 0
    gap = independent_rows(
        ops,
        "SELECT COUNT(*) FROM production_daily WHERE site_code='SITE_C' "
        "AND business_date BETWEEN '2026-02-10' AND '2026-02-14'",
    )
    assert gap[0][0] == 0
    units = independent_rows(ops, "SELECT COUNT(DISTINCT unit_code) FROM production_daily")
    assert units[0][0] == 2


def test_alembic_migration_creates_app_tables(tmp_path: Path) -> None:
    db = tmp_path / "app.sqlite"
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    config.attributes["url_override"] = f"sqlite+aiosqlite:///{db}"
    command.upgrade(config, "head")
    with sqlite3.connect(db) as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {
        "canvas_document", "agent_run", "alembic_version", "access_session_app",
        "access_login_code", "access_linked_session",
    } <= tables


def test_session_upgrade_revokes_old_sessions_and_preserves_business_records(
    tmp_path: Path,
) -> None:
    db = tmp_path / "existing.sqlite"
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    config.attributes["url_override"] = f"sqlite+aiosqlite:///{db}"
    command.upgrade(config, "0003")
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO access_session (id,user_id,expires_at,auth_provider) VALUES (?,?,?,?)",
            ("a" * 64, "synthetic-user", 4_000_000_000, "demo"),
        )
        conn.execute("INSERT INTO access_membership VALUES (?,?,?)",
                     ("sales", "synthetic-user", "analyst"))
        conn.execute(
            "INSERT INTO canvas_document "
            "(id,app_id,title,owner_id,schema_version,version,widget_count,document) "
            "VALUES (?,?,?,?,?,?,?,?)",
            ("doc-test", "sales", "Synthetic document", "synthetic-user", 1, 1, 0, "{}"),
        )
    command.upgrade(config, "head")
    with sqlite3.connect(db) as conn:
        row = conn.execute(
            "SELECT public_id,revoked_at,revocation_reason FROM access_session"
        ).fetchone()
        assert len(row[0]) == 32 and row[1] > 0
        assert row[2] == "session_management_upgrade"
        title = conn.execute("SELECT title FROM canvas_document").fetchone()[0]
        assert title == "Synthetic document"
        assert conn.execute("SELECT role FROM access_membership").fetchone()[0] == "analyst"
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
