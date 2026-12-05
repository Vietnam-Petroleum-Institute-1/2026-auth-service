import asyncio
import time
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from jose import jwt

from src.core.config import get_settings
from src.core.database import get_db
from src.core.exceptions import UnprocessableError
from src.models.access import IdentityModel
from src.modules.auth.service import MicrosoftAuthService
from src.modules.directory.repository import DirectoryRepository
from src.modules.directory.schemas import DirectoryAccount, ImportResult
from src.modules.directory.service import DirectoryService


def account(object_id: str, active: bool = True) -> DirectoryAccount:
    return DirectoryAccount(
        object_id=UUID(object_id),
        display_name="Cán bộ thử",
        email="test@example.com",
        active=active,
    )


async def _import(accounts: list[DirectoryAccount]) -> ImportResult:
    async for session in get_db():
        return await DirectoryService(DirectoryRepository(session)).import_accounts(accounts)
    raise AssertionError("no session")


async def _identity(user_id: str) -> IdentityModel | None:
    async for session in get_db():
        return await session.get(IdentityModel, user_id)
    raise AssertionError("no session")


def test_import_mirrors_the_hrm_snapshot_and_disables_accounts_it_drops() -> None:
    kept, dropped, inactive = (str(uuid4()) for _ in range(3))
    first = asyncio.run(_import([account(kept), account(dropped), account(inactive, False)]))
    assert (first.added, first.updated, first.removed, first.active) == (3, 0, 0, 2)
    second = asyncio.run(_import([account(kept)]))
    assert (second.added, second.updated, second.removed) == (0, 1, 1)
    gone = asyncio.run(_identity(dropped))
    assert gone is not None and gone.source == "hrm" and not gone.enabled
    still = asyncio.run(_identity(kept))
    assert still is not None and still.enabled


def test_import_refuses_a_snapshot_without_any_active_account() -> None:
    with pytest.raises(UnprocessableError):
        asyncio.run(_import([account(str(uuid4()), False)]))


@pytest.fixture
def directory_entra(monkeypatch: pytest.MonkeyPatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "auth_mode", "entra")
    monkeypatch.setattr(settings, "entra_tenant_id", "11111111-1111-4111-8111-111111111111")
    monkeypatch.setattr(settings, "entra_client_id", "22222222-2222-4222-8222-222222222222")
    monkeypatch.setattr(settings, "require_directory_account", True)
    return settings


def callback_as(client: TestClient, monkeypatch: pytest.MonkeyPatch, user_id: str) -> str:
    async def exchange(self, code, verifier, nonce):
        return {"oid": user_id, "name": "Microsoft Test User", "preferred_username": ""}

    monkeypatch.setattr(MicrosoftAuthService, "exchange_and_validate", exchange)
    state = {"typ": "oauth-state", "state": "s", "nonce": "n", "verifier": "v"}
    cookie = jwt.encode(
        {**state, "exp": int(time.time()) + 600}, get_settings().jwt_secret_key, algorithm="HS256"
    )
    client.cookies.set("canvas_oauth", cookie, path="/api/v1/auth")
    response = client.get("/api/v1/auth/callback?code=c&state=s", follow_redirects=False)
    assert response.status_code == 303
    return response.headers["location"]


def test_sign_in_refuses_accounts_hrm_does_not_list_as_active(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, directory_entra
) -> None:
    active, inactive = str(uuid4()), str(uuid4())
    asyncio.run(_import([account(active), account(inactive, False)]))

    for refused in (str(uuid4()), inactive):
        location = callback_as(client, monkeypatch, refused)
        assert location == "http://localhost:3000/access?authError=account"
        assert client.get("/api/v1/auth/me").status_code == 401

    assert callback_as(client, monkeypatch, active) == "http://localhost:3000/access"
    assert client.get("/api/v1/auth/me").json()["userId"] == active
