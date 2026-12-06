import fcntl
import json
from pathlib import Path

import pytest

from src.modules.directory.schemas import DirectoryAccount, ImportResult
from src.modules.directory.sync import export_command, record, run_export, sync_directory

SNAPSHOT = json.dumps(
    [
        {"object_id": "00000000-0000-4000-8000-000000000001", "active": True},
        {"object_id": "00000000-0000-4000-8000-000000000002", "active": False},
    ]
).encode()


class Importer:
    def __init__(self) -> None:
        self.calls: list[int] = []

    async def __call__(self, accounts: list[DirectoryAccount]) -> ImportResult:
        self.calls.append(len(accounts))
        return ImportResult(added=1, updated=1, removed=0, active=1)


async def test_imports_a_new_snapshot_then_skips_it_while_unchanged(tmp_path: Path) -> None:
    importer = Importer()
    first = await sync_directory(lambda: SNAPSHOT, importer, tmp_path)
    second = await sync_directory(lambda: SNAPSHOT, importer, tmp_path)
    assert first == {"outcome": "imported", "rows": 2, "added": 1, "updated": 1, "removed": 0,
                     "active": 1}  # fmt: skip
    assert second == {"outcome": "unchanged", "rows": 2}
    assert importer.calls == [2]


async def test_a_changed_snapshot_is_imported_again(tmp_path: Path) -> None:
    importer = Importer()
    await sync_directory(lambda: SNAPSHOT, importer, tmp_path)
    await sync_directory(lambda: SNAPSHOT.replace(b"false", b"true"), importer, tmp_path)
    assert importer.calls == [2, 2]


async def test_a_failed_import_keeps_the_old_marker_so_the_next_run_retries(tmp_path: Path) -> None:
    async def failing(accounts: list[DirectoryAccount]) -> ImportResult:
        raise RuntimeError("database locked")

    with pytest.raises(RuntimeError):
        await sync_directory(lambda: SNAPSHOT, failing, tmp_path)
    assert not (tmp_path / "directory-sync.sha256").exists()


async def test_a_failed_or_malformed_export_never_reaches_the_import(tmp_path: Path) -> None:
    importer = Importer()

    def broken() -> bytes:
        raise RuntimeError("HRM export exited with 2")

    with pytest.raises(RuntimeError):
        await sync_directory(broken, importer, tmp_path)
    with pytest.raises(ValueError):
        await sync_directory(lambda: b"psql: error", importer, tmp_path)
    assert importer.calls == []


async def test_a_run_already_in_progress_makes_the_second_one_step_aside(tmp_path: Path) -> None:
    importer = Importer()
    with (tmp_path / "directory-sync.lock").open("w") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert await sync_directory(lambda: SNAPSHOT, importer, tmp_path) == {"outcome": "busy"}
    assert importer.calls == []


def test_the_export_is_read_only_psql_for_one_tenant() -> None:
    command = export_command("vpi_hr", "00000000-0000-4000-8000-0000000000aa")
    assert command[:5] == ["sudo", "-n", "-u", "postgres", "psql"]
    assert "tenant=00000000-0000-4000-8000-0000000000aa" in command
    assert "ON_ERROR_STOP=1" in command
    assert command[-2:] == ["-f", "-"]  # stdin: postgres cannot read files in the app home
    with pytest.raises(ValueError):
        export_command("vpi_hr", "")


def test_a_failing_export_command_raises_without_quoting_its_output() -> None:
    with pytest.raises(RuntimeError) as failure:
        run_export(["sh", "-c", "echo secret-detail >&2; exit 3"])
    assert "secret-detail" not in str(failure.value)
    assert run_export(["sh", "-c", "printf '[]'"]) == b"[]"


def test_the_export_query_is_sent_on_stdin() -> None:
    assert run_export(["cat"], query=b"select 1;") == b"select 1;"
    assert b"tenant" in run_export(["cat"])  # the default is the bundled export query


def test_each_outcome_is_one_json_line_of_counts(tmp_path: Path) -> None:
    line = record({"outcome": "unchanged", "rows": 2}, tmp_path)
    logged = (tmp_path / "directory-sync.log").read_text().splitlines()
    assert logged == [line]
    assert json.loads(line)["event"] == "directory.sync"
