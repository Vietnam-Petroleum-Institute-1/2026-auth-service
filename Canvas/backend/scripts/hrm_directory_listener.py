"""Run the directory sync whenever HRM announces an account change. Runs until stopped.

On the server, in tmux session auth-service, window directory-listener, from Canvas/backend:
    .venv/bin/python scripts/hrm_directory_listener.py 2>&1 | tee -a logs/directory-listener.out
Needs HRM_DIRECTORY_LISTEN_URL (a CONNECT-only role on the HRM database) in .env.
"""

import subprocess
import sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.core.config import get_settings  # noqa: E402
from src.modules.directory.listener import listen_forever, log  # noqa: E402

SYNC = [sys.executable, str(Path(__file__).with_name("sync_directory_from_hrm.py"))]


def run_sync() -> None:
    # A separate process: a failed import never takes the listener down with it.
    code = subprocess.run(SYNC, check=False).returncode
    if code != 0:
        log("directory.listener.sync_failed", code=code)


def main() -> int:
    url = get_settings().hrm_directory_listen_url
    if not url:
        log("directory.listener.not_configured")
        return 1

    def connect() -> psycopg.Connection[tuple[object, ...]]:
        return psycopg.connect(url, autocommit=True, application_name="hrm-directory-listener")

    listen_forever(connect, run_sync)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
