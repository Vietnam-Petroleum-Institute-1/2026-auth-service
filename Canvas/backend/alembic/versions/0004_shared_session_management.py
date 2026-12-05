"""Session history, idle expiry, per-service session links and revocation.

Revision ID: 0004
Revises: 0003
"""
import time
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("access_session", sa.Column("public_id", sa.String(32), nullable=True))
    for name in ("created_at", "last_seen_at"):
        op.add_column("access_session", sa.Column(name, sa.Float, nullable=False, server_default="0"))
    op.add_column("access_session", sa.Column("client_label", sa.String(120), nullable=False,
                                            server_default="Browser"))
    op.add_column("access_session", sa.Column("revoked_at", sa.Float, nullable=True))
    op.add_column("access_session", sa.Column("revocation_reason", sa.String(40), nullable=True))
    connection = op.get_bind()
    sessions = sa.table("access_session", sa.column("id"), sa.column("public_id"),
        sa.column("created_at"), sa.column("last_seen_at"), sa.column("revoked_at"),
        sa.column("revocation_reason"))
    now = time.time()
    for row in connection.execute(sa.select(sessions.c.id)).all():
        connection.execute(sessions.update().where(sessions.c.id == row.id).values(
            public_id=uuid4().hex, created_at=now, last_seen_at=now, revoked_at=now,
            revocation_reason="session_management_upgrade"))
    with op.batch_alter_table("access_session") as batch:
        batch.alter_column("public_id", existing_type=sa.String(32), nullable=False)
        batch.create_unique_constraint("uq_access_session_public_id", ["public_id"])
    op.create_table("access_session_app",
        sa.Column("session_id", sa.String(32), sa.ForeignKey("access_session.public_id"), primary_key=True),
        sa.Column("service_id", sa.String(40), primary_key=True),
        sa.Column("first_seen_at", sa.Float, nullable=False), sa.Column("last_seen_at", sa.Float, nullable=False))


    op.create_table("access_login_code", sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("root_hash", sa.String(64), sa.ForeignKey("access_session.id"), nullable=False),
        sa.Column("service_id", sa.String(40), nullable=False),
        sa.Column("challenge", sa.String(43), nullable=False), sa.Column("expires_at", sa.Float, nullable=False))
    op.create_table("access_linked_session", sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("root_hash", sa.String(64), sa.ForeignKey("access_session.id"), nullable=False),
        sa.Column("service_id", sa.String(40), nullable=False), sa.Column("created_at", sa.Float, nullable=False))
    op.create_index("ix_access_linked_session_root_hash", "access_linked_session", ["root_hash"])


def downgrade() -> None:
    op.drop_table("access_linked_session")
    op.drop_table("access_login_code")
    op.drop_table("access_session_app")
    with op.batch_alter_table("access_session") as batch:
        batch.drop_constraint("uq_access_session_public_id", type_="unique")
        for name in ("public_id", "created_at", "last_seen_at", "client_label", "revoked_at", "revocation_reason"):
            batch.drop_column(name)
