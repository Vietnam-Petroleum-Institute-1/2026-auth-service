"""Tests use their own data directory — never the developer's backend/data."""

import asyncio
import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="canvas-tests-"))
os.environ["DATA_DIR"] = str(_TMP / "data")
os.environ["LOG_DIR"] = str(_TMP / "logs")
os.environ["ENVIRONMENT"] = "development"
os.environ["AUTH_MODE"] = "demo"
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_TMP / 'data' / 'canvas_app.sqlite'}"
os.environ["PUBLIC_RATE_LIMIT_PER_MINUTE"] = "10000"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import src.models  # noqa: E402,F401
from src.core.database import Base, engine  # noqa: E402
from src.main import app  # noqa: E402


async def _create_tables() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


asyncio.run(_create_tables())


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
