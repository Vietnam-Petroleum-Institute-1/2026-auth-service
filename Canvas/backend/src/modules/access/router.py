from fastapi import APIRouter, Depends, Path, Query, Response

from src.core.schemas import Page
from src.models.access import IdentityModel
from src.modules.access.dependencies import get_access_service, get_identity, require_origin
from src.modules.access.schemas import (
    MembershipInput,
    MembershipResponse,
    ServiceInput,
    ServiceResponse,
)
from src.modules.access.service import AccessService

router = APIRouter(prefix="/api/v1/access", tags=["service access"])
ServiceId = Path(pattern=r"^[a-z][a-z0-9_-]{0,39}$")


@router.get("/services", response_model=Page[ServiceResponse])
async def services(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: IdentityModel = Depends(get_identity),
    access: AccessService = Depends(get_access_service),
) -> Page[ServiceResponse]:
    items, total = await access.list_services(user.id, limit, offset)
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.put(
    "/services/{service_id}", response_model=ServiceResponse, dependencies=[Depends(require_origin)]
)
async def put_service(
    body: ServiceInput,
    service_id: str = ServiceId,
    user: IdentityModel = Depends(get_identity),
    access: AccessService = Depends(get_access_service),
) -> ServiceResponse:
    return await access.put_service(user.id, service_id, body)


@router.get("/users")
async def users(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: IdentityModel = Depends(get_identity),
    access: AccessService = Depends(get_access_service),
) -> dict[str, object]:
    return await access.list_users(user.id, limit, offset)


@router.get("/services/{service_id}/members", response_model=Page[MembershipResponse])
async def members(
    service_id: str = ServiceId,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: IdentityModel = Depends(get_identity),
    access: AccessService = Depends(get_access_service),
) -> Page[MembershipResponse]:
    return await access.list_members(user.id, service_id, limit, offset)


@router.put(
    "/services/{service_id}/members/{user_id}",
    response_model=MembershipResponse,
    dependencies=[Depends(require_origin)],
)
async def put_member(
    body: MembershipInput,
    user_id: str,
    service_id: str = ServiceId,
    user: IdentityModel = Depends(get_identity),
    access: AccessService = Depends(get_access_service),
) -> MembershipResponse:
    return await access.put_member(user.id, service_id, user_id, body.role)


@router.delete(
    "/services/{service_id}/members/{user_id}",
    status_code=204,
    dependencies=[Depends(require_origin)],
)
async def remove_member(
    user_id: str,
    service_id: str = ServiceId,
    user: IdentityModel = Depends(get_identity),
    access: AccessService = Depends(get_access_service),
) -> Response:
    await access.remove_member(user.id, service_id, user_id)
    return Response(status_code=204)


@router.get("/audit")
async def audit(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: IdentityModel = Depends(get_identity),
    access: AccessService = Depends(get_access_service),
) -> dict[str, object]:
    return await access.list_audit(user.id, limit, offset)
