import time
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import JWTError, jwk, jwt

from src.core.config import Settings, get_settings
from src.modules.auth.service import MicrosoftAuthService, session_response

TENANT = "11111111-1111-4111-8111-111111111111"
CLIENT = "22222222-2222-4222-8222-222222222222"
OID = "33333333-3333-4333-8333-333333333333"


@pytest.fixture
def entra(monkeypatch):
    settings = get_settings()
    for name, value in {
        "auth_mode": "entra",
        "entra_tenant_id": TENANT,
        "entra_client_id": CLIENT,
        "entra_client_secret": "test-secret",
    }.items():
        monkeypatch.setattr(settings, name, value)
    return settings


def test_login_binds_state_nonce_pkce_and_http_only_cookie(entra):
    response = MicrosoftAuthService(None).login()
    query = parse_qs(urlparse(response.headers["location"]).query)
    assert query["response_type"] == ["code"]
    assert query["code_challenge_method"] == ["S256"]
    assert "offline_access" not in query["scope"][0]
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "SameSite=lax" in response.headers["set-cookie"]
    assert "test-secret" not in response.headers["location"]


@pytest.mark.parametrize(
    "case",
    ["valid", "nonce", "tenant", "audience", "issuer", "expired", "signature", "missing-exp"],
)
async def test_validates_microsoft_signed_identity_and_all_binding_claims(entra, monkeypatch, case):
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = private.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    public = private.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    key = jwk.construct(public, algorithm="RS256").to_dict()
    key["kid"] = "test-key"
    claims = {
        "sub": "subject",
        "oid": OID,
        "tid": TENANT,
        "aud": CLIENT,
        "iss": f"https://login.microsoftonline.com/{TENANT}/v2.0",
        "iat": int(time.time()),
        "exp": int(time.time()) + 600,
        "nonce": "nonce",
    }
    if case == "nonce":
        claims["nonce"] = "forged"
    if case == "tenant":
        claims["tid"] = OID
    if case == "audience":
        claims["aud"] = OID
    if case == "issuer":
        claims["iss"] = "https://evil.example"
    if case == "expired":
        claims["exp"] = int(time.time()) - 600
    if case == "missing-exp":
        del claims["exp"]
    if case == "signature":
        other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem = other.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    token = jwt.encode(claims, pem, algorithm="RS256", headers={"kid": "test-key"})

    def handle(request):
        if request.url.path.endswith("/token"):
            assert b"code_verifier=verifier" in request.content
            return httpx.Response(200, json={"id_token": token})
        return httpx.Response(200, json={"keys": [key]})

    factory = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: factory(transport=httpx.MockTransport(handle), **kwargs),
    )
    service = MicrosoftAuthService(None)
    if case == "valid":
        assert (await service.exchange_and_validate("code", "verifier", "nonce"))["oid"] == OID
    else:
        with pytest.raises((JWTError, ValueError)):
            await service.exchange_and_validate("code", "verifier", "nonce")


async def test_invalid_state_rejected_before_any_token_exchange(entra, monkeypatch):
    service = MicrosoftAuthService(None)
    cookie = jwt.encode(
        {
            "typ": "oauth-state",
            "state": "real",
            "nonce": "n",
            "verifier": "v",
            "exp": int(time.time()) + 600,
        },
        entra.jwt_secret_key,
        algorithm="HS256",
    )
    response = await service.callback("code", "forged", cookie, "")
    assert response.status_code == 303 and response.headers["location"].endswith("authError=1")


def test_production_settings_reject_demo_or_incomplete_entra():
    with pytest.raises(ValueError):
        Settings(_env_file=None, environment="production", auth_mode="demo")
    with pytest.raises(ValueError):
        Settings(_env_file=None, auth_mode="entra", entra_tenant_id=TENANT, entra_client_id=CLIENT)


def test_state_cookie_keeps_the_versioned_auth_path_by_default(entra):
    assert "Path=/api/v1/auth" in MicrosoftAuthService(None).login().headers["set-cookie"]


def test_state_cookie_follows_a_callback_served_on_another_path(entra, monkeypatch):
    monkeypatch.setattr(entra, "entra_redirect_uri", "https://portal.example/api/auth/callback")
    response = MicrosoftAuthService(None).login()
    query = parse_qs(urlparse(response.headers["location"]).query)
    assert query["redirect_uri"] == ["https://portal.example/api/auth/callback"]
    assert "Path=/api/auth;" in response.headers["set-cookie"]


def test_sign_in_for_a_linked_app_goes_straight_back_to_its_launch():
    launch = "/api/v1/auth/launch/vpinsights-local?challenge=c&state=s"
    response = session_response("raw-session", launch)
    assert response.status_code == 303
    assert response.headers["location"] == launch
    assert "canvas_session=raw-session" in response.headers["set-cookie"]


@pytest.mark.parametrize(
    "continue_to",
    ["", "https://evil.example/api/v1/auth/launch/x?a=1", "//evil.example/x", "/access/other"],
)
def test_sign_in_without_a_safe_continuation_lands_on_the_access_page(continue_to):
    response = session_response("raw-session", continue_to)
    assert response.headers["location"] == f"{get_settings().frontend_url}/access"
