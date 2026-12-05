from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.federation import LinkedSessionModel, LoginCodeModel


class FederationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_code(self, model: LoginCodeModel) -> None:
        self._session.add(model)
        await self._session.commit()

    async def consume(
        self, code_hash: str, service_id: str, challenge: str, now: float
    ) -> LoginCodeModel | None:
        result = await self._session.execute(
            delete(LoginCodeModel)
            .where(
                LoginCodeModel.id == code_hash,
                LoginCodeModel.service_id == service_id,
                LoginCodeModel.challenge == challenge,
                LoginCodeModel.expires_at > now,
            )
            .returning(LoginCodeModel)
        )
        model: LoginCodeModel | None = result.scalar_one_or_none()
        await self._session.commit()
        return model

    async def create_link(self, model: LinkedSessionModel) -> None:
        self._session.add(model)
        await self._session.commit()

    async def get_link(self, proof_hash: str) -> LinkedSessionModel | None:
        model: LinkedSessionModel | None = await self._session.get(LinkedSessionModel, proof_hash)
        return model
