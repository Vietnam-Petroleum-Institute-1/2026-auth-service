from sqlalchemy import JSON, Float, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base import BaseModel


class AgentRunModel(BaseModel):
    __tablename__ = "agent_run"
    __table_args__ = (Index("ix_agent_run_app_created", "app_id", "created_at"),)

    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    app_id: Mapped[str] = mapped_column(String(40), nullable=False)
    user_id: Mapped[str] = mapped_column(String(60), nullable=False)
    canvas_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    intent: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    provider_mode: Mapped[str] = mapped_column(String(30), nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    widget_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duration_ms: Mapped[float] = mapped_column(Float, nullable=False)
    trace: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
