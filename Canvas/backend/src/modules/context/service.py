"""Issues and verifies short-lived context tokens carrying app, user and role claims."""

from typing import Any

from src.core.config import get_settings
from src.core.exceptions import ForbiddenError, NotFoundError, UnauthorizedError
from src.core.logging import logger
from src.core.security import create_access_token, decode_access_token
from src.modules.apps.schemas import AppContext
from src.modules.apps.service import AppRegistryService
from src.modules.context.repository import MockUserRepository
from src.modules.context.schemas import ContextTokenResponse, MockUserResponse

TOKEN_TYPE = "canvas-context"


class ContextTokenService:
    def __init__(self, users: MockUserRepository, registry: AppRegistryService) -> None:
        self._users = users
        self._registry = registry

    def list_mock_users(self) -> list[MockUserResponse]:
        if get_settings().auth_mode != "demo" or not get_settings().is_development:
            raise NotFoundError("Mock users are disabled.", "MOCK_AUTH_DISABLED")
        return [
            MockUserResponse(
                user_id=u.user_id, display_name=u.display_name, role=u.role, app_ids=list(u.app_ids)
            )
            for u in self._users.list_users()
        ]

    def issue(self, app_id: str, user_id: str) -> ContextTokenResponse:
        settings = get_settings()
        if not settings.is_development or settings.auth_mode != "demo":
            raise NotFoundError("Mock context tokens are disabled.", "MOCK_AUTH_DISABLED")
        self._registry.get_profile(app_id)
        user = self._users.get(user_id)
        if user is None:
            raise NotFoundError(f"Unknown mock user '{user_id}'.", "UNKNOWN_USER")
        if app_id not in user.app_ids:
            raise ForbiddenError(f"User '{user_id}' has no access to '{app_id}'.", "APP_FORBIDDEN")
        context = AppContext(
            app_id=app_id, user_id=user.user_id, role=user.role, display_name=user.display_name
        )
        token = create_access_token(
            user.user_id,
            {"app": app_id, "role": user.role, "name": user.display_name, "typ": TOKEN_TYPE},
        )
        logger.info("context_token.issued", app_id=app_id, user_id=user.user_id, role=user.role)
        return ContextTokenResponse(
            access_token=token,
            expires_in=settings.jwt_access_expire_minutes * 60,
            context=context,
        )

    def verify(self, token: str) -> AppContext:
        claims: dict[str, Any] | None = decode_access_token(token)
        if not claims or claims.get("typ") != TOKEN_TYPE:
            raise UnauthorizedError("Context token is missing, invalid or expired.", "BAD_TOKEN")
        if get_settings().auth_mode != "demo" and claims.get("auth") != "session":
            raise UnauthorizedError("Sign in with Microsoft to continue.", "BAD_TOKEN")
        app_id = str(claims.get("app", ""))
        if not self._registry.is_registered(app_id):
            raise UnauthorizedError("Token refers to an unknown application.", "BAD_TOKEN")
        return AppContext(
            app_id=app_id,
            user_id=str(claims["sub"]),
            role=claims.get("role", "viewer"),
            display_name=str(claims.get("name", claims["sub"])),
        )
