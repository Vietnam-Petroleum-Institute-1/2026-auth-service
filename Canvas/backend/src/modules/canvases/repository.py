from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.access import DocumentGrantModel
from src.models.canvas_document import CanvasDocumentModel


class CanvasRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, model: CanvasDocumentModel) -> CanvasDocumentModel:
        self._session.add(model)
        await self._session.commit()
        await self._session.refresh(model)
        return model

    async def get(self, canvas_id: str, app_id: str) -> CanvasDocumentModel | None:
        model: CanvasDocumentModel | None = await self._session.scalar(
            select(CanvasDocumentModel).where(
                CanvasDocumentModel.id == canvas_id, CanvasDocumentModel.app_id == app_id
            )
        )
        return model

    async def list_for_app(
        self, app_id: str, limit: int, offset: int, user_id: str, is_admin: bool = False
    ) -> tuple[list[CanvasDocumentModel], int]:
        base = select(CanvasDocumentModel).where(CanvasDocumentModel.app_id == app_id)
        if not is_admin:
            shared = select(DocumentGrantModel.canvas_id).where(
                DocumentGrantModel.user_id == user_id
            )
            base = base.where(
                (CanvasDocumentModel.owner_id == user_id) | CanvasDocumentModel.id.in_(shared)
            )
        total = await self._session.scalar(select(func.count()).select_from(base.subquery()))
        rows = await self._session.scalars(
            base.order_by(CanvasDocumentModel.updated_at.desc()).limit(limit).offset(offset)
        )
        return list(rows), int(total or 0)

    async def update(
        self, model: CanvasDocumentModel, values: dict[str, Any]
    ) -> CanvasDocumentModel:
        for key, value in values.items():
            setattr(model, key, value)
        await self._session.commit()
        await self._session.refresh(model)
        return model

    async def delete(self, model: CanvasDocumentModel) -> None:
        from sqlalchemy import delete

        await self._session.execute(
            delete(DocumentGrantModel).where(DocumentGrantModel.canvas_id == model.id)
        )
        await self._session.delete(model)
        await self._session.commit()
