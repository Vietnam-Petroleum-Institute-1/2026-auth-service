"""Bind sessions to the identity provider, tenant and application.

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing sessions must sign in again rather than cross authentication modes.
    op.add_column("access_session", sa.Column("auth_provider", sa.String(100),
                                             nullable=False, server_default="legacy"))


def downgrade() -> None:
    op.drop_column("access_session", "auth_provider")
