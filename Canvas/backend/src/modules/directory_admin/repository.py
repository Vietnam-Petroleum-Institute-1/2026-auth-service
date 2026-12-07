from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import ColumnElement, and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.access import (
    AccessAuditModel,
    IdentityModel,
    MembershipModel,
    ServiceModel,
    SessionAppModel,
    SessionModel,
)

ADMIN_ROLE = "service_admin"


@dataclass(frozen=True)
class ActiveWindow:
    """What makes a session count as open: this provider, not revoked, not expired or idle."""

    provider: str
    now: float
    idle_since: float


@dataclass(frozen=True)
class UserFilter:
    query: str
    status: str | None
    portal_role: str | None


@dataclass(frozen=True)
class UserRow:
    identity: IdentityModel
    membership_role: str | None
    active_sessions: int
    last_seen_at: float | None


@dataclass(frozen=True)
class SessionRow:
    session: SessionModel
    apps: list[str]


@dataclass(frozen=True)
class HistoryRow:
    audit: AccessAuditModel
    actor_name: str


def _active(window: ActiveWindow) -> ColumnElement[bool]:
    return and_(
        SessionModel.auth_provider == window.provider,
        SessionModel.revoked_at.is_(None),
        SessionModel.expires_at > window.now,
        SessionModel.last_seen_at > window.idle_since,
    )


def _audit(actor: str, action: str, resource: str, value: str) -> AccessAuditModel:
    # The column default is whole seconds in SQLite; history needs a stable newest-first order.
    return AccessAuditModel(
        actor_id=actor, action=action, resource=resource, value=value, created_at=datetime.now(UTC)
    )


def _like(text: str) -> str:
    escaped = text.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class DirectoryAdminRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def count_enabled(self) -> int:
        return int(
            await self._session.scalar(
                select(func.count()).select_from(IdentityModel).where(IdentityModel.enabled)
            )
            or 0
        )

    async def count_admins(self, portal: str, system_admins: set[str]) -> int:
        is_admin = or_(MembershipModel.role == ADMIN_ROLE, IdentityModel.id.in_(system_admins))
        statement = (
            select(func.count())
            .select_from(IdentityModel)
            .outerjoin(
                MembershipModel,
                and_(
                    MembershipModel.user_id == IdentityModel.id,
                    MembershipModel.service_id == portal,
                ),
            )
            .where(IdentityModel.enabled, is_admin)
        )
        return int(await self._session.scalar(statement) or 0)

    async def count_active_sessions(self, window: ActiveWindow) -> int:
        statement = select(func.count()).select_from(SessionModel).where(_active(window))
        return int(await self._session.scalar(statement) or 0)

    async def count_enabled_services(self, exclude: str) -> int:
        statement = (
            select(func.count())
            .select_from(ServiceModel)
            .where(ServiceModel.enabled, ServiceModel.id != exclude)
        )
        return int(await self._session.scalar(statement) or 0)

    async def last_synced_at(self) -> float | None:
        value = await self._session.scalar(select(func.max(IdentityModel.synced_at)))
        return float(value) if value is not None else None

    async def list_users(
        self,
        portal: str,
        system_admins: set[str],
        window: ActiveWindow,
        filters: UserFilter,
        offset: int,
        limit: int,
    ) -> tuple[list[UserRow], int]:
        activity = (
            select(
                SessionModel.user_id.label("user_id"),
                func.sum(case((_active(window), 1), else_=0)).label("open"),
                func.max(SessionModel.last_seen_at).label("last_seen"),
            )
            .where(SessionModel.auth_provider == window.provider)
            .group_by(SessionModel.user_id)
            .subquery()
        )
        membership = and_(
            MembershipModel.user_id == IdentityModel.id, MembershipModel.service_id == portal
        )
        is_admin = or_(MembershipModel.role == ADMIN_ROLE, IdentityModel.id.in_(system_admins))
        conditions: list[ColumnElement[bool]] = []
        if filters.query:
            pattern = _like(filters.query)
            conditions.append(
                or_(
                    func.lower(IdentityModel.display_name).like(pattern, escape="\\"),
                    func.lower(IdentityModel.email).like(pattern, escape="\\"),
                )
            )
        if filters.status is not None:
            conditions.append(IdentityModel.enabled.is_(filters.status == "enabled"))
        if filters.portal_role == "admin":
            conditions.append(is_admin)
        elif filters.portal_role == "member":
            conditions.append(~is_admin)

        base = (
            select(IdentityModel)
            .outerjoin(MembershipModel, membership)
            .outerjoin(activity, activity.c.user_id == IdentityModel.id)
            .where(*conditions)
        )
        total = int(
            await self._session.scalar(select(func.count()).select_from(base.subquery())) or 0
        )
        rows = await self._session.execute(
            base.add_columns(MembershipModel.role, activity.c.open, activity.c.last_seen)
            .order_by(IdentityModel.enabled.desc(), IdentityModel.display_name, IdentityModel.id)
            .offset(offset)
            .limit(limit)
        )
        return [
            UserRow(identity, role, int(open_count or 0), last_seen)
            for identity, role, open_count, last_seen in rows.all()
        ], total

    async def user(self, portal: str, user_id: str, window: ActiveWindow) -> UserRow | None:
        identity = await self._session.get(IdentityModel, user_id)
        if identity is None:
            return None
        member = await self._session.get(MembershipModel, (portal, user_id))
        open_count = await self._session.scalar(
            select(func.count())
            .select_from(SessionModel)
            .where(SessionModel.user_id == user_id, _active(window))
        )
        last_seen = await self._session.scalar(
            select(func.max(SessionModel.last_seen_at)).where(
                SessionModel.user_id == user_id, SessionModel.auth_provider == window.provider
            )
        )
        return UserRow(identity, member.role if member else None, int(open_count or 0), last_seen)

    async def open_sessions(self, user_id: str, window: ActiveWindow) -> list[SessionRow]:
        sessions = list(
            await self._session.scalars(
                select(SessionModel)
                .where(SessionModel.user_id == user_id, _active(window))
                .order_by(SessionModel.last_seen_at.desc())
            )
        )
        if not sessions:
            return []
        links = await self._session.execute(
            select(SessionAppModel.session_id, func.coalesce(ServiceModel.name, ""))
            .outerjoin(ServiceModel, ServiceModel.id == SessionAppModel.service_id)
            .where(SessionAppModel.session_id.in_([s.public_id for s in sessions]))
            .order_by(SessionAppModel.first_seen_at)
        )
        apps: dict[str, list[str]] = {}
        for session_id, name in links.all():
            if name:
                apps.setdefault(session_id, []).append(name)
        return [SessionRow(s, apps.get(s.public_id, [])) for s in sessions]

    async def history(self, user_id: str, limit: int) -> list[HistoryRow]:
        rows = await self._session.execute(
            select(AccessAuditModel, func.coalesce(IdentityModel.display_name, ""))
            .outerjoin(IdentityModel, IdentityModel.id == AccessAuditModel.actor_id)
            .where(AccessAuditModel.resource == user_id)
            .order_by(AccessAuditModel.created_at.desc())
            .limit(limit)
        )
        return [HistoryRow(audit, name) for audit, name in rows.all()]

    async def set_role(self, portal: str, user_id: str, role: str, actor: str, value: str) -> None:
        member = await self._session.get(MembershipModel, (portal, user_id))
        if member is None:
            self._session.add(MembershipModel(service_id=portal, user_id=user_id, role=role))
        else:
            member.role = role
        self._session.add(_audit(actor, "portal_role.changed", user_id, value))
        await self._session.commit()

    async def open_session_ids(self, user_id: str, window: ActiveWindow) -> list[str]:
        return list(
            await self._session.scalars(
                select(SessionModel.public_id).where(
                    SessionModel.user_id == user_id, _active(window)
                )
            )
        )

    async def record(self, actor: str, action: str, resource: str, value: str) -> None:
        self._session.add(_audit(actor, action, resource, value))
        await self._session.commit()

    async def services(self, window: ActiveWindow) -> list[tuple[ServiceModel, int]]:
        usage = (
            select(SessionAppModel.service_id, func.count().label("open"))
            .join(SessionModel, SessionModel.public_id == SessionAppModel.session_id)
            .where(_active(window))
            .group_by(SessionAppModel.service_id)
            .subquery()
        )
        rows = await self._session.execute(
            select(ServiceModel, usage.c.open)
            .outerjoin(usage, usage.c.service_id == ServiceModel.id)
            .order_by(ServiceModel.name)
        )
        return [(service, int(open_count or 0)) for service, open_count in rows.all()]

    async def service(self, service_id: str) -> ServiceModel | None:
        return await self._session.get(ServiceModel, service_id)

    async def save_service(self, model: ServiceModel, actor: str, action: str) -> None:
        self._session.add(model)
        self._session.add(_audit(actor, action, model.id, str(model.enabled)))
        await self._session.commit()
