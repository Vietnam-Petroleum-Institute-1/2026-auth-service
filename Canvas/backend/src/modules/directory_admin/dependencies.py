from typing import Annotated

from fastapi import Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import get_settings
from src.core.database import get_db
from src.core.exceptions import ForbiddenError
from src.modules.access.dependencies import get_access_service
from src.modules.access.service import AccessService
from src.modules.directory_admin.repository import ADMIN_ROLE, DirectoryAdminRepository
from src.modules.directory_admin.service import DirectoryAdminService
from src.modules.federation.dependencies import get_federation_service
from src.modules.federation.service import FederationService


def get_directory_admin_service(
    db: AsyncSession = Depends(get_db), access: AccessService = Depends(get_access_service)
) -> DirectoryAdminService:
    return DirectoryAdminService(DirectoryAdminRepository(db), access, access.sessions)


async def get_portal_admin(
    authorization: str = Header(default=""),
    federation: FederationService = Depends(get_federation_service),
) -> str:
    """The portal calls on behalf of a signed-in admin, with that admin's own app session."""
    identity = await federation.verify(get_settings().portal_service_id, authorization, False)
    if not (identity.platform_admin or identity.role == ADMIN_ROLE):
        raise ForbiddenError("Only portal admins may manage accounts.", "PORTAL_ADMIN_REQUIRED")
    return identity.user_id


PortalAdmin = Annotated[str, Depends(get_portal_admin)]
DirectoryAdmin = Annotated[DirectoryAdminService, Depends(get_directory_admin_service)]
