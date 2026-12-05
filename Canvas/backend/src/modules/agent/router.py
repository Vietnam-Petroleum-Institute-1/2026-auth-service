from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import get_settings
from src.core.database import get_db
from src.core.schemas import Page
from src.modules.agent.repository import AgentRunRepository
from src.modules.agent.schemas import (
    AgentRunDetail,
    AgentRunRequest,
    AgentRunResponse,
    AgentRunSummary,
)
from src.modules.agent.service import AgentService
from src.modules.apps.dependencies import get_registry
from src.modules.apps.schemas import AppContext
from src.modules.apps.service import AppRegistryService
from src.modules.context.dependencies import get_app_context, require_analyst
from src.modules.planner.provider import get_planner_provider
from src.modules.query.repository import QueryRepository
from src.modules.query.service import QueryService

router = APIRouter(prefix="/api/v1/agent-runs", tags=["agent"])


def get_agent_service(
    db: AsyncSession = Depends(get_db),
    registry: AppRegistryService = Depends(get_registry),
) -> AgentService:
    return AgentService(
        registry,
        QueryService(registry, QueryRepository()),
        get_planner_provider(get_settings().planner_provider),
        AgentRunRepository(db),
    )


@router.post("", response_model=AgentRunResponse, status_code=status.HTTP_201_CREATED)
async def create_agent_run(
    body: AgentRunRequest,
    request: Request,
    context: AppContext = Depends(require_analyst),
    service: AgentService = Depends(get_agent_service),
) -> AgentRunResponse:
    return await service.run(body, context, request.state.request_id)


@router.get("", response_model=Page[AgentRunSummary])
async def list_agent_runs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    context: AppContext = Depends(get_app_context),
    service: AgentService = Depends(get_agent_service),
) -> Page[AgentRunSummary]:
    items, total = await service.list_runs(context, limit, offset)
    return Page[AgentRunSummary](items=items, total=total, limit=limit, offset=offset)


@router.get("/{run_id}", response_model=AgentRunDetail)
async def get_agent_run(
    run_id: str,
    context: AppContext = Depends(get_app_context),
    service: AgentService = Depends(get_agent_service),
) -> AgentRunDetail:
    return await service.get_run(run_id, context)
