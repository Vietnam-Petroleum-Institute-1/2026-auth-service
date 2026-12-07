import secrets
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient

from src.main import app
from src.modules.federation.service import pkce_challenge
from tests.integration.support import ORIGIN, login, register_service, set_member


def launch_and_exchange(
    client: TestClient, service_id: str, callback: str = "https://linked.example.test"
) -> dict:
    verifier = secrets.token_urlsafe(48)
    state = secrets.token_urlsafe(32)
    response = client.get(
        f"/api/v1/auth/launch/{service_id}",
        params={"challenge": pkce_challenge(verifier), "state": state},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    target = urlsplit(response.headers["location"])
    assert f"{target.scheme}://{target.netloc}{target.path}" == (
        f"{callback}/api/auth/shared/callback"
    )
    query = parse_qs(target.query)
    assert query["state"] == [state]
    ticket = {"code": query["code"][0], "verifier": verifier, "serviceId": service_id}
    exchanged = client.post("/api/v1/auth/launch-code-exchanges", json=ticket)
    assert exchanged.status_code == 200, exchanged.text
    body: dict = exchanged.json()
    body["ticket"] = ticket
    return body


def linked(client: TestClient, service_id: str) -> str:
    register_service(service_id)
    set_member(service_id, "demo.admin", "analyst")
    return str(launch_and_exchange(client, service_id)["appSession"])


def bearer(app_session: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {app_session}"}


def test_logout_in_one_app_ends_the_shared_session_for_every_app(client):
    login(client)
    proof = linked(client, "hrm-test")
    other = linked(client, "another-test")
    assert (
        client.post(
            "/api/v1/auth/linked-sessions/hrm-test/logout", headers=bearer(proof)
        ).status_code
        == 204
    )
    assert (
        client.get("/api/v1/auth/linked-sessions/another-test", headers=bearer(other)).status_code
        == 401
    )
    assert client.get("/api/v1/auth/me").status_code == 401


def test_signing_out_of_the_hub_ends_linked_app_sessions(client):
    login(client)
    proof = linked(client, "hrm-test")
    assert client.post("/api/v1/auth/logout", headers=ORIGIN).status_code == 204
    assert (
        client.get("/api/v1/auth/linked-sessions/hrm-test", headers=bearer(proof)).status_code
        == 401
    )


def test_code_is_one_use_and_app_session_is_bound_to_one_service(client):
    login(client)
    register_service("hrm-test")
    set_member("hrm-test", "demo.admin", "analyst")
    body = launch_and_exchange(client, "hrm-test")
    proof = body["appSession"]
    assert client.post("/api/v1/auth/launch-code-exchanges", json=body["ticket"]).status_code == 401
    assert (
        client.get("/api/v1/auth/linked-sessions/sales", headers=bearer(proof)).status_code == 401
    )
    response = client.get(
        "/api/v1/auth/linked-sessions/hrm-test?activity=false", headers=bearer(proof)
    )
    assert response.status_code == 200 and response.json()["userId"] == "demo.admin"
    assert "appSession" not in response.json()


def test_losing_service_access_does_not_prevent_global_logout(client):
    login(client)
    proof = linked(client, "hrm-test")
    set_member("hrm-test", "demo.admin", None)
    assert (
        client.get("/api/v1/auth/linked-sessions/hrm-test", headers=bearer(proof)).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/auth/linked-sessions/hrm-test/logout", headers=bearer(proof)
        ).status_code
        == 204
    )
    assert client.get("/api/v1/auth/me").status_code == 401


def test_a_disabled_service_refuses_its_sessions(client):
    login(client)
    proof = linked(client, "hrm-disabled")
    register_service("hrm-disabled", enabled=False)
    assert (
        client.get("/api/v1/auth/linked-sessions/hrm-disabled", headers=bearer(proof)).status_code
        == 403
    )


def test_sessions_on_another_device_are_independent(client):
    with TestClient(app) as second:
        login(client)
        login(second)
        proof = linked(second, "hrm-test")
        assert client.post("/api/v1/auth/logout", headers=ORIGIN).status_code == 204
        assert (
            second.get("/api/v1/auth/linked-sessions/hrm-test", headers=bearer(proof)).status_code
            == 200
        )


def test_wrong_pkce_does_not_consume_code_and_signed_out_launch_goes_to_sign_in(client):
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
    register_service("hrm-pkce")
    set_member("hrm-pkce", "demo.admin", "analyst")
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


def test_default_role_admits_accounts_without_membership_and_names_them(client):
    login(client)
    register_service("portal-test", "https://portal.example.test", default_role="viewer")
    body = launch_and_exchange(client, "portal-test", "https://portal.example.test")
    identity = body["identity"]
    assert identity["role"] == "viewer"
    assert identity["displayName"] == "Demo Administrator" and "email" in identity
    assert identity["platformAdmin"] is True
    headers = bearer(body["appSession"])
    assert (
        client.get("/api/v1/auth/linked-sessions/portal-test", headers=headers).json()["role"]
        == "viewer"
    )
    register_service("portal-test", "https://portal.example.test", default_role=None)
    assert (
        client.get("/api/v1/auth/linked-sessions/portal-test", headers=headers).status_code == 403
    )


def test_membership_role_wins_over_default_role(client):
    login(client)
    register_service("portal-admin-test", "https://portal.example.test", default_role="viewer")
    set_member("portal-admin-test", "demo.admin", "service_admin")
    identity = launch_and_exchange(client, "portal-admin-test", "https://portal.example.test")[
        "identity"
    ]
    assert identity["role"] == "service_admin"


def test_an_app_served_below_a_path_gets_its_code_under_that_path(client):
    login(client)
    register_service("hrm-path", "https://linked.example.test/hrm/")
    set_member("hrm-path", "demo.admin", "analyst")
    launch_and_exchange(client, "hrm-path", "https://linked.example.test/hrm")
