"""Read-only SQLite inspection. Never prints cookie hashes, codes or app credentials."""

import argparse
import json
import sqlite3
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parents[1] / "data" / "canvas_app.sqlite"


def inspect(path: Path, limit: int) -> dict[str, object]:
    if not path.is_file():
        raise FileNotFoundError("SQLite file not found; check the path or run migrations first.")
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA query_only=ON")
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        allowed = (
            "access_identity",
            "access_service",
            "access_membership",
            "access_session",
            "access_session_app",
            "access_linked_session",
            "access_login_code",
            "access_document_grant",
            "access_audit",
            "canvas_document",
        )
        result: dict[str, object] = {
            "database": str(path.resolve()),
            "schemaVersion": [
                row[0] for row in connection.execute("SELECT version_num FROM alembic_version")
            ],
            "tableCounts": {
                table: connection.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
                for table in allowed
                if table in tables
            },
            "services": [
                dict(row)
                for row in connection.execute(
                    "SELECT id,name,launch_url,enabled FROM access_service ORDER BY id LIMIT ?",
                    (limit,),
                )
            ],
        }
        columns = {row[1] for row in connection.execute("PRAGMA table_info(access_session)")}
        if "public_id" not in columns:
            result["note"] = "Run alembic upgrade head to enable shared session management (0004)."
            return result
        result["sessions"] = [
            dict(row)
            for row in connection.execute(
                "SELECT public_id,user_id,client_label,"
                "datetime(created_at,'unixepoch') AS created_utc,"
                "datetime(last_seen_at,'unixepoch') AS last_seen_utc,"
                "datetime(expires_at,'unixepoch') AS expires_utc,"
                "datetime(revoked_at,'unixepoch') AS revoked_utc,revocation_reason "
                "FROM access_session ORDER BY created_at DESC LIMIT ?",
                (limit,),
            )
        ]
        if "access_linked_session" in tables:
            result["linkedApps"] = [
                dict(row)
                for row in connection.execute(
                    "SELECT s.public_id AS session_id,l.service_id,s.revocation_reason,"
                    "datetime(l.created_at,'unixepoch') AS linked_utc FROM access_linked_session l "
                    "JOIN access_session s ON s.id=l.root_hash ORDER BY l.created_at DESC LIMIT ?",
                    (limit,),
                )
            ]
        result["integrity"] = connection.execute("PRAGMA quick_check").fetchone()[0]
        return result
    finally:
        connection.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DEFAULT_DB)
    parser.add_argument("--limit", type=int, default=20, choices=range(1, 101), metavar="1..100")
    args = parser.parse_args()
    print(json.dumps(inspect(args.database, args.limit), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
