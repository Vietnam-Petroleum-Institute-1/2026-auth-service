from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import get_settings
from src.core.database import get_db
from src.core.exceptions import ForbiddenError
from src.models.access import IdentityModel
from src.modules.access.repository import AccessRepository
from src.modules.access.service import AccessService
from src.modules.apps.dependencies import get_registry
from src.modules.apps.service import AppRegistryService
from src.modules.sessions.dependencies import get_session_service
from src.modules.sessions.service import SessionService


def get_access_service(
    db: AsyncSession = Depends(get_db),
    registry: AppRegistryService = Depends(get_registry),
    sessions: SessionService = Depends(get_session_service),
) -> AccessService:
    return AccessService(AccessRepository(db), registry, sessions)


def require_origin(request: Request) -> None:
    if request.headers.get("origin") != get_settings().frontend_url.rstrip("/"):
        raise ForbiddenError("Open the application to make this change.", "ORIGIN_REQUIRED")


async def get_identity(
    request: Request, access: AccessService = Depends(get_access_service)
) -> IdentityModel:
    raw = request.cookies.get("canvas_session", "")
    user = await access.authenticate(raw)
    if request.url.path not in {
        "/api/v1/auth/me",
        "/api/v1/auth/session-state",
        "/api/v1/auth/sessions",
    }:
        await access.sessions.touch_activity(raw)
    return user
