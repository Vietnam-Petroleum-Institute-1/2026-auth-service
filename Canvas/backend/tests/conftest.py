"""Test session uses its own seeded data directory — never the developer's backend/data."""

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
os.environ["AGENT_RATE_LIMIT_PER_MINUTE"] = "10000"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from scripts.seed_demo_data import seed_all  # noqa: E402

seed_all(Path(os.environ["DATA_DIR"]))

import src.models  # noqa: E402,F401
from src.core.database import Base, engine  # noqa: E402
from src.main import app  # noqa: E402


async def _create_tables() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


asyncio.run(_create_tables())

DATA_DIR = Path(os.environ["DATA_DIR"])


@pytest.fixture(scope="session")
def data_dir() -> Path:
    return DATA_DIR


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


def auth_headers(client: TestClient, app_id: str, user_id: str = "an.analyst") -> dict[str, str]:
    response = client.post("/api/v1/context-tokens", json={"appId": app_id, "userId": user_id})
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['accessToken']}"}


@pytest.fixture
def ops_headers(client: TestClient) -> dict[str, str]:
    return auth_headers(client, "operations")


@pytest.fixture
def sales_headers(client: TestClient) -> dict[str, str]:
    return auth_headers(client, "sales")
