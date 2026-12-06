import secrets
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient

from src.main import app
from src.modules.federation.service import pkce_challenge
from tests.integration.test_access_management import ORIGIN, context, login


def linked(
    client: TestClient,
    service_id: str = "hrm-test",
    launch_url: str = "https://linked.example.test",
    callback_path: str = "/api/auth/shared/callback",
) -> tuple[str, dict]:
    body = {"name": "Linked app", "launchUrl": launch_url, "enabled": True}
    assert (
        client.put(f"/api/v1/access/services/{service_id}", headers=ORIGIN, json=body).status_code
        == 200
    )
    assert (
        client.put(
            f"/api/v1/access/services/{service_id}/members/demo.admin",
            headers=ORIGIN,
            json={"role": "analyst"},
        ).status_code
        == 200
    )
    verifier = secrets.token_urlsafe(48)
    state = secrets.token_urlsafe(32)
    response = client.get(
        f"/api/v1/auth/launch/{service_id}",
        params={"challenge": pkce_challenge(verifier), "state": state},
        follow_redirects=False,
    )
    assert response.status_code == 303
    target = urlsplit(response.headers["location"])
    assert target.scheme == "https" and target.netloc == "linked.example.test"
    assert target.path == callback_path
    query = parse_qs(target.query)
    assert query["state"] == [state]
    ticket = {"code": query["code"][0], "verifier": verifier, "serviceId": service_id}
    exchanged = client.post("/api/v1/auth/launch-code-exchanges", json=ticket)
    assert exchanged.status_code == 200, exchanged.text
    return exchanged.json()["appSession"], ticket


def test_logout_in_one_app_revokes_canvas_tokens_and_other_linked_apps(client):
    login(client)
    ops, sales = context(client), context(client, "sales")
    proof, _ = linked(client, "hrm-test")
    other, _ = linked(client, "another-test")
    assert (
        client.post(
            "/api/v1/auth/linked-sessions/hrm-test/logout",
            headers={"Authorization": f"Bearer {proof}"},
        ).status_code
        == 204
    )
    assert client.get("/api/v1/semantic-profile", headers=ops).status_code == 401
    assert client.get("/api/v1/semantic-profile", headers=sales).status_code == 401
    assert (
        client.get(
            "/api/v1/auth/linked-sessions/another-test",
            headers={"Authorization": f"Bearer {other}"},
        ).status_code
        == 401
    )
    assert client.get("/api/v1/auth/session-state").status_code == 401


def test_code_is_one_use_and_app_session_is_bound_to_one_service(client):
    login(client)
    proof, ticket = linked(client)
    assert client.post("/api/v1/auth/launch-code-exchanges", json=ticket).status_code == 401
    assert (
        client.get(
            "/api/v1/auth/linked-sessions/sales", headers={"Authorization": f"Bearer {proof}"}
        ).status_code
        == 401
    )
    response = client.get(
        "/api/v1/auth/linked-sessions/hrm-test?activity=false",
        headers={"Authorization": f"Bearer {proof}"},
    )
    assert response.status_code == 200 and response.json()["userId"] == "demo.admin"
    assert "appSession" not in response.json()


def test_losing_service_access_does_not_prevent_global_logout(client):
    login(client)
    token = context(client)
    proof, _ = linked(client)
    assert client.delete(
        "/api/v1/access/services/hrm-test/members/demo.admin", headers=ORIGIN
    ).status_code == 204
    headers = {"Authorization": f"Bearer {proof}"}
    assert client.get("/api/v1/auth/linked-sessions/hrm-test", headers=headers).status_code == 403
    assert client.post(
        "/api/v1/auth/linked-sessions/hrm-test/logout", headers=headers
    ).status_code == 204
    assert client.get("/api/v1/semantic-profile", headers=token).status_code == 401


def test_revoke_other_device_and_logout_all_preserve_user_memberships(client):
    with TestClient(app) as second:
        login(client)
        login(second)
        second_token = context(second)
        second_id = second.get("/api/v1/auth/session-state").json()["sessionId"]
        assert (
            client.delete(f"/api/v1/auth/sessions/{second_id}", headers=ORIGIN).status_code == 204
        )
        assert second.get("/api/v1/semantic-profile", headers=second_token).status_code == 401
        assert client.get("/api/v1/auth/me").status_code == 200
        login(second)
        second_token = context(second)
        assert client.post("/api/v1/auth/logout-all", headers=ORIGIN).status_code == 204
        assert second.get("/api/v1/semantic-profile", headers=second_token).status_code == 401
        login(client)
        assert context(client)


def test_sessions_do_not_expose_credentials_and_other_users_cannot_revoke_them(client):
    login(client)
    context(client)
    current = client.get("/api/v1/auth/session-state").json()["sessionId"]
    rows = client.get("/api/v1/auth/sessions?limit=100").json()["items"]
    record = next(row for row in rows if row["sessionId"] == current)
    assert record["isCurrent"] and record["active"] and "operations" in record["serviceIds"]
    assert len(current) == 32
    assert not {"id", "token", "rootHash", "accessToken", "appSession"} & record.keys()
    login(client, "vy.viewer")
    assert client.delete(f"/api/v1/auth/sessions/{current}", headers=ORIGIN).status_code == 404


def test_idle_session_checks_do_not_keep_it_alive(client, monkeypatch):
    import src.modules.sessions.service as sessions

    login(client)
    state = client.get("/api/v1/auth/session-state").json()
    assert (
        client.get("/api/v1/auth/session-state").json()["idleExpiresAt"] == state["idleExpiresAt"]
    )
    now = sessions.time.time()
    monkeypatch.setattr(sessions.time, "time", lambda: now + 31 * 60)
    assert client.get("/api/v1/auth/session-state").status_code == 401


def test_wrong_pkce_does_not_consume_code_and_signed_out_launch_returns_to_hub(client):
    verifier, state = secrets.token_urlsafe(48), secrets.token_urlsafe(32)
    response = client.get(
        "/api/v1/auth/launch/hrm-test",
        params={"challenge": pkce_challenge(verifier), "state": state},
        follow_redirects=False,
    )
    assert response.status_code == 303 and response.headers["location"].startswith(
        "http://localhost:3000/access?returnTo="
    )
    login(client)
    assert (
        client.put(
            "/api/v1/access/services/hrm-pkce",
            headers=ORIGIN,
            json={"name": "PKCE", "launchUrl": "https://linked.example.test"},
        ).status_code
        == 200
    )
    client.put(
        "/api/v1/access/services/hrm-pkce/members/demo.admin",
        headers=ORIGIN,
        json={"role": "analyst"},
    )
    response = client.get(
        "/api/v1/auth/launch/hrm-pkce",
        params={"challenge": pkce_challenge(verifier), "state": state},
        follow_redirects=False,
    )
    code = parse_qs(urlsplit(response.headers["location"]).query)["code"][0]
    body = {"code": code, "serviceId": "hrm-pkce", "verifier": secrets.token_urlsafe(48)}
    assert client.post("/api/v1/auth/launch-code-exchanges", json=body).status_code == 401
    body["verifier"] = verifier
    assert client.post("/api/v1/auth/launch-code-exchanges", json=body).status_code == 200


def launch_and_exchange(client: TestClient, service_id: str) -> dict:
    verifier = secrets.token_urlsafe(48)
    response = client.get(
        f"/api/v1/auth/launch/{service_id}",
        params={"challenge": pkce_challenge(verifier), "state": secrets.token_urlsafe(32)},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    code = parse_qs(urlsplit(response.headers["location"]).query)["code"][0]
    ticket = {"code": code, "verifier": verifier, "serviceId": service_id}
    exchanged = client.post("/api/v1/auth/launch-code-exchanges", json=ticket)
    assert exchanged.status_code == 200, exchanged.text
    body: dict = exchanged.json()
    return body


def test_default_role_admits_accounts_without_membership_and_names_them(client):
    login(client)
    service = {
        "name": "Portal",
        "launchUrl": "https://portal.example.test",
        "defaultRole": "viewer",
    }
    saved = client.put("/api/v1/access/services/portal-test", headers=ORIGIN, json=service)
    assert saved.status_code == 200 and saved.json()["defaultRole"] == "viewer"
    body = launch_and_exchange(client, "portal-test")
    identity = body["identity"]
    assert identity["role"] == "viewer"
    assert identity["displayName"] == "Demo Administrator" and "email" in identity
    assert identity["platformAdmin"] is True
    headers = {"Authorization": f"Bearer {body['appSession']}"}
    assert client.get("/api/v1/auth/linked-sessions/portal-test", headers=headers).json()[
        "role"
    ] == "viewer"

    service["defaultRole"] = None
    client.put("/api/v1/access/services/portal-test", headers=ORIGIN, json=service)
    revoked = client.get("/api/v1/auth/linked-sessions/portal-test", headers=headers)
    assert revoked.status_code == 403


def test_membership_role_wins_over_default_role(client):
    login(client)
    client.put(
        "/api/v1/access/services/portal-admin-test",
        headers=ORIGIN,
        json={
            "name": "Portal",
            "launchUrl": "https://portal.example.test",
            "defaultRole": "viewer",
        },
    )
    granted = client.put(
        "/api/v1/access/services/portal-admin-test/members/demo.admin",
        headers=ORIGIN,
        json={"role": "service_admin"},
    )
    assert granted.status_code == 200
    assert launch_and_exchange(client, "portal-admin-test")["identity"]["role"] == "service_admin"


def test_saving_a_service_without_default_role_keeps_it(client):
    login(client)
    body = {"name": "Portal", "launchUrl": "https://portal.example.test", "defaultRole": "viewer"}
    client.put("/api/v1/access/services/portal-keep", headers=ORIGIN, json=body)
    body.pop("defaultRole")
    saved = client.put("/api/v1/access/services/portal-keep", headers=ORIGIN, json=body)
    assert saved.status_code == 200 and saved.json()["defaultRole"] == "viewer"


def test_an_app_served_below_a_path_gets_its_code_under_that_path(client):
    login(client)
    linked(client, "hrm-path", "https://linked.example.test/hrm/", "/hrm/api/auth/shared/callback")
