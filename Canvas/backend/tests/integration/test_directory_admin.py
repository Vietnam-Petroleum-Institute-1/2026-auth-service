from fastapi.testclient import TestClient

from tests.integration.support import login, register_service, set_member
from tests.integration.test_shared_sessions import bearer, launch_and_exchange

PORTAL = "vpinsights"


def portal_session(client: TestClient, user: str) -> dict[str, str]:
    """Sign in as `user` and open the portal the way VPInsights does."""
    register_service(PORTAL, default_role="viewer")
    # A new demo sign-in ends the session in the cookie jar; each user here is a separate device.
    client.cookies.clear()
    login(client, user)
    return bearer(str(launch_and_exchange(client, PORTAL)["appSession"]))


def test_directory_needs_a_portal_session(client):
    assert client.get("/api/v1/directory/summary").status_code == 401
    assert client.get("/api/v1/linked-services").status_code == 401


def test_a_portal_member_cannot_manage_accounts(client):
    set_member(PORTAL, "an.analyst", None)
    member = portal_session(client, "an.analyst")
    response = client.get("/api/v1/directory/users", headers=member)
    assert response.status_code == 403
    assert response.json()["code"] == "PORTAL_ADMIN_REQUIRED"


def test_admin_lists_accounts_with_portal_role_and_open_sessions(client):
    set_member(PORTAL, "an.analyst", None)
    portal_session(client, "an.analyst")
    admin = portal_session(client, "demo.admin")

    page = client.get(
        "/api/v1/directory/users", params={"query": "analyst", "pageSize": 5}, headers=admin
    )
    assert page.status_code == 200, page.text
    body = page.json()
    assert body["pageSize"] == 5 and body["page"] == 1
    analyst = next(item for item in body["items"] if item["userId"] == "an.analyst")
    assert analyst["portalRole"] == "member"
    assert analyst["isSystemAdmin"] is False
    assert analyst["activeSessions"] >= 1

    admins = client.get(
        "/api/v1/directory/users", params={"portalRole": "admin"}, headers=admin
    ).json()
    assert {item["userId"] for item in admins["items"]} >= {"demo.admin"}
    assert all(item["portalRole"] == "admin" for item in admins["items"])

    summary = client.get("/api/v1/directory/summary", headers=admin).json()
    assert summary["admins"] >= 1 and summary["activeSessions"] >= 2


def test_page_size_is_capped(client):
    admin = portal_session(client, "demo.admin")
    assert (
        client.get("/api/v1/directory/users", params={"pageSize": 101}, headers=admin).status_code
        == 422
    )


def test_admin_grants_and_removes_the_portal_admin_role(client):
    set_member(PORTAL, "an.analyst", None)
    admin = portal_session(client, "demo.admin")
    url = "/api/v1/directory/users/an.analyst/portal-role"

    granted = client.put(url, json={"role": "admin"}, headers=admin)
    assert granted.status_code == 200, granted.text
    assert granted.json()["portalRole"] == "admin"
    entry = granted.json()["history"][0]
    assert entry["action"] == "portal_role.changed"
    assert entry["value"] == "admin"
    assert entry["actorName"] == "Demo Administrator"
    assert entry["at"].endswith("Z") or entry["at"].endswith("+00:00")

    removed = client.put(url, json={"role": "member"}, headers=admin)
    assert removed.json()["portalRole"] == "member"


def test_a_system_admin_keeps_the_admin_role(client):
    admin = portal_session(client, "demo.admin")
    response = client.put(
        "/api/v1/directory/users/demo.admin/portal-role", json={"role": "member"}, headers=admin
    )
    assert response.status_code == 409
    assert response.json()["code"] == "SYSTEM_ADMIN"


def test_unknown_account_is_not_found(client):
    admin = portal_session(client, "demo.admin")
    assert client.get("/api/v1/directory/users/nobody", headers=admin).status_code == 404


def test_ending_an_account_session_signs_it_out_of_linked_apps(client):
    set_member(PORTAL, "an.analyst", None)
    member = portal_session(client, "an.analyst")
    admin = portal_session(client, "demo.admin")

    detail = client.get("/api/v1/directory/users/an.analyst", headers=admin).json()
    assert detail["sessions"], detail
    session = detail["sessions"][0]
    assert "Linked app" in session["apps"]

    ended = client.delete(
        f"/api/v1/directory/users/an.analyst/sessions/{session['sessionId']}", headers=admin
    )
    assert ended.status_code == 204
    assert client.get(f"/api/v1/auth/linked-sessions/{PORTAL}", headers=member).status_code == 401
    assert (
        client.delete(
            f"/api/v1/directory/users/an.analyst/sessions/{session['sessionId']}", headers=admin
        ).status_code
        == 404
    )


def test_ending_every_session_of_an_account(client):
    set_member(PORTAL, "an.analyst", None)
    portal_session(client, "an.analyst")
    portal_session(client, "an.analyst")
    admin = portal_session(client, "demo.admin")

    assert (
        client.delete("/api/v1/directory/users/an.analyst/sessions", headers=admin).status_code
        == 204
    )
    detail = client.get("/api/v1/directory/users/an.analyst", headers=admin).json()
    assert detail["sessions"] == []
    assert detail["activeSessions"] == 0
    assert detail["history"][0]["action"] == "sessions.ended"


def test_admin_turns_shared_sign_in_on_and_off_for_an_app(client):
    admin = portal_session(client, "demo.admin")

    created = client.post(
        "/api/v1/linked-services",
        json={"name": "Quản lý nhân sự", "launchUrl": "https://hrm.example.test"},
        headers=admin,
    )
    assert created.status_code == 201, created.text
    service = created.json()
    assert created.headers["location"] == f"/api/v1/linked-services/{service['serviceId']}"
    assert service["enabled"] is True and service["activeSessions"] == 0

    paused = client.patch(
        f"/api/v1/linked-services/{service['serviceId']}", json={"enabled": False}, headers=admin
    )
    assert paused.status_code == 200 and paused.json()["enabled"] is False

    listed = client.get("/api/v1/linked-services", headers=admin).json()["items"]
    assert any(item["serviceId"] == service["serviceId"] for item in listed)


def test_shared_sign_in_rejects_unsafe_addresses_and_keeps_the_portal_on(client):
    admin = portal_session(client, "demo.admin")
    unsafe = client.post(
        "/api/v1/linked-services",
        json={"name": "Lạ", "launchUrl": "javascript:alert(1)"},
        headers=admin,
    )
    assert unsafe.status_code == 422
    portal = client.patch(
        f"/api/v1/linked-services/{PORTAL}", json={"enabled": False}, headers=admin
    )
    assert portal.status_code == 409
    missing = client.patch(
        "/api/v1/linked-services/app-none", json={"enabled": True}, headers=admin
    )
    assert missing.status_code == 404
