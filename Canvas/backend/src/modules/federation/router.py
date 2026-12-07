from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import RedirectResponse

from src.modules.federation.dependencies import get_federation_service
from src.modules.federation.schemas import CodeExchange, CodeExchangeResponse, LinkedIdentity
from src.modules.federation.service import FederationService

router = APIRouter(prefix="/api/v1/auth", tags=["linked apps"])


@router.get("/launch/{service_id}")
async def launch(
    service_id: str,
    request: Request,
    challenge: str = Query(pattern=r"^[A-Za-z0-9_-]{43}$"),
    state: str = Query(min_length=20, max_length=128, pattern=r"^[A-Za-z0-9_-]+$"),
    federation: FederationService = Depends(get_federation_service),
) -> RedirectResponse:
    return RedirectResponse(
        await federation.launch(
            service_id, challenge, state, request.cookies.get("canvas_session", "")
        ),
        status_code=303,
    )


@router.post("/launch-code-exchanges", response_model=CodeExchangeResponse)
async def exchange(
    body: CodeExchange, federation: FederationService = Depends(get_federation_service)
) -> CodeExchangeResponse:
    return await federation.exchange(body)


@router.get("/linked-sessions/{service_id}", response_model=LinkedIdentity)
async def verify(
    service_id: str,
    authorization: str = Header(default=""),
    activity: bool = Query(default=True),
    federation: FederationService = Depends(get_federation_service),
) -> LinkedIdentity:
    return await federation.verify(service_id, authorization, activity)


@router.post("/linked-sessions/{service_id}/logout", status_code=204)
async def logout(
    service_id: str,
    authorization: str = Header(default=""),
    federation: FederationService = Depends(get_federation_service),
) -> Response:
    await federation.logout(service_id, authorization)
    return Response(status_code=204)
