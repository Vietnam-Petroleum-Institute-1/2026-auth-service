from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import get_settings
from src.core.database import get_db
from src.core.exceptions import ForbiddenError
from src.models.access import IdentityModel
from src.modules.access.repository import AccessRepository
from src.modules.access.service import AccessService
from src.modules.sessions.dependencies import get_session_service
from src.modules.sessions.service import SessionService


def get_access_service(
    db: AsyncSession = Depends(get_db),
    sessions: SessionService = Depends(get_session_service),
) -> AccessService:
    return AccessService(AccessRepository(db), sessions)


def require_origin(request: Request) -> None:
    if request.headers.get("origin") != get_settings().frontend_origin:
        raise ForbiddenError("Open the application to make this change.", "ORIGIN_REQUIRED")


async def get_identity(
    request: Request, access: AccessService = Depends(get_access_service)
) -> IdentityModel:
    # Only "who is signed in" checks use this, and they must not keep an idle session alive.
    return await access.authenticate(request.cookies.get("canvas_session", ""))
