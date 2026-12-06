"""Wait for HRM to announce an account change, then run the directory sync.

HRM's trigger on iam.account sends an empty NOTIFY on channel `hrm_directory_changed` when an
account change commits. A notification sent while this process is down is lost, so every
(re)connect starts with one full sync, and an hourly cron runs the same sync as a backstop.
"""

import json
import time
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager
from typing import Any, Protocol

CHANNEL = "hrm_directory_changed"
SETTLE_SECONDS = 5.0
# A quiet wait ends this often with a round trip, so a dead TCP connection is noticed.
IDLE_CHECK_SECONDS = 60.0
MAX_BACKOFF_SECONDS = 300.0


class ListenConnection(Protocol):
    def execute(self, query: Any) -> object: ...

    def notifies(
        self, *, timeout: float | None = None, stop_after: int | None = None
    ) -> Iterator[object]: ...


Connect = Callable[[], AbstractContextManager[ListenConnection]]


def log(event: str, **fields: object) -> None:
    print(json.dumps({"event": event, "at": round(time.time()), **fields}), flush=True)


def serve(
    connection: ListenConnection,
    run_sync: Callable[[], None],
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Listen on one connection until it fails; a burst of notices gives one sync.

    Each wait is its own notifies() call: psycopg holds the connection while one is being read,
    so a second call nested inside the first would never return.
    """
    connection.execute(f"LISTEN {CHANNEL}")
    log("directory.listener.connected")
    run_sync()
    while True:
        notices = sum(1 for _ in connection.notifies(timeout=IDLE_CHECK_SECONDS, stop_after=1))
        if not notices:
            connection.execute("SELECT 1")
            continue
        sleep(SETTLE_SECONDS)
        notices += sum(1 for _ in connection.notifies(timeout=0))
        log("directory.listener.changed", notices=notices)
        run_sync()


def listen_forever(
    connect: Connect,
    run_sync: Callable[[], None],
    sleep: Callable[[float], None] = time.sleep,
    rounds: int | None = None,
) -> None:
    """Reconnect after every failure, waiting 1 s, 2 s, 4 s … up to five minutes."""
    backoff = 1.0
    attempt = 0
    while rounds is None or attempt < rounds:
        attempt += 1
        started = time.monotonic()
        try:
            with connect() as connection:
                serve(connection, run_sync, sleep)
        except Exception as error:  # noqa: BLE001 — any failure means reconnect
            log("directory.listener.disconnected", error=type(error).__name__)
        if time.monotonic() - started > MAX_BACKOFF_SECONDS:
            backoff = 1.0  # it ran for a while: this is a fresh outage
        sleep(backoff)
        backoff = min(backoff * 2, MAX_BACKOFF_SECONDS)
