from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.access import AccessAuditModel, SessionAppModel, SessionModel


class SessionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, session_hash: str) -> SessionModel | None:
        model: SessionModel | None = await self._session.get(SessionModel, session_hash)
        return model

    async def get_public(self, public_id: str, user_id: str, provider: str) -> SessionModel | None:
        model: SessionModel | None = await self._session.scalar(
            select(SessionModel).where(
                SessionModel.public_id == public_id,
                SessionModel.user_id == user_id,
                SessionModel.auth_provider == provider,
            )
        )
        return model

    async def create(self, model: SessionModel) -> None:
        self._session.add(model)
        self._session.add(
            AccessAuditModel(
                actor_id=model.user_id,
                action="session.created",
                resource=model.public_id,
                value=model.client_label,
            )
        )
        await self._session.commit()

    async def revoke(self, session_hash: str, actor: str, now: float, reason: str) -> bool:
        model = await self.get(session_hash)
        if model is None:
            return False
        result = await self._session.scalars(
            update(SessionModel)
            .where(SessionModel.id == session_hash, SessionModel.revoked_at.is_(None))
            .values(revoked_at=now, revocation_reason=reason)
            .returning(SessionModel.public_id)
        )
        changed = list(result)
        if changed:
            self._session.add(
                AccessAuditModel(
                    actor_id=actor, action="session.revoked", resource=model.public_id, value=reason
                )
            )
        await self._session.commit()
        return bool(changed)

    async def touch_service(self, model: SessionModel, service_id: str, now: float) -> None:
        from sqlalchemy.dialects.sqlite import insert

        link = await self._session.get(SessionAppModel, (model.public_id, service_id))
        if link is not None and now - link.last_seen_at < 60:
            return
        # SQLite's upsert avoids duplicate links when two app requests arrive together.
        statement = (
            insert(SessionAppModel)
            .values(
                session_id=model.public_id,
                service_id=service_id,
                first_seen_at=now,
                last_seen_at=now,
            )
            .on_conflict_do_update(
                index_elements=[SessionAppModel.session_id, SessionAppModel.service_id],
                set_={"last_seen_at": now},
            )
        )
        await self._session.execute(statement)
        # Never overwrite revocation fields when recording activity in a racing request.
        await self._session.execute(
            update(SessionModel)
            .where(SessionModel.id == model.id, SessionModel.revoked_at.is_(None))
            .values(last_seen_at=now)
        )
        await self._session.commit()
