from datetime import datetime

from src.core.schemas import ApiModel


class SessionState(ApiModel):
    session_id: str
    user_id: str
    expires_at: datetime
    idle_expires_at: datetime


class ServiceSessionState(SessionState):
    service_id: str
    role: str
