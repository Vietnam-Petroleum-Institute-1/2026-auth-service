"""Import the HRM account snapshot (JSON on stdin) into access_identity. Prints counts only.

On the server, from Canvas/backend:
    sudo -u postgres psql -d vpi_hr -At -v tenant=<tenant-id> \
        -f scripts/hrm_directory_accounts.sql \
        | .venv/bin/python scripts/import_directory_accounts.py
"""

import asyncio
import json
import sys
from pathlib import Path

from pydantic import TypeAdapter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.core.database import get_db  # noqa: E402
from src.modules.directory.repository import DirectoryRepository  # noqa: E402
from src.modules.directory.schemas import DirectoryAccount  # noqa: E402
from src.modules.directory.service import DirectoryService  # noqa: E402


async def main() -> int:
    accounts = TypeAdapter(list[DirectoryAccount]).validate_python(json.load(sys.stdin))
    async for session in get_db():
        result = await DirectoryService(DirectoryRepository(session)).import_accounts(accounts)
    print(json.dumps({"event": "directory.imported", **result.model_dump()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
