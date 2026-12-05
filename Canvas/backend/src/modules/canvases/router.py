from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_db
from src.core.schemas import Page
from src.modules.access.dependencies import get_access_service
from src.modules.access.schemas import GrantInput, GrantResponse
from src.modules.access.service import AccessService
from src.modules.apps.schemas import AppContext
from src.modules.canvases.repository import CanvasRepository
from src.modules.canvases.schemas import (
    CanvasCreate,
    CanvasResponse,
    CanvasSummary,
    CanvasUpdate,
)
from src.modules.canvases.service import CanvasService
from src.modules.context.dependencies import get_app_context, require_analyst

router = APIRouter(prefix="/api/v1/canvases", tags=["canvases"])


def get_canvas_service(
    db: AsyncSession = Depends(get_db), access: AccessService = Depends(get_access_service)
) -> CanvasService:
    return CanvasService(CanvasRepository(db), access)


@router.get("", response_model=Page[CanvasSummary])
async def list_canvases(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    context: AppContext = Depends(get_app_context),
    service: CanvasService = Depends(get_canvas_service),
) -> Page[CanvasSummary]:
    items, total = await service.list(context, limit, offset)
    return Page[CanvasSummary](items=items, total=total, limit=limit, offset=offset)


@router.post("", response_model=CanvasResponse, status_code=status.HTTP_201_CREATED)
async def create_canvas(
    body: CanvasCreate,
    response: Response,
    context: AppContext = Depends(require_analyst),
    service: CanvasService = Depends(get_canvas_service),
) -> CanvasResponse:
    created = await service.create(body, context)
    response.headers["Location"] = f"/api/v1/canvases/{created.canvas_id}"
    return created


@router.get("/{canvas_id}", response_model=CanvasResponse)
async def get_canvas(
    canvas_id: str,
    context: AppContext = Depends(get_app_context),
    service: CanvasService = Depends(get_canvas_service),
) -> CanvasResponse:
    return await service.get(canvas_id, context)


@router.put("/{canvas_id}", response_model=CanvasResponse)
async def replace_canvas(
    canvas_id: str,
    body: CanvasUpdate,
    context: AppContext = Depends(require_analyst),
    service: CanvasService = Depends(get_canvas_service),
) -> CanvasResponse:
    return await service.update(canvas_id, body, context)


@router.delete("/{canvas_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_canvas(
    canvas_id: str,
    context: AppContext = Depends(require_analyst),
    service: CanvasService = Depends(get_canvas_service),
) -> Response:
    await service.delete(canvas_id, context)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{canvas_id}/grants", response_model=Page[GrantResponse])
async def list_grants(
    canvas_id: str,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    context: AppContext = Depends(get_app_context),
    service: CanvasService = Depends(get_canvas_service),
) -> Page[GrantResponse]:
    return await service.list_grants(canvas_id, context, limit, offset)


@router.put("/{canvas_id}/grants/{user_id}", response_model=GrantResponse)
async def put_grant(
    canvas_id: str,
    user_id: str,
    body: GrantInput,
    context: AppContext = Depends(get_app_context),
    service: CanvasService = Depends(get_canvas_service),
) -> GrantResponse:
    return await service.put_grant(canvas_id, user_id, body, context)


@router.delete("/{canvas_id}/grants/{user_id}", status_code=204)
async def remove_grant(
    canvas_id: str,
    user_id: str,
    context: AppContext = Depends(get_app_context),
    service: CanvasService = Depends(get_canvas_service),
) -> Response:
    await service.remove_grant(canvas_id, user_id, context)
    return Response(status_code=204)
