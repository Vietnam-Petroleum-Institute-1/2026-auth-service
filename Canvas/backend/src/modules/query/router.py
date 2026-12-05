from fastapi import APIRouter, Depends, status

from src.modules.apps.dependencies import get_registry
from src.modules.apps.schemas import AppContext
from src.modules.apps.service import AppRegistryService
from src.modules.context.dependencies import get_app_context
from src.modules.query.repository import QueryRepository
from src.modules.query.schemas import QueryExecution, QueryRunRequest
from src.modules.query.service import QueryService

router = APIRouter(prefix="/api/v1", tags=["query"])


def get_query_service(registry: AppRegistryService = Depends(get_registry)) -> QueryService:
    return QueryService(registry, QueryRepository())


@router.post("/query-runs", response_model=QueryExecution, status_code=status.HTTP_201_CREATED)
async def create_query_run(
    body: QueryRunRequest,
    context: AppContext = Depends(get_app_context),
    service: QueryService = Depends(get_query_service),
) -> QueryExecution:
    return await service.run(body.query_plan, context)
