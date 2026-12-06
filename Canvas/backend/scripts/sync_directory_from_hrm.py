"""Copy the HRM directory into access_identity when it changed. Prints one JSON line of counts.

On the server, from Canvas/backend (cron hourly, and by scripts/hrm_directory_listener.py):
    .venv/bin/python scripts/sync_directory_from_hrm.py
Exit code 0: imported, unchanged or another run busy; 1: the export or import failed.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.core.config import get_settings  # noqa: E402
from src.core.database import get_db  # noqa: E402
from src.modules.directory.repository import DirectoryRepository  # noqa: E402
from src.modules.directory.schemas import DirectoryAccount, ImportResult  # noqa: E402
from src.modules.directory.service import DirectoryService  # noqa: E402
from src.modules.directory.sync import (  # noqa: E402
    export_command,
    record,
    run_export,
    sync_directory,
)


async def import_accounts(accounts: list[DirectoryAccount]) -> ImportResult:
    async for session in get_db():
        return await DirectoryService(DirectoryRepository(session)).import_accounts(accounts)
    raise RuntimeError("no database session")


async def main() -> int:
    settings = get_settings()
    try:
        command = export_command(settings.hrm_database, settings.entra_tenant_id)
        outcome = await sync_directory(
            lambda: run_export(command), import_accounts, settings.data_dir
        )
    except Exception as error:  # noqa: BLE001 — logged as an outcome, the exit code says it
        print(record({"outcome": "failed", "error": type(error).__name__}, settings.log_dir))
        return 1
    print(record(outcome, settings.log_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
