"""canvas documents and agent runs

Revision ID: 0001
Revises:
Create Date: 2026-11-13
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    ]


def upgrade() -> None:
    op.create_table(
        "canvas_document",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("app_id", sa.String(40), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("owner_id", sa.String(60), nullable=False),
        sa.Column("schema_version", sa.Integer, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("widget_count", sa.Integer, nullable=False),
        sa.Column("document", sa.JSON, nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_canvas_document_app_updated", "canvas_document", ["app_id", "updated_at"])
    op.create_table(
        "agent_run",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("request_id", sa.String(64), nullable=False),
        sa.Column("app_id", sa.String(40), nullable=False),
        sa.Column("user_id", sa.String(60), nullable=False),
        sa.Column("canvas_id", sa.String(32), nullable=True),
        sa.Column("prompt", sa.Text, nullable=False),
        sa.Column("intent", sa.String(40), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("provider_mode", sa.String(30), nullable=False),
        sa.Column("error_code", sa.String(60), nullable=True),
        sa.Column("row_count", sa.Integer, nullable=False),
        sa.Column("widget_count", sa.Integer, nullable=False),
        sa.Column("duration_ms", sa.Float, nullable=False),
        sa.Column("trace", sa.JSON, nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_agent_run_app_created", "agent_run", ["app_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_agent_run_app_created", table_name="agent_run")
    op.drop_table("agent_run")
    op.drop_index("ix_canvas_document_app_updated", table_name="canvas_document")
    op.drop_table("canvas_document")
