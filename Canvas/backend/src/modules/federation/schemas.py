from pydantic import Field

from src.core.schemas import ApiModel
from src.modules.sessions.schemas import ServiceSessionState


class CodeExchange(ApiModel):
    code: str = Field(min_length=40, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")
    verifier: str = Field(min_length=43, max_length=128, pattern=r"^[A-Za-z0-9._~-]+$")
    service_id: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,39}$")


class LinkedIdentity(ServiceSessionState):
    tenant_id: str | None = None
    auth_mode: str
    display_name: str = ""
    email: str = ""
    platform_admin: bool = False


class CodeExchangeResponse(ApiModel):
    app_session: str
    identity: LinkedIdentity
