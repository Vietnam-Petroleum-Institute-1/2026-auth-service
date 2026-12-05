from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import Base
from src.models.access import (
    AccessAuditModel,
    DocumentGrantModel,
    IdentityModel,
    MembershipModel,
    ServiceModel,
)


class AccessRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def identity(self, user_id: str) -> IdentityModel | None:
        return await self._session.get(IdentityModel, user_id)

    async def service(self, service_id: str) -> ServiceModel | None:
        return await self._session.get(ServiceModel, service_id)

    async def membership(self, service_id: str, user_id: str) -> MembershipModel | None:
        return await self._session.get(MembershipModel, (service_id, user_id))

    async def grant(self, canvas_id: str, user_id: str) -> DocumentGrantModel | None:
        return await self._session.get(DocumentGrantModel, (canvas_id, user_id))

    async def save(
        self,
        model: Base,
        actor: str | None = None,
        action: str = "",
        resource: str = "",
        value: str = "",
    ) -> None:
        self._session.add(model)
        if actor:
            self._session.add(
                AccessAuditModel(actor_id=actor, action=action, resource=resource, value=value)
            )
        await self._session.commit()

    async def remove(self, model: Base, actor: str, action: str, resource: str) -> None:
        await self._session.delete(model)
        self._session.add(
            AccessAuditModel(actor_id=actor, action=action, resource=resource, value="revoked")
        )
        await self._session.commit()

    async def users(self, limit: int, offset: int) -> tuple[list[IdentityModel], int]:
        total = await self._session.scalar(select(func.count()).select_from(IdentityModel))
        rows = await self._session.scalars(
            select(IdentityModel).order_by(IdentityModel.display_name).limit(limit).offset(offset)
        )
        return list(rows), int(total or 0)

    async def services(
        self, user_id: str, admin: bool, limit: int, offset: int
    ) -> tuple[list[ServiceModel], int]:
        base = select(ServiceModel)
        if not admin:
            base = base.join(MembershipModel, MembershipModel.service_id == ServiceModel.id).where(
                MembershipModel.user_id == user_id, ServiceModel.enabled.is_(True)
            )
        total = await self._session.scalar(select(func.count()).select_from(base.subquery()))
        rows = await self._session.scalars(
            base.order_by(ServiceModel.name).limit(limit).offset(offset)
        )
        return list(rows), int(total or 0)

    async def has_admin_membership(self, user_id: str) -> bool:
        return bool(
            await self._session.scalar(
                select(MembershipModel.service_id)
                .where(MembershipModel.user_id == user_id, MembershipModel.role == "service_admin")
                .limit(1)
            )
        )

    async def members(
        self, service_id: str, limit: int, offset: int
    ) -> tuple[list[MembershipModel], int]:
        base = select(MembershipModel).where(MembershipModel.service_id == service_id)
        total = await self._session.scalar(select(func.count()).select_from(base.subquery()))
        rows = await self._session.scalars(
            base.order_by(MembershipModel.user_id).limit(limit).offset(offset)
        )
        return list(rows), int(total or 0)

    async def grants(
        self, canvas_id: str, limit: int, offset: int
    ) -> tuple[list[DocumentGrantModel], int]:
        base = select(DocumentGrantModel).where(DocumentGrantModel.canvas_id == canvas_id)
        total = await self._session.scalar(select(func.count()).select_from(base.subquery()))
        rows = await self._session.scalars(
            base.order_by(DocumentGrantModel.user_id).limit(limit).offset(offset)
        )
        return list(rows), int(total or 0)

    async def revoke_member_grants(self, service_id: str, user_id: str) -> None:
        from src.models.canvas_document import CanvasDocumentModel

        await self._session.execute(
            delete(DocumentGrantModel).where(
                DocumentGrantModel.user_id == user_id,
                DocumentGrantModel.canvas_id.in_(
                    select(CanvasDocumentModel.id).where(CanvasDocumentModel.app_id == service_id)
                ),
            )
        )

    async def audit(self, limit: int, offset: int) -> tuple[list[AccessAuditModel], int]:
        total = await self._session.scalar(select(func.count()).select_from(AccessAuditModel))
        rows = await self._session.scalars(
            select(AccessAuditModel)
            .order_by(AccessAuditModel.created_at.desc(), AccessAuditModel.id)
            .limit(limit)
            .offset(offset)
        )
        return list(rows), int(total or 0)
