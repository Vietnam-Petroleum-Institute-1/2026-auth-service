from datetime import datetime

from pydantic import Field

from src.core.schemas import ApiModel
from src.modules.visualization.schemas import WidgetSpec

CANVAS_SCHEMA_VERSION = 1


class Viewport(ApiModel):
    x: float = 0
    y: float = 0
    zoom: float = Field(default=1, ge=0.05, le=4)


class CanvasDocument(ApiModel):
    """Persisted layout + widget specs + their query plans. Result rows are never stored."""

    schema_version: int = CANVAS_SCHEMA_VERSION
    viewport: Viewport = Field(default_factory=Viewport)
    widgets: list[WidgetSpec] = Field(default_factory=list, max_length=60)


class CanvasCreate(ApiModel):
    title: str = Field(min_length=1, max_length=120)
    document: CanvasDocument


class CanvasUpdate(CanvasCreate):
    version: int = Field(ge=1)


class CanvasSummary(ApiModel):
    canvas_id: str
    app_id: str
    title: str
    owner_id: str
    version: int
    widget_count: int
    updated_at: datetime


class CanvasResponse(CanvasSummary):
    can_edit: bool = False
    can_share: bool = False
    schema_version: int
    created_at: datetime
    document: CanvasDocument
