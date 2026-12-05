from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse

from src.core.config import get_settings
from src.models.access import IdentityModel
from src.modules.access.dependencies import get_access_service, get_identity, require_origin
from src.modules.access.schemas import AuthConfig, ContextRequest, DemoLogin, IdentityResponse
from src.modules.access.service import AccessService
from src.modules.auth.service import MicrosoftAuthService, session_response
from src.modules.context.schemas import ContextTokenResponse

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])


@router.get("/config", response_model=AuthConfig)
async def config(response: Response) -> AuthConfig:
    response.headers["Cache-Control"] = "no-store"
    return AuthConfig(mode=get_settings().auth_mode, login_url="/api/v1/auth/login")


@router.get("/login")
async def login(
    return_to: str = "", access: AccessService = Depends(get_access_service)
) -> RedirectResponse:
    return MicrosoftAuthService(access).login(return_to)


@router.get("/callback")
async def callback(
    request: Request,
    code: str = "",
    state: str = "",
    error: str = "",
    access: AccessService = Depends(get_access_service),
) -> RedirectResponse:
    return await MicrosoftAuthService(access).callback(
        code,
        state,
        request.cookies.get("canvas_oauth", ""),
        error,
        request.cookies.get("canvas_session", ""),
        request.headers.get("user-agent", ""),
    )


@router.post("/demo-session", dependencies=[Depends(require_origin)])
async def demo_session(
    body: DemoLogin, request: Request, access: AccessService = Depends(get_access_service)
) -> Response:
    raw = await access.demo_login(body.user_id, request.headers.get("user-agent", ""))
    await access.logout(request.cookies.get("canvas_session", ""))
    response = session_response(raw)
    response.status_code = 204
    del response.headers["location"]
    return response


@router.get("/me", response_model=IdentityResponse)
async def me(
    response: Response,
    user: IdentityModel = Depends(get_identity),
    access: AccessService = Depends(get_access_service),
) -> IdentityResponse:
    response.headers["Cache-Control"] = "no-store"
    return access.describe(user)


@router.post("/logout", status_code=204, dependencies=[Depends(require_origin)])
async def logout(request: Request, access: AccessService = Depends(get_access_service)) -> Response:
    await access.logout(request.cookies.get("canvas_session", ""))
    response = Response(status_code=204)
    response.delete_cookie("canvas_session", path="/api/v1")
    response.headers["Cache-Control"] = "no-store"
    return response


@router.post(
    "/context-tokens",
    response_model=ContextTokenResponse,
    status_code=201,
    dependencies=[Depends(require_origin)],
)
async def context_token(
    body: ContextRequest,
    request: Request,
    response: Response,
    user: IdentityModel = Depends(get_identity),
    access: AccessService = Depends(get_access_service),
) -> ContextTokenResponse:
    response.headers["Cache-Control"] = "no-store"
    return await access.context_token(user, body.app_id, request.cookies.get("canvas_session", ""))
