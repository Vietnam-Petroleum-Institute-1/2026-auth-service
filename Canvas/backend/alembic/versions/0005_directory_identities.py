"""Mark identities imported from the HRM directory.

Revision ID: 0005
Revises: 0004
"""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "access_identity",
        sa.Column("source", sa.String(20), nullable=False, server_default="local"),
    )
    op.add_column("access_identity", sa.Column("synced_at", sa.Float, nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("access_identity") as batch:
        batch.drop_column("synced_at")
        batch.drop_column("source")
