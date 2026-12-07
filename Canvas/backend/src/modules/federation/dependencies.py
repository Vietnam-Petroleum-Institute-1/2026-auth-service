from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_db
from src.modules.access.dependencies import get_access_service
from src.modules.access.service import AccessService
from src.modules.federation.repository import FederationRepository
from src.modules.federation.service import FederationService


def get_federation_service(
    db: AsyncSession = Depends(get_db), access: AccessService = Depends(get_access_service)
) -> FederationService:
    return FederationService(FederationRepository(db), access)
