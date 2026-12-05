from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.access import IdentityModel


class DirectoryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def identities(self, ids: list[str]) -> dict[str, IdentityModel]:
        rows = await self._session.scalars(select(IdentityModel).where(IdentityModel.id.in_(ids)))
        return {row.id: row for row in rows}

    async def enabled_directory_identities(self) -> list[IdentityModel]:
        rows = await self._session.scalars(
            select(IdentityModel).where(IdentityModel.source == "hrm", IdentityModel.enabled)
        )
        return list(rows)

    def add(self, identity: IdentityModel) -> None:
        self._session.add(identity)

    async def commit(self) -> None:
        await self._session.commit()
