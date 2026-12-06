from collections.abc import Iterator
from contextlib import contextmanager, suppress

from src.modules.directory import listener
from src.modules.directory.listener import CHANNEL, listen_forever, serve


class FakeConnection:
    """Each wait delivers the next burst (0 = a quiet wait), then fails like a dropped link."""

    def __init__(self, bursts: list[int]) -> None:
        self.bursts = list(bursts)
        self.pending = 0
        self.queries: list[str] = []

    def execute(self, query: str) -> None:
        self.queries.append(query)

    def notifies(
        self, *, timeout: float | None = None, stop_after: int | None = None
    ) -> Iterator[object]:
        if timeout == 0:
            while self.pending:
                self.pending -= 1
                yield object()
            return
        assert stop_after == 1 and timeout == listener.IDLE_CHECK_SECONDS
        if not self.bursts:
            raise ConnectionError("server closed the connection")
        burst = self.bursts.pop(0)
        if burst:
            self.pending = burst - 1
            yield object()


def test_a_burst_of_notices_gives_one_sync_after_the_catch_up_sync() -> None:
    connection = FakeConnection([3, 0, 1])
    syncs: list[int] = []
    sleeps: list[float] = []
    with suppress(ConnectionError):
        serve(connection, lambda: syncs.append(1), sleeps.append)
    assert connection.queries == [f"LISTEN {CHANNEL}", "SELECT 1"]
    assert len(syncs) == 3  # catch-up + one per burst
    assert sleeps == [listener.SETTLE_SECONDS, listener.SETTLE_SECONDS]


def test_every_reconnect_syncs_again_and_waits_longer_each_time() -> None:
    syncs: list[int] = []
    sleeps: list[float] = []
    connects = 0

    @contextmanager
    def connect() -> Iterator[FakeConnection]:
        nonlocal connects
        connects += 1
        if connects == 2:
            raise OSError("connection refused")
        yield FakeConnection([])

    listen_forever(connect, lambda: syncs.append(1), sleeps.append, rounds=4)
    assert connects == 4
    assert len(syncs) == 3  # the refused attempt never synced
    assert sleeps == [1.0, 2.0, 4.0, 8.0]
