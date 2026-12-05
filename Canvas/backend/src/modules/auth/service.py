import base64
import hashlib
import re
import secrets
import time
from typing import Any
from urllib.parse import urlencode
from uuid import UUID

import httpx
from fastapi.responses import RedirectResponse
from jose import JWTError, jwt

from src.core.config import get_settings
from src.core.exceptions import ForbiddenError, NotFoundError, UnauthorizedError
from src.core.logging import logger
from src.modules.access.service import AccessService

SESSION_COOKIE = "canvas_session"
STATE_COOKIE = "canvas_oauth"


def safe_continuation(value: str) -> str:
    from urllib.parse import urlsplit

    path = urlsplit(value)
    if (
        not path.scheme
        and not path.netloc
        and not path.fragment
        and "\\" not in value
        and re.fullmatch(r"/api/v1/auth/launch/[a-z][a-z0-9_-]{0,39}", path.path)
    ):
        return value[:1000]
    return ""


def session_response(raw: str, continue_to: str = "") -> RedirectResponse:
    settings = get_settings()
    # A sign-in started by a linked app goes straight back to its launch step
    # (same backend, so a relative path) instead of waiting on the access page:
    # the app's own sign-in state only lives a few minutes.
    target = safe_continuation(continue_to) or f"{settings.frontend_url}/access"
    response = RedirectResponse(target, status_code=303)
    response.set_cookie(
        SESSION_COOKIE,
        raw,
        httponly=True,
        secure=not settings.is_development,
        samesite="lax",
        max_age=settings.session_hours * 3600,
        path="/api/v1",
    )
    response.delete_cookie(STATE_COOKIE, path=settings.oauth_state_cookie_path)
    response.headers["Cache-Control"] = "no-store"
    return response


class MicrosoftAuthService:
    def __init__(self, access: AccessService) -> None:
        self.access = access

    def login(self, continue_to: str = "") -> RedirectResponse:
        settings = get_settings()
        if settings.auth_mode != "entra":
            raise NotFoundError(
                "Configure Microsoft sign-in first, or use the local demo.", "ENTRA_DISABLED"
            )
        state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .rstrip(b"=")
            .decode()
        )
        cookie = jwt.encode(
            {
                "state": state,
                "nonce": nonce,
                "verifier": verifier,
                "typ": "oauth-state",
                "continue": safe_continuation(continue_to),
                "exp": int(time.time()) + 600,
            },
            settings.jwt_secret_key,
            algorithm="HS256",
        )
        query = urlencode(
            {
                "client_id": settings.entra_client_id,
                "response_type": "code",
                "redirect_uri": settings.entra_redirect_uri,
                "response_mode": "query",
                "scope": "openid profile email",
                "state": state,
                "nonce": nonce,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            }
        )
        response = RedirectResponse(
            f"https://login.microsoftonline.com/{settings.entra_tenant_id}/oauth2/v2.0/authorize?{query}"
        )
        response.set_cookie(
            STATE_COOKIE,
            cookie,
            httponly=True,
            secure=not settings.is_development,
            samesite="lax",
            max_age=600,
            path=settings.oauth_state_cookie_path,
        )
        response.headers["Cache-Control"] = "no-store"
        return response

    async def callback(
        self,
        code: str,
        state: str,
        cookie: str,
        error: str,
        old_session: str = "",
        user_agent: str = "",
    ) -> RedirectResponse:
        settings = get_settings()
        if settings.auth_mode != "entra":
            raise NotFoundError("Microsoft sign-in is disabled.", "ENTRA_DISABLED")
        try:
            pending = jwt.decode(
                cookie, settings.jwt_secret_key, algorithms=["HS256"], options={"require_exp": True}
            )
            if pending.get("typ") != "oauth-state" or not secrets.compare_digest(
                state, pending["state"]
            ):
                raise ValueError("state")
            if error or not code:
                raise ValueError("cancelled")
            claims = await self.exchange_and_validate(code, pending["verifier"], pending["nonce"])
            user_id = str(UUID(claims["oid"]))
        except (JWTError, ValueError, KeyError, TypeError, httpx.HTTPError):
            logger.warning("auth.microsoft_failed")
            response = RedirectResponse(
                f"{settings.frontend_url}/access?authError=1", status_code=303
            )
            response.delete_cookie(STATE_COOKIE, path=settings.oauth_state_cookie_path)
            return response
        if old_session:
            await self.access.logout(old_session)
        try:
            raw = await self.access.start_session(
                user_id,
                str(claims.get("name", "Microsoft user")),
                str(claims.get("preferred_username", claims.get("email", ""))),
                user_agent,
            )
        except ForbiddenError:
            logger.warning("auth.account_refused", user_id=user_id)
            response = RedirectResponse(
                f"{settings.frontend_url}/access?authError=account", status_code=303
            )
            response.delete_cookie(STATE_COOKIE, path=settings.oauth_state_cookie_path)
            return response
        return session_response(raw, str(pending.get("continue", "")))

    async def exchange_and_validate(self, code: str, verifier: str, nonce: str) -> dict[str, Any]:
        settings = get_settings()
        authority = f"https://login.microsoftonline.com/{settings.entra_tenant_id}"
        async with httpx.AsyncClient(timeout=15) as client:
            token_response = await client.post(
                f"{authority}/oauth2/v2.0/token",
                data={
                    "client_id": settings.entra_client_id,
                    "client_secret": settings.entra_client_secret,
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": settings.entra_redirect_uri,
                    "code_verifier": verifier,
                    "scope": "openid profile email",
                },
            )
            token_response.raise_for_status()
            encoded = token_response.json()["id_token"]
            keys_response = await client.get(f"{authority}/discovery/v2.0/keys")
            keys_response.raise_for_status()
        kid = jwt.get_unverified_header(encoded).get("kid")
        key = next((k for k in keys_response.json()["keys"] if k.get("kid") == kid), None)
        if key is None:
            raise UnauthorizedError(
                "Microsoft signing key is unavailable. Try signing in again.", "SIGNING_KEY"
            )
        claims: dict[str, Any] = jwt.decode(
            encoded,
            key,
            algorithms=["RS256"],
            audience=settings.entra_client_id,
            issuer=f"{authority}/v2.0",
            options={
                "require_exp": True,
                "require_iat": True,
                "require_sub": True,
                "require_aud": True,
            },
        )
        if claims.get("tid") != settings.entra_tenant_id or claims.get("nonce") != nonce:
            raise ValueError("tenant or nonce")
        return claims
