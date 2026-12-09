"""Add private farm plans."""

from alembic import op
import sqlalchemy as sa

revision = "20261209_farm_plans"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade():
    if not sa.inspect(op.get_bind()).has_table("farm_plans"):
        op.create_table(
            "farm_plans",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("inputs", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_farm_plans_user_id", "farm_plans", ["user_id"])


def downgrade():
    op.drop_table("farm_plans")
