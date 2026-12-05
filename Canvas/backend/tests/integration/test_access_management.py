from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.core.config import get_settings

ORIGIN = {"Origin": "http://localhost:3000"}


def login(client: TestClient, user: str = "demo.admin") -> None:
    response = client.post("/api/v1/auth/demo-session", json={"userId": user}, headers=ORIGIN)
    assert response.status_code == 204, response.text
    assert "HttpOnly" in response.headers["set-cookie"]


def context(client: TestClient, service: str = "operations") -> dict[str, str]:
    response = client.post("/api/v1/auth/context-tokens", json={"appId": service}, headers=ORIGIN)
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['accessToken']}"}


def create_doc(client: TestClient, headers: dict[str, str]) -> dict:
    response = client.post(
        "/api/v1/canvases",
        headers=headers,
        json={
            "title": "Private review",
            "document": {
                "schemaVersion": 1,
                "viewport": {"x": 0, "y": 0, "zoom": 1},
                "widgets": [],
            },
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_cookie_session_requires_origin_and_logout_revokes_existing_context(
    client: TestClient,
) -> None:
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
    assert client.get("/api/v1/auth/me").json()["platformAdmin"] is True
    headers = context(client)
    assert client.get("/api/v1/semantic-profile", headers=headers).status_code == 200
    assert client.post("/api/v1/auth/logout", headers=ORIGIN).status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/semantic-profile", headers=headers).status_code == 401


def test_private_documents_sharing_and_immediate_revoke(client: TestClient) -> None:
    login(client, "vy.viewer")
    viewer = context(client)
    login(client, "an.analyst")
    login(client)
    admin = context(client)
    doc = create_doc(client, admin)
    path = f"/api/v1/canvases/{doc['canvasId']}"
    login(client, "vy.viewer")
    viewer = context(client)
    assert client.get(path, headers=viewer).status_code == 404
    assert doc["canvasId"] not in {
        row["canvasId"] for row in client.get("/api/v1/canvases", headers=viewer).json()["items"]
    }
    login(client)
    admin = context(client)
    assert (
        client.put(
            f"{path}/grants/vy.viewer", json={"permission": "editor"}, headers=admin
        ).status_code
        == 403
    )
    assert (
        client.put(
            f"{path}/grants/vy.viewer", json={"permission": "viewer"}, headers=admin
        ).status_code
        == 200
    )
    assert (
        client.put(
            f"{path}/grants/missing.user", json={"permission": "viewer"}, headers=admin
        ).status_code
        == 403
    )
    login(client, "vy.viewer")
    viewer = context(client)
    shared = client.get(path, headers=viewer)
    assert shared.status_code == 200 and shared.json()["canEdit"] is False
    assert (
        client.put(
            path,
            json={"title": "changed", "version": 1, "document": doc["document"]},
            headers=viewer,
        ).status_code
        == 403
    )
    assert (
        client.put(
            f"{path}/grants/an.analyst", json={"permission": "editor"}, headers=viewer
        ).status_code
        == 404
    )
    login(client)
    admin = context(client)
    assert client.delete(f"{path}/grants/vy.viewer", headers=admin).status_code == 204
    login(client, "vy.viewer")
    assert client.get(path, headers=context(client)).status_code == 404


def test_service_admin_is_scoped_and_platform_role_does_not_imply_app_role(
    client: TestClient,
) -> None:
    login(client, "an.analyst")
    login(client)
    service_id = f"service-{uuid4().hex[:10]}"
    service_path = f"/api/v1/access/services/{service_id}"
    body = {"name": "Linked app", "launchUrl": "https://example.com", "enabled": True}
    assert client.put(service_path, json=body, headers=ORIGIN).status_code == 200
    assert (
        client.post(
            "/api/v1/auth/context-tokens", json={"appId": service_id}, headers=ORIGIN
        ).status_code
        == 403
    )
    assert (
        client.put(
            f"{service_path}/members/an.analyst", json={"role": "service_admin"}, headers=ORIGIN
        ).status_code
        == 200
    )
    login(client, "an.analyst")
    assert client.get(f"{service_path}/members").status_code == 200
    assert client.put(service_path, json=body, headers=ORIGIN).status_code == 403
    assert client.get("/api/v1/access/services/sales/members").status_code == 403
    assert client.get("/api/v1/access/audit").status_code == 403
    assert (
        client.put(
            f"{service_path}/members/unknown", json={"role": "analyst"}, headers=ORIGIN
        ).status_code
        == 404
    )


def test_service_disable_and_membership_downgrade_apply_to_issued_tokens(
    client: TestClient,
) -> None:
    login(client)
    doc = create_doc(client, context(client))
    path = f"/api/v1/canvases/{doc['canvasId']}"
    member_path = "/api/v1/access/services/operations/members/demo.admin"
    assert client.put(member_path, json={"role": "viewer"}, headers=ORIGIN).status_code == 200
    headers = context(client)
    assert (
        client.post(
            "/api/v1/canvases",
            headers=headers,
            json={"title": "denied", "document": doc["document"]},
        ).status_code
        == 403
    )
    assert (
        client.put(member_path, json={"role": "service_admin"}, headers=ORIGIN).status_code == 200
    )
    headers = context(client)
    body = {"name": "Operations Analytics", "launchUrl": "/canvas?app=operations", "enabled": False}
    assert (
        client.put("/api/v1/access/services/operations", json=body, headers=ORIGIN).status_code
        == 200
    )
    assert client.get(path, headers=headers).status_code == 403
    body["enabled"] = True
    assert (
        client.put("/api/v1/access/services/operations", json=body, headers=ORIGIN).status_code
        == 200
    )
    assert client.get(path, headers=headers).status_code == 200
    assert client.delete(member_path, headers=ORIGIN).status_code == 204
    assert client.get(path, headers=headers).status_code == 403
    # Signing back in must not silently restore a revoked membership.
    login(client)
    assert (
        client.post(
            "/api/v1/auth/context-tokens", json={"appId": "operations"}, headers=ORIGIN
        ).status_code
        == 403
    )
    assert (
        client.put(member_path, json={"role": "service_admin"}, headers=ORIGIN).status_code == 200
    )


def test_edit_permission_does_not_allow_resharing_or_cross_app_access(client: TestClient) -> None:
    login(client, "an.analyst")
    login(client)
    admin = context(client)
    doc = create_doc(client, admin)
    path = f"/api/v1/canvases/{doc['canvasId']}"
    assert (
        client.put(
            f"{path}/grants/an.analyst", json={"permission": "editor"}, headers=admin
        ).status_code
        == 200
    )
    login(client, "an.analyst")
    analyst = context(client)
    assert client.get(path, headers=analyst).json()["canEdit"] is True
    assert (
        client.put(
            path,
            headers=analyst,
            json={"title": "Edited", "version": 1, "document": doc["document"]},
        ).status_code
        == 200
    )
    assert client.delete(path, headers=analyst).status_code == 404
    assert (
        client.put(
            f"{path}/grants/vy.viewer", json={"permission": "viewer"}, headers=analyst
        ).status_code
        == 404
    )
    sales = context(client, "sales")
    assert client.get(path, headers=sales).status_code == 404


def test_registry_validation_pagination_and_audit(client: TestClient) -> None:
    login(client)
    for address in ("javascript:alert(1)", "//evil.test", "/\\evil.test", "http://evil.test"):
        assert (
            client.put(
                "/api/v1/access/services/unsafe",
                json={"name": "Unsafe", "launchUrl": address},
                headers=ORIGIN,
            ).status_code
            == 422
        )
    assert client.get("/api/v1/access/services?limit=101").status_code == 422
    assert client.get("/api/v1/access/users?limit=1").json()["limit"] == 1
    audit = client.get("/api/v1/access/audit?limit=1").json()
    assert len(audit["items"]) == 1 and audit["total"] > 0
    assert audit["items"][0]["action"]


def test_registers_a_local_service_and_persists_the_normalized_address(client: TestClient) -> None:
    login(client)
    service_id = f"hrm-local-{uuid4().hex[:8]}"
    response = client.put(
        f"/api/v1/access/services/{service_id}",
        json={"name": "Local HRM", "launchUrl": "localhost:3410", "enabled": True},
        headers=ORIGIN,
    )
    assert response.status_code == 200, response.text
    assert response.json()["launchUrl"] == "http://localhost:3410"
    assert response.json()["supportsDocuments"] is False
    listed = client.get("/api/v1/access/services?limit=100").json()["items"]
    assert any(
        row["serviceId"] == service_id and row["launchUrl"] == "http://localhost:3410"
        for row in listed
    )


def test_entra_mode_rejects_all_demo_entry_points_and_forged_user_ids(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "auth_mode", "entra")
    assert (
        client.post(
            "/api/v1/auth/demo-session", json={"userId": "demo.admin"}, headers=ORIGIN
        ).status_code
        == 404
    )

    assert (
        client.post(
            "/api/v1/context-tokens", json={"appId": "sales", "userId": "an.analyst"}
        ).status_code
        == 404
    )
    assert client.get("/api/v1/mock-users").status_code == 404
    assert client.post(
        "/api/v1/auth/context-tokens",
        json={"appId": "sales", "userId": "demo.admin"},
        headers=ORIGIN,
    ).status_code in (401, 422)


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


def test_demo_sessions_and_contexts_cannot_cross_into_microsoft_mode(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    login(client)
    token = context(client)
    monkeypatch.setattr(get_settings(), "auth_mode", "entra")
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/semantic-profile", headers=token).status_code == 401


def test_microsoft_callback_creates_bound_session_without_auto_granting_services(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import time

    from jose import jwt

    from src.modules.auth.service import MicrosoftAuthService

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
    assert client.get("/api/v1/access/services").json()["items"] == []
    assert (
        client.post(
            "/api/v1/auth/context-tokens", json={"appId": "operations"}, headers=ORIGIN
        ).status_code
        == 403
    )
    monkeypatch.setattr(settings, "entra_tenant_id", "44444444-4444-4444-8444-444444444444")
    assert client.get("/api/v1/auth/me").status_code == 401
