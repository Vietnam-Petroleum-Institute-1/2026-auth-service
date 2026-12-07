from typing import Annotated

from fastapi import APIRouter, Query, Response

from src.modules.directory_admin.dependencies import DirectoryAdmin, PortalAdmin
from src.modules.directory_admin.repository import UserFilter
from src.modules.directory_admin.schemas import (
    AccountStatus,
    DirectorySummary,
    DirectoryUserDetail,
    DirectoryUserPage,
    LinkedService,
    LinkedServiceCreate,
    LinkedServiceList,
    LinkedServiceUpdate,
    PortalRole,
    PortalRoleUpdate,
)

router = APIRouter(prefix="/api/v1", tags=["directory admin"])

UserId = Annotated[str, Query(min_length=1, max_length=60)]


@router.get("/directory/summary", response_model=DirectorySummary)
async def summary(_: PortalAdmin, service: DirectoryAdmin) -> DirectorySummary:
    return await service.summary()


@router.get("/directory/users", response_model=DirectoryUserPage)
async def list_users(
    _: PortalAdmin,
    service: DirectoryAdmin,
    query: Annotated[str, Query(max_length=100)] = "",
    status: AccountStatus | None = None,
    portal_role: Annotated[PortalRole | None, Query(alias="portalRole")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=100)] = 20,
) -> DirectoryUserPage:
    return await service.users(UserFilter(query.strip(), status, portal_role), page, page_size)


@router.get("/directory/users/{user_id}", response_model=DirectoryUserDetail)
async def get_user(user_id: str, _: PortalAdmin, service: DirectoryAdmin) -> DirectoryUserDetail:
    return await service.user(user_id)


@router.put("/directory/users/{user_id}/portal-role", response_model=DirectoryUserDetail)
async def set_portal_role(
    user_id: str, body: PortalRoleUpdate, actor: PortalAdmin, service: DirectoryAdmin
) -> DirectoryUserDetail:
    await service.set_portal_role(actor, user_id, body.role)
    return await service.user(user_id)


@router.delete("/directory/users/{user_id}/sessions/{session_id}", status_code=204)
async def end_session(
    user_id: str, session_id: str, actor: PortalAdmin, service: DirectoryAdmin
) -> Response:
    await service.end_session(actor, user_id, session_id)
    return Response(status_code=204)


@router.delete("/directory/users/{user_id}/sessions", status_code=204)
async def end_all_sessions(user_id: str, actor: PortalAdmin, service: DirectoryAdmin) -> Response:
    await service.end_all_sessions(actor, user_id)
    return Response(status_code=204)


@router.get("/linked-services", response_model=LinkedServiceList)
async def linked_services(_: PortalAdmin, service: DirectoryAdmin) -> LinkedServiceList:
    return await service.linked_services()


@router.post("/linked-services", response_model=LinkedService, status_code=201)
async def add_linked_service(
    body: LinkedServiceCreate, actor: PortalAdmin, service: DirectoryAdmin, response: Response
) -> LinkedService:
    created = await service.add_linked_service(actor, body)
    response.headers["Location"] = f"/api/v1/linked-services/{created.service_id}"
    return created


@router.patch("/linked-services/{service_id}", response_model=LinkedService)
async def update_linked_service(
    service_id: str, body: LinkedServiceUpdate, actor: PortalAdmin, service: DirectoryAdmin
) -> LinkedService:
    return await service.update_linked_service(actor, service_id, body)
