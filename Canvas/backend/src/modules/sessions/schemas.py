from datetime import datetime

from src.core.schemas import ApiModel


class SessionState(ApiModel):
    session_id: str
    user_id: str
    expires_at: datetime
    idle_expires_at: datetime


class SessionResponse(SessionState):
    created_at: datetime
    last_seen_at: datetime
    client_label: str
    is_current: bool
    active: bool
    revoked_at: datetime | None = None
    revocation_reason: str | None = None
    service_ids: list[str]


class ServiceSessionState(SessionState):
    service_id: str
    role: str
