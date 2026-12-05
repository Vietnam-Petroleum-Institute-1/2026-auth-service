from pydantic import Field

from src.core.schemas import ApiModel
from src.modules.apps.schemas import AppContext, Role


class ContextTokenRequest(ApiModel):
    app_id: str = Field(min_length=1, max_length=40, pattern=r"^[a-z][a-z0-9_-]*$")
    user_id: str = Field(min_length=1, max_length=60, pattern=r"^[a-z][a-z0-9._-]*$")


class ContextTokenResponse(ApiModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    context: AppContext
    mock_identity: bool = True


class MockUserResponse(ApiModel):
    user_id: str
    display_name: str
    role: Role
    app_ids: list[str]
