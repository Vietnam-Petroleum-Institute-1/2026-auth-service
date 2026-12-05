"""Identity, revocable sessions, service memberships, private document ACL and audit.

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("access_identity", sa.Column("id", sa.String(60), primary_key=True),
        sa.Column("display_name", sa.String(200), nullable=False),
        sa.Column("email", sa.String(320), nullable=False), sa.Column("enabled", sa.Boolean, nullable=False))
    op.create_table("access_session", sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.String(60), nullable=False), sa.Column("expires_at", sa.Float, nullable=False))
    op.create_index("ix_access_session_user_id", "access_session", ["user_id"])
    services = op.create_table("access_service", sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False), sa.Column("launch_url", sa.String(500), nullable=False),
        sa.Column("enabled", sa.Boolean, nullable=False))
    op.bulk_insert(services, [
        {"id": "operations", "name": "Operations Analytics", "launch_url": "/canvas?app=operations", "enabled": True},
        {"id": "sales", "name": "Sales Analytics", "launch_url": "/canvas?app=sales", "enabled": True}])
    op.create_table("access_membership", sa.Column("service_id", sa.String(40), primary_key=True),
        sa.Column("user_id", sa.String(60), primary_key=True), sa.Column("role", sa.String(20), nullable=False))
    op.create_table("access_document_grant", sa.Column("canvas_id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.String(60), primary_key=True), sa.Column("permission", sa.String(10), nullable=False))
    op.create_table("access_audit", sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("actor_id", sa.String(60), nullable=False), sa.Column("action", sa.String(60), nullable=False),
        sa.Column("resource", sa.String(200), nullable=False), sa.Column("value", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))


def downgrade() -> None:
    for table in ("access_audit", "access_document_grant", "access_membership", "access_service"):
        op.drop_table(table)
    op.drop_index("ix_access_session_user_id", table_name="access_session")
    op.drop_table("access_session")
    op.drop_table("access_identity")
