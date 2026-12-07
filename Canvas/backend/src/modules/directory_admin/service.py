import secrets
import time
from datetime import UTC, datetime

from src.core.config import get_settings
from src.core.exceptions import ConflictError, NotFoundError
from src.models.access import ServiceModel
from src.modules.access.service import AccessService
from src.modules.directory_admin.repository import (
    ADMIN_ROLE,
    ActiveWindow,
    DirectoryAdminRepository,
    UserFilter,
    UserRow,
)
from src.modules.directory_admin.schemas import (
    DirectorySummary,
    DirectoryUser,
    DirectoryUserDetail,
    DirectoryUserPage,
    HistoryEntry,
    LinkedService,
    LinkedServiceCreate,
    LinkedServiceList,
    LinkedServiceUpdate,
    PortalRole,
    UserSession,
)
from src.modules.sessions.service import SessionService, session_provider_key

HISTORY_LIMIT = 20
# Everyone signed in may enter a linked app; the app itself decides what they may do.
LINKED_APP_ROLE = "viewer"


def _when(value: float | None) -> datetime | None:
    return datetime.fromtimestamp(value, UTC) if value is not None else None


def _utc(value: datetime) -> datetime:
    # SQLite hands back the audit timestamp without its zone; it was written in UTC.
    return value if value.tzinfo else value.replace(tzinfo=UTC)


class DirectoryAdminService:
    """Accounts, portal roles, sessions and shared sign-in, as the portal's admins see them."""

    def __init__(
        self,
        repository: DirectoryAdminRepository,
        access: AccessService,
        sessions: SessionService,
    ) -> None:
        self._repository = repository
        self._access = access
        self._sessions = sessions

    @property
    def _portal(self) -> str:
        return get_settings().portal_service_id

    def _window(self) -> ActiveWindow:
        now = time.time()
        idle = get_settings().session_idle_minutes * 60
        return ActiveWindow(session_provider_key(), now, now - idle)

    def _user(self, row: UserRow) -> DirectoryUser:
        is_system_admin = self._access.is_platform_admin(row.identity.id)
        is_admin = is_system_admin or row.membership_role == ADMIN_ROLE
        return DirectoryUser(
            user_id=row.identity.id,
            display_name=row.identity.display_name,
            email=row.identity.email,
            enabled=row.identity.enabled,
            source=row.identity.source,
            portal_role="admin" if is_admin else "member",
            is_system_admin=is_system_admin,
            active_sessions=row.active_sessions,
            last_seen_at=_when(row.last_seen_at),
        )

    async def summary(self) -> DirectorySummary:
        window = self._window()
        return DirectorySummary(
            enabled_accounts=await self._repository.count_enabled(),
            admins=await self._repository.count_admins(
                self._portal, self._access.platform_admin_ids()
            ),
            active_sessions=await self._repository.count_active_sessions(window),
            shared_sign_in_apps=await self._repository.count_enabled_services(self._portal),
            last_synced_at=_when(await self._repository.last_synced_at()),
        )

    async def users(self, filters: UserFilter, page: int, page_size: int) -> DirectoryUserPage:
        rows, total = await self._repository.list_users(
            self._portal,
            self._access.platform_admin_ids(),
            self._window(),
            filters,
            (page - 1) * page_size,
            page_size,
        )
        return DirectoryUserPage(
            items=[self._user(row) for row in rows], total=total, page=page, page_size=page_size
        )

    async def user(self, user_id: str) -> DirectoryUserDetail:
        window = self._window()
        row = await self._repository.user(self._portal, user_id, window)
        if row is None:
            raise NotFoundError("Account not found.", "USER_NOT_FOUND")
        sessions = await self._repository.open_sessions(user_id, window)
        history = await self._repository.history(user_id, HISTORY_LIMIT)
        return DirectoryUserDetail(
            **self._user(row).model_dump(),
            sessions=[
                UserSession(
                    session_id=item.session.public_id,
                    client_label=item.session.client_label,
                    created_at=datetime.fromtimestamp(item.session.created_at, UTC),
                    last_seen_at=datetime.fromtimestamp(item.session.last_seen_at, UTC),
                    apps=item.apps,
                )
                for item in sessions
            ],
            history=[
                HistoryEntry(
                    action=item.audit.action,
                    value=item.audit.value,
                    actor_name=item.actor_name,
                    at=_utc(item.audit.created_at),
                )
                for item in history
            ],
        )

    async def set_portal_role(self, actor: str, user_id: str, role: PortalRole) -> None:
        current = await self.user(user_id)
        if current.is_system_admin:
            raise ConflictError("A system admin keeps the admin role.", "SYSTEM_ADMIN")
        if actor == user_id:
            raise ConflictError("Admins cannot change their own role.", "SELF_ROLE_CHANGE")
        if current.portal_role == role:
            return
        if role == "member" and await self._admin_count() <= 1:
            raise ConflictError("The last admin cannot be removed.", "LAST_ADMIN")
        await self._repository.set_role(
            self._portal, user_id, ADMIN_ROLE if role == "admin" else "viewer", actor, role
        )

    async def _admin_count(self) -> int:
        return await self._repository.count_admins(self._portal, self._access.platform_admin_ids())

    async def end_session(self, actor: str, user_id: str, session_id: str) -> None:
        sessions = await self._repository.open_sessions(user_id, self._window())
        match = next((s for s in sessions if s.session.public_id == session_id), None)
        if match is None:
            raise NotFoundError("Session not found.", "SESSION_NOT_FOUND")
        await self._sessions.revoke(user_id, session_id, actor, "admin_revoked")
        await self._repository.record(actor, "session.ended", user_id, match.session.client_label)

    async def end_all_sessions(self, actor: str, user_id: str) -> None:
        if await self._repository.user(self._portal, user_id, self._window()) is None:
            raise NotFoundError("Account not found.", "USER_NOT_FOUND")
        session_ids = await self._repository.open_session_ids(user_id, self._window())
        for session_id in session_ids:
            await self._sessions.revoke(user_id, session_id, actor, "admin_revoked")
        if session_ids:
            await self._repository.record(actor, "sessions.ended", user_id, str(len(session_ids)))

    async def linked_services(self) -> LinkedServiceList:
        rows = await self._repository.services(self._window())
        return LinkedServiceList(items=[self._service(model, count) for model, count in rows])

    async def add_linked_service(self, actor: str, body: LinkedServiceCreate) -> LinkedService:
        service_id = await self._new_service_id()
        model = ServiceModel(
            id=service_id,
            name=body.name,
            launch_url=body.launch_url,
            enabled=True,
            default_role=LINKED_APP_ROLE,
        )
        await self._repository.save_service(model, actor, "service.created")
        return self._service(model, 0)

    async def update_linked_service(
        self, actor: str, service_id: str, body: LinkedServiceUpdate
    ) -> LinkedService:
        model = await self._repository.service(service_id)
        if model is None:
            raise NotFoundError("Linked app not found.", "SERVICE_NOT_FOUND")
        if body.enabled is False and service_id == self._portal:
            raise ConflictError("The portal's own sign-in cannot be turned off.", "PORTAL_SERVICE")
        if body.name is not None:
            model.name = body.name
        if body.launch_url is not None:
            model.launch_url = body.launch_url
        if body.enabled is not None:
            model.enabled = body.enabled
        await self._repository.save_service(model, actor, "service.updated")
        return self._service(model, 0)

    async def _new_service_id(self) -> str:
        # Ids are never shown or typed; they only need to be unique and fit the launch URL.
        while True:
            candidate = f"app-{secrets.token_hex(4)}"
            if await self._repository.service(candidate) is None:
                return candidate

    @staticmethod
    def _service(model: ServiceModel, active_sessions: int) -> LinkedService:
        return LinkedService(
            service_id=model.id,
            name=model.name,
            launch_url=model.launch_url,
            enabled=model.enabled,
            active_sessions=active_sessions,
        )
