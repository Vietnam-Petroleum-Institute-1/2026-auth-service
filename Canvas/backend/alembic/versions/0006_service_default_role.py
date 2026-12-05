"""Let a service admit every enabled account with a default role.

Revision ID: 0006
Revises: 0005
"""
import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("access_service", sa.Column("default_role", sa.String(20), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("access_service") as batch:
        batch.drop_column("default_role")
