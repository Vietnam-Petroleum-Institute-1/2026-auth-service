from fastapi import APIRouter, Depends, status

from src.modules.context.dependencies import get_context_service
from src.modules.context.schemas import (
    ContextTokenRequest,
    ContextTokenResponse,
    MockUserResponse,
)
from src.modules.context.service import ContextTokenService

router = APIRouter(prefix="/api/v1", tags=["context"])


@router.post(
    "/context-tokens", response_model=ContextTokenResponse, status_code=status.HTTP_201_CREATED
)
async def create_context_token(
    body: ContextTokenRequest,
    service: ContextTokenService = Depends(get_context_service),
) -> ContextTokenResponse:
    return service.issue(body.app_id, body.user_id)


@router.get("/mock-users", response_model=list[MockUserResponse])
async def list_mock_users(
    service: ContextTokenService = Depends(get_context_service),
) -> list[MockUserResponse]:
    return service.list_mock_users()
