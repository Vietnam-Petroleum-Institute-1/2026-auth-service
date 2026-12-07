from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator

from src.core.schemas import ApiModel
from src.modules.access.schemas import safe_launch_url

PortalRole = Literal["member", "admin"]
AccountStatus = Literal["enabled", "disabled"]


class DirectorySummary(ApiModel):
    enabled_accounts: int
    admins: int
    active_sessions: int
    shared_sign_in_apps: int
    last_synced_at: datetime | None


class DirectoryUser(ApiModel):
    user_id: str
    display_name: str
    email: str
    enabled: bool
    source: str
    portal_role: PortalRole
    # Named in PLATFORM_ADMIN_OIDS: always an admin, never changed from the UI.
    is_system_admin: bool
    active_sessions: int
    last_seen_at: datetime | None


class DirectoryUserPage(ApiModel):
    items: list[DirectoryUser]
    total: int
    page: int
    page_size: int


class UserSession(ApiModel):
    session_id: str
    client_label: str
    created_at: datetime
    last_seen_at: datetime
    apps: list[str]


class HistoryEntry(ApiModel):
    action: str
    value: str
    actor_name: str
    at: datetime


class DirectoryUserDetail(DirectoryUser):
    sessions: list[UserSession]
    history: list[HistoryEntry]


class PortalRoleUpdate(ApiModel):
    role: PortalRole


class LinkedService(ApiModel):
    service_id: str
    name: str
    launch_url: str
    enabled: bool
    active_sessions: int


class LinkedServiceList(ApiModel):
    items: list[LinkedService]


class LinkedServiceCreate(ApiModel):
    name: str = Field(min_length=1, max_length=120)
    launch_url: str = Field(max_length=500)

    @field_validator("launch_url")
    @classmethod
    def safe_url(cls, value: str) -> str:
        return safe_launch_url(value)


class LinkedServiceUpdate(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    launch_url: str | None = Field(default=None, max_length=500)
    enabled: bool | None = None

    @field_validator("launch_url")
    @classmethod
    def safe_url(cls, value: str | None) -> str | None:
        return None if value is None else safe_launch_url(value)
