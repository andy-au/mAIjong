"""Private table recovery without Redis."""

from alembic import op
import sqlalchemy as sa


revision = "ab7338db21cd"
down_revision = "9c41e2b7d5a3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if not sa.inspect(op.get_bind()).has_table("live_tables"):
        op.create_table(
            "live_tables",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("expires", sa.Float(), nullable=False),
            sa.Column("snapshot", sa.JSON(), nullable=False),
        )


def downgrade() -> None:
    op.drop_table("live_tables")
