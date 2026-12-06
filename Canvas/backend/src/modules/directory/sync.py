"""Keep the identity directory in step with HRM: export, compare, import only when it changed.

Run by the HRM change listener and by an hourly cron as a backstop. Both may fire at once, so a
lock file lets one run through and the other return «busy». Outcomes hold counts only, never
names or emails.
"""

import fcntl
import hashlib
import json
import subprocess
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import IO, Any
from uuid import UUID

from pydantic import TypeAdapter

from src.core.config import BACKEND_ROOT
from src.modules.directory.schemas import DirectoryAccount, ImportResult

EXPORT_SQL = BACKEND_ROOT / "scripts" / "hrm_directory_accounts.sql"
EXPORT_TIMEOUT_SECONDS = 60
_ACCOUNTS = TypeAdapter(list[DirectoryAccount])

Exporter = Callable[[], bytes]
Importer = Callable[[list[DirectoryAccount]], Awaitable[ImportResult]]


def export_command(database: str, tenant: str) -> list[str]:
    """The read-only HRM export, run as the local postgres user (peer authentication).

    The query arrives on stdin: the postgres user cannot read files under the app user's home.
    """
    UUID(tenant)  # an empty or malformed tenant would export nobody
    return [
        "sudo", "-n", "-u", "postgres", "psql", "-X", "-q", "-d", database, "-At",
        "-v", "ON_ERROR_STOP=1", "-v", f"tenant={tenant}", "-f", "-",
    ]  # fmt: skip


def run_export(command: list[str], query: bytes | None = None) -> bytes:
    completed = subprocess.run(
        command,
        input=EXPORT_SQL.read_bytes() if query is None else query,
        capture_output=True,
        check=False,
        timeout=EXPORT_TIMEOUT_SECONDS,
    )
    if completed.returncode != 0:
        # stderr may quote the query or the database; keep it out of the log.
        raise RuntimeError(f"HRM export exited with {completed.returncode}")
    return completed.stdout


def _claim(state_dir: Path) -> IO[str] | None:
    """The run lock, or None when another run holds it."""
    state_dir.mkdir(parents=True, exist_ok=True)
    lock = (state_dir / "directory-sync.lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        return None
    return lock


def _last_digest(state_dir: Path) -> str | None:
    marker = state_dir / "directory-sync.sha256"
    return marker.read_text().strip() if marker.exists() else None


def _remember(state_dir: Path, digest: str) -> None:
    (state_dir / "directory-sync.sha256").write_text(digest)


async def sync_directory(export: Exporter, importer: Importer, state_dir: Path) -> dict[str, Any]:
    lock = _claim(state_dir)
    if lock is None:
        return {"outcome": "busy"}
    with lock:
        snapshot = export()
        accounts = _ACCOUNTS.validate_json(snapshot)
        digest = hashlib.sha256(snapshot).hexdigest()
        if _last_digest(state_dir) == digest:
            return {"outcome": "unchanged", "rows": len(accounts)}
        result = await importer(accounts)
        _remember(state_dir, digest)
        return {"outcome": "imported", "rows": len(accounts), **result.model_dump()}


def record(outcome: dict[str, Any], log_dir: Path) -> str:
    """One JSON line, appended to logs/directory-sync.log and returned for stdout."""
    line = json.dumps({"event": "directory.sync", "at": round(time.time()), **outcome})
    log_dir.mkdir(parents=True, exist_ok=True)
    with (log_dir / "directory-sync.log").open("a") as log:
        log.write(line + "\n")
    return line
