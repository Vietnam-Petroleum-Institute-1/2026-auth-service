from sqlalchemy import func, select, update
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

    async def revoke_all(self, user_id: str, provider: str, now: float) -> int:
        result = await self._session.scalars(
            update(SessionModel)
            .where(
                SessionModel.user_id == user_id,
                SessionModel.auth_provider == provider,
                SessionModel.revoked_at.is_(None),
            )
            .values(revoked_at=now, revocation_reason="logout_all")
            .returning(SessionModel.public_id)
        )
        count = len(list(result))
        self._session.add(
            AccessAuditModel(
                actor_id=user_id, action="session.all_revoked", resource=user_id, value=str(count)
            )
        )
        await self._session.commit()
        return count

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

    async def touch_root(self, model: SessionModel, now: float) -> None:
        if now - model.last_seen_at < 60:
            return
        await self._session.execute(
            update(SessionModel)
            .where(SessionModel.id == model.id, SessionModel.revoked_at.is_(None))
            .values(last_seen_at=now)
        )
        await self._session.commit()

    async def list_for_user(
        self, user_id: str, provider: str, limit: int, offset: int
    ) -> tuple[list[SessionModel], int, dict[str, list[str]]]:
        base = select(SessionModel).where(
            SessionModel.user_id == user_id, SessionModel.auth_provider == provider
        )
        total = await self._session.scalar(select(func.count()).select_from(base.subquery()))
        rows = list(
            await self._session.scalars(
                base.order_by(SessionModel.created_at.desc(), SessionModel.public_id)
                .limit(limit)
                .offset(offset)
            )
        )
        links = await self._session.scalars(
            select(SessionAppModel)
            .where(SessionAppModel.session_id.in_([row.public_id for row in rows]))
            .order_by(SessionAppModel.service_id)
        )
        apps: dict[str, list[str]] = {}
        for link in links:
            apps.setdefault(link.session_id, []).append(link.service_id)
        return rows, int(total or 0), apps
