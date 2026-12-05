import structlog
from fastapi import Depends, Header

from src.core.config import get_settings
from src.core.exceptions import ForbiddenError, UnauthorizedError
from src.core.security import decode_access_token
from src.modules.access.dependencies import get_access_service
from src.modules.access.service import AccessService
from src.modules.apps.dependencies import get_registry
from src.modules.apps.schemas import AppContext
from src.modules.apps.service import AppRegistryService
from src.modules.context.repository import MockUserRepository
from src.modules.context.service import ContextTokenService


def get_context_service(
    registry: AppRegistryService = Depends(get_registry),
) -> ContextTokenService:
    return ContextTokenService(MockUserRepository(), registry)


async def get_app_context(
    authorization: str = Header(default=""),
    service: ContextTokenService = Depends(get_context_service),
    access: AccessService = Depends(get_access_service),
) -> AppContext:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise UnauthorizedError("A bearer context token is required.", "MISSING_TOKEN")
    context = service.verify(token)
    claims = decode_access_token(token) or {}
    if claims.get("auth") == "session":
        context = await access.verify_context_session(
            str(claims.get("sid", "")), context.user_id, context.app_id
        )
    elif not get_settings().is_development or get_settings().auth_mode != "demo":
        raise UnauthorizedError("Sign in with Microsoft to continue.", "SESSION_REQUIRED")
    structlog.contextvars.bind_contextvars(app_id=context.app_id, user_id=context.user_id)
    return context


def require_analyst(context: AppContext = Depends(get_app_context)) -> AppContext:
    if context.role != "analyst":
        raise ForbiddenError("Viewers can open canvases but cannot change them.", "ROLE_FORBIDDEN")
    return context
