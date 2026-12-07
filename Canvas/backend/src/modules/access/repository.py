from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import Base
from src.models.access import AccessAuditModel, IdentityModel, MembershipModel, ServiceModel


class AccessRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def identity(self, user_id: str) -> IdentityModel | None:
        return await self._session.get(IdentityModel, user_id)

    async def service(self, service_id: str) -> ServiceModel | None:
        return await self._session.get(ServiceModel, service_id)

    async def membership(self, service_id: str, user_id: str) -> MembershipModel | None:
        return await self._session.get(MembershipModel, (service_id, user_id))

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
