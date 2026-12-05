from sqlalchemy import JSON, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base import BaseModel


class CanvasDocumentModel(BaseModel):
    __tablename__ = "canvas_document"
    __table_args__ = (Index("ix_canvas_document_app_updated", "app_id", "updated_at"),)

    app_id: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    owner_id: Mapped[str] = mapped_column(String(60), nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    widget_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    document: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
