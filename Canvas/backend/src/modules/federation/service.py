import base64
import hashlib
import secrets
import time
from urllib.parse import urlencode, urlsplit

from src.core.config import get_settings
from src.core.exceptions import ForbiddenError, NotFoundError, UnauthorizedError
from src.models.federation import LinkedSessionModel, LoginCodeModel
from src.modules.access.service import AccessService
from src.modules.federation.repository import FederationRepository
from src.modules.federation.schemas import CodeExchange, CodeExchangeResponse, LinkedIdentity
from src.modules.sessions.service import session_hash


def callback_url(launch_url: str) -> str:
    """Where a linked app receives its code: under the app's own path, so an app served below
    a path (https://host/hrm) does not collide with another app at the root of the same host."""
    address = urlsplit(launch_url)
    prefix = address.path.rstrip("/")
    return f"{address.scheme}://{address.netloc}{prefix}/api/auth/shared/callback"


def pkce_challenge(verifier: str) -> str:
    return (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )


class FederationService:
    def __init__(self, repository: FederationRepository, access: AccessService) -> None:
        self._repository = repository
        self._access = access

    async def launch(self, service_id: str, challenge: str, state: str, raw_session: str) -> str:
        try:
            user = await self._access.authenticate(raw_session)
        except UnauthorizedError:
            query = urlencode({"challenge": challenge, "state": state})
            pending = f"/api/v1/auth/launch/{service_id}?{query}"
            return f"{get_settings().frontend_url}/access?{urlencode({'returnTo': pending})}"
        await self._access.service_context(user, service_id)
        service = await self._access.repository.service(service_id)
        if service is None:
            raise NotFoundError("Service not found.", "SERVICE_NOT_FOUND")
        address = urlsplit(service.launch_url)
        if not address.netloc:
            raise ForbiddenError(
                "A linked app needs its own absolute address.", "ABSOLUTE_URL_REQUIRED"
            )
        code = secrets.token_urlsafe(48)
        await self._repository.create_code(
            LoginCodeModel(
                id=session_hash(code),
                root_hash=session_hash(raw_session),
                service_id=service_id,
                challenge=challenge,
                expires_at=time.time() + 60,
            )
        )
        return f"{callback_url(service.launch_url)}?{urlencode({'code': code, 'state': state})}"

    async def exchange(self, body: CodeExchange) -> CodeExchangeResponse:
        ticket = await self._repository.consume(
            session_hash(body.code), body.service_id, pkce_challenge(body.verifier), time.time()
        )
        if ticket is None:
            raise UnauthorizedError(
                "The sign-in link expired or was already used.", "BAD_LOGIN_CODE"
            )
        identity = await self._identity(ticket.root_hash, body.service_id)
        raw = secrets.token_urlsafe(48)
        await self._repository.create_link(
            LinkedSessionModel(
                id=session_hash(raw),
                root_hash=ticket.root_hash,
                service_id=body.service_id,
                created_at=time.time(),
            )
        )
        return CodeExchangeResponse(app_session=raw, identity=identity)

    async def verify(
        self, service_id: str, authorization: str, activity: bool = True
    ) -> LinkedIdentity:
        scheme, _, raw = authorization.partition(" ")
        if scheme.lower() != "bearer" or not raw:
            raise UnauthorizedError("An app session is required.", "APP_SESSION_REQUIRED")
        link = await self._repository.get_link(session_hash(raw))
        if link is None or link.service_id != service_id:
            raise UnauthorizedError("The app session is invalid.", "BAD_APP_SESSION")
        return await self._identity(link.root_hash, service_id, activity)

    async def logout(self, service_id: str, authorization: str) -> None:
        scheme, _, raw = authorization.partition(" ")
        if scheme.lower() != "bearer" or not raw:
            raise UnauthorizedError("An app session is required.", "APP_SESSION_REQUIRED")
        link = await self._repository.get_link(session_hash(raw))
        if link is None or link.service_id != service_id:
            raise UnauthorizedError("The app session is invalid.", "BAD_APP_SESSION")
        # Losing app membership must never prevent ending the shared session.
        session = await self._access.sessions.require(link.root_hash)
        await self._access.sessions.revoke(session.user_id, session.public_id)

    async def _identity(
        self, hashed: str, service_id: str, activity: bool = True
    ) -> LinkedIdentity:
        session = await self._access.sessions.require(hashed)
        user = await self._access.repository.identity(session.user_id)
        if user is None or not user.enabled:
            raise UnauthorizedError("The account is unavailable.", "ACCOUNT_DISABLED")
        role = await self._access.service_role(user, service_id)
        if activity:
            await self._access.sessions.touch_service(hashed, service_id)
        settings = get_settings()
        return LinkedIdentity(
            **self._access.sessions.describe_state(session).model_dump(),
            service_id=service_id,
            role=role,
            tenant_id=settings.entra_tenant_id if settings.auth_mode == "entra" else None,
            auth_mode=settings.auth_mode,
            display_name=user.display_name,
            email=user.email,
            platform_admin=self._access.is_platform_admin(user.id),
        )
