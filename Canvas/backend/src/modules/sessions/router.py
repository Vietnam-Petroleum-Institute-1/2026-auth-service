from fastapi import APIRouter, Depends, Query, Request, Response

from src.core.schemas import Page
from src.models.access import IdentityModel
from src.modules.access.dependencies import get_identity, require_origin
from src.modules.sessions.dependencies import get_session_service
from src.modules.sessions.schemas import SessionResponse, SessionState
from src.modules.sessions.service import SessionService

router = APIRouter(prefix="/api/v1/auth", tags=["shared sessions"])


@router.get("/session-state", response_model=SessionState)
async def session_state(
    request: Request,
    user: IdentityModel = Depends(get_identity),
    sessions: SessionService = Depends(get_session_service),
) -> SessionState:
    return await sessions.state(request.cookies.get("canvas_session", ""))


@router.get("/sessions", response_model=Page[SessionResponse])
async def list_sessions(
    request: Request,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: IdentityModel = Depends(get_identity),
    sessions: SessionService = Depends(get_session_service),
) -> Page[SessionResponse]:
    return await sessions.list_sessions(
        user.id, request.cookies.get("canvas_session", ""), limit, offset
    )


@router.delete("/sessions/{public_id}", status_code=204, dependencies=[Depends(require_origin)])
async def revoke_session(
    public_id: str,
    user: IdentityModel = Depends(get_identity),
    sessions: SessionService = Depends(get_session_service),
) -> Response:
    await sessions.revoke(user.id, public_id)
    return Response(status_code=204)


@router.post("/logout-all", status_code=204, dependencies=[Depends(require_origin)])
async def logout_all(
    user: IdentityModel = Depends(get_identity),
    sessions: SessionService = Depends(get_session_service),
) -> Response:
    await sessions.revoke_all(user.id)
    response = Response(status_code=204)
    response.delete_cookie("canvas_session", path="/api/v1")
    return response
