from fastapi import APIRouter, Depends

from src.modules.apps.dependencies import get_registry
from src.modules.apps.schemas import AppContext, AppSummary, SemanticCatalog
from src.modules.apps.service import AppRegistryService
from src.modules.context.dependencies import get_app_context

router = APIRouter(prefix="/api/v1", tags=["apps"])


@router.get("/apps", response_model=list[AppSummary])
async def list_apps(registry: AppRegistryService = Depends(get_registry)) -> list[AppSummary]:
    return registry.list_apps()


@router.get("/semantic-profile", response_model=SemanticCatalog)
async def get_semantic_profile(
    context: AppContext = Depends(get_app_context),
    registry: AppRegistryService = Depends(get_registry),
) -> SemanticCatalog:
    return await registry.get_catalog(context.app_id)
