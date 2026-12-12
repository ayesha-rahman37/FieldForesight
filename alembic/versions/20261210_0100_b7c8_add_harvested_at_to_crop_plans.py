"""add harvested_at to crop_plans

Revision ID: b7c8d9e0f1a2
Revises: 86f0a1b2c3d4
Create Date: 2026-12-10

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b7c8d9e0f1a2'
down_revision: Union[str, None] = '86f0a1b2c3d4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('crop_plans', sa.Column('harvested_at', sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column('crop_plans', 'harvested_at')
