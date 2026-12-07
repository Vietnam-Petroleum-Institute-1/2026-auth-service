import time

import pytest
from fastapi.testclient import TestClient
from jose import jwt

from src.core.config import get_settings
from src.modules.auth.service import MicrosoftAuthService
from tests.integration.support import ORIGIN, login


def test_cookie_session_requires_origin_and_logout_ends_it(client: TestClient) -> None:
    assert client.get("/api/v1/auth/me").status_code == 401
    assert (
        client.post("/api/v1/auth/demo-session", json={"userId": "demo.admin"}).status_code == 403
    )
    assert (
        client.post(
            "/api/v1/auth/demo-session",
            json={"userId": "demo.admin"},
            headers={"Origin": "https://evil.example"},
        ).status_code
        == 403
    )
    login(client)
    me = client.get("/api/v1/auth/me")
    assert me.json()["platformAdmin"] is True and me.headers["cache-control"] == "no-store"
    assert client.post("/api/v1/auth/logout").status_code == 403
    assert client.post("/api/v1/auth/logout", headers=ORIGIN).status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401


def test_only_demo_accounts_can_use_demo_sign_in(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/demo-session", json={"userId": "someone.else"}, headers=ORIGIN
    )
    assert response.status_code == 422


def test_entra_mode_rejects_demo_sign_in(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "auth_mode", "entra")
    assert (
        client.post(
            "/api/v1/auth/demo-session", json={"userId": "demo.admin"}, headers=ORIGIN
        ).status_code
        == 404
    )


def test_public_endpoints_are_rate_limited_and_do_not_cache_identity(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from src.core.middleware import _hits

    _hits.clear()
    monkeypatch.setattr(get_settings(), "public_rate_limit_per_minute", 1)
    first = client.get("/api/v1/auth/config")
    assert first.status_code == 200 and first.headers["cache-control"] == "no-store"
    assert client.get("/api/v1/auth/login").status_code == 429
    _hits.clear()


def test_demo_sessions_cannot_cross_into_microsoft_mode(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    login(client)
    monkeypatch.setattr(get_settings(), "auth_mode", "entra")
    assert client.get("/api/v1/auth/me").status_code == 401


def test_idle_session_checks_do_not_keep_it_alive(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import src.modules.sessions.service as sessions

    login(client)
    assert client.get("/api/v1/auth/me").status_code == 200
    now = sessions.time.time()
    monkeypatch.setattr(sessions.time, "time", lambda: now + 31 * 60)
    assert client.get("/api/v1/auth/me").status_code == 401


def test_microsoft_callback_creates_a_session_bound_to_the_tenant(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "auth_mode", "entra")
    monkeypatch.setattr(settings, "entra_tenant_id", "11111111-1111-4111-8111-111111111111")
    monkeypatch.setattr(settings, "entra_client_id", "22222222-2222-4222-8222-222222222222")
    user_id = "33333333-3333-4333-8333-333333333333"

    async def exchange(self, code, verifier, nonce):
        assert (code, verifier, nonce) == ("code", "verifier", "nonce")
        return {"oid": user_id, "name": "Microsoft Test User", "preferred_username": ""}

    monkeypatch.setattr(MicrosoftAuthService, "exchange_and_validate", exchange)
    cookie = jwt.encode(
        {
            "typ": "oauth-state",
            "state": "state",
            "nonce": "nonce",
            "verifier": "verifier",
            "exp": int(time.time()) + 600,
        },
        settings.jwt_secret_key,
        algorithm="HS256",
    )
    client.cookies.set("canvas_oauth", cookie, path="/api/v1/auth")
    response = client.get("/api/v1/auth/callback?code=code&state=state", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "http://localhost:3000/access"
    assert client.get("/api/v1/auth/me").json()["userId"] == user_id
    monkeypatch.setattr(settings, "entra_tenant_id", "44444444-4444-4444-8444-444444444444")
    assert client.get("/api/v1/auth/me").status_code == 401
