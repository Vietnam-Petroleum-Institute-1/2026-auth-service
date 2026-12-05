import time

from src.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from src.core.logging import logger
from src.core.schemas import Page
from src.models.canvas_document import CanvasDocumentModel
from src.modules.access.schemas import GrantInput, GrantResponse
from src.modules.access.service import AccessService
from src.modules.apps.schemas import AppContext
from src.modules.canvases.repository import CanvasRepository
from src.modules.canvases.schemas import (
    CanvasCreate,
    CanvasDocument,
    CanvasResponse,
    CanvasSummary,
    CanvasUpdate,
)


class CanvasService:
    def __init__(self, repository: CanvasRepository, access: AccessService) -> None:
        self._repository = repository
        self._access = access

    async def create(self, body: CanvasCreate, context: AppContext) -> CanvasResponse:
        self._check_widgets_belong_to_app(body.document, context)
        started = time.perf_counter()
        model = await self._repository.create(
            CanvasDocumentModel(
                app_id=context.app_id,
                title=body.title,
                owner_id=context.user_id,
                schema_version=body.document.schema_version,
                version=1,
                widget_count=len(body.document.widgets),
                document=body.document.model_dump(mode="json", by_alias=True),
            )
        )
        self._log("created", model, started)
        return await self._response(model, context)

    async def list(
        self, context: AppContext, limit: int, offset: int
    ) -> tuple[list[CanvasSummary], int]:
        member = await self._access.repository.membership(context.app_id, context.user_id)
        rows, total = await self._repository.list_for_app(
            context.app_id,
            limit,
            offset,
            context.user_id,
            bool(member and member.role == "service_admin"),
        )
        return [self._summary(r) for r in rows], total

    async def get(self, canvas_id: str, context: AppContext) -> CanvasResponse:
        return await self._response(await self._require(canvas_id, context), context)

    async def update(
        self, canvas_id: str, body: CanvasUpdate, context: AppContext
    ) -> CanvasResponse:
        self._check_widgets_belong_to_app(body.document, context)
        model = await self._require(canvas_id, context, "write")
        if body.version != model.version:
            raise ConflictError(
                "This canvas was changed elsewhere. Reload it before saving.",
                "VERSION_CONFLICT",
                {"currentVersion": model.version},
            )
        started = time.perf_counter()
        model = await self._repository.update(
            model,
            {
                "title": body.title,
                "document": body.document.model_dump(mode="json", by_alias=True),
                "schema_version": body.document.schema_version,
                "widget_count": len(body.document.widgets),
                "version": model.version + 1,
            },
        )
        self._log("updated", model, started)
        return await self._response(model, context)

    async def delete(self, canvas_id: str, context: AppContext) -> None:
        model = await self._require(canvas_id, context, "manage")
        await self._repository.delete(model)
        logger.info("canvas.deleted", canvas_id=canvas_id, app_id=context.app_id)

    async def _require(
        self, canvas_id: str, context: AppContext, action: str = "read"
    ) -> CanvasDocumentModel:
        # Scoped by app: a canvas from another app is indistinguishable from a missing one.
        model = await self._repository.get(canvas_id, context.app_id)
        if model is None:
            raise NotFoundError("Canvas not found.", "CANVAS_NOT_FOUND")
        await self._access.document_permission(
            model.id, model.app_id, model.owner_id, context.user_id, action
        )
        return model

    async def list_grants(
        self, canvas_id: str, context: AppContext, limit: int, offset: int
    ) -> Page[GrantResponse]:
        await self._require(canvas_id, context, "manage")
        rows, total = await self._access.repository.grants(canvas_id, limit, offset)
        return Page(
            items=[GrantResponse(user_id=row.user_id, permission=row.permission) for row in rows],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def put_grant(
        self, canvas_id: str, user_id: str, body: GrantInput, context: AppContext
    ) -> GrantResponse:
        model = await self._require(canvas_id, context, "manage")
        return await self._access.put_grant(context.user_id, model.id, model.app_id, user_id, body)

    async def remove_grant(self, canvas_id: str, user_id: str, context: AppContext) -> None:
        await self._require(canvas_id, context, "manage")
        await self._access.remove_grant(context.user_id, canvas_id, user_id)

    @staticmethod
    def _check_widgets_belong_to_app(document: CanvasDocument, context: AppContext) -> None:
        foreign = [
            w.widget_id
            for w in document.widgets
            if w.source_info.app_id != context.app_id
            or (w.query_plan is not None and w.query_plan.app_id != context.app_id)
        ]
        if foreign:
            raise ForbiddenError(
                "The canvas contains widgets from another application.", "CROSS_APP_ACCESS"
            )

    @staticmethod
    def _log(action: str, model: CanvasDocumentModel, started: float) -> None:
        logger.info(
            "canvas.persist",
            action=action,
            canvas_id=model.id,
            app_id=model.app_id,
            version=model.version,
            widget_count=model.widget_count,
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
        )

    @staticmethod
    def _summary(model: CanvasDocumentModel) -> CanvasSummary:
        return CanvasSummary(
            canvas_id=model.id,
            app_id=model.app_id,
            title=model.title,
            owner_id=model.owner_id,
            version=model.version,
            widget_count=model.widget_count,
            updated_at=model.updated_at,
        )

    async def _response(self, model: CanvasDocumentModel, context: AppContext) -> CanvasResponse:
        member = await self._access.repository.membership(model.app_id, context.user_id)
        grant = await self._access.repository.grant(model.id, context.user_id)
        can_share = model.owner_id == context.user_id or bool(
            member and member.role == "service_admin"
        )
        return CanvasResponse(
            **self._summary(model).model_dump(),
            schema_version=model.schema_version,
            created_at=model.created_at,
            document=CanvasDocument.model_validate(model.document),
            can_edit=context.role == "analyst"
            and (can_share or bool(grant and grant.permission == "editor")),
            can_share=can_share,
        )
