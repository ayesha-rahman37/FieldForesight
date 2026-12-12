"""add crop_plans table

Revision ID: 86f0a1b2c3d4
Revises: a1b2c3d4e5f6
Create Date: 2026-12-10 00:56:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '86f0a1b2c3d4'
down_revision: Union[str, None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'crop_plans',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('crop', sa.String(length=100), nullable=False),
        sa.Column('district', sa.String(length=100), nullable=False),
        sa.Column('variety_code', sa.String(length=100), nullable=False),
        sa.Column('season', sa.String(length=50), nullable=False),
        sa.Column('sowing_date', sa.Date(), nullable=False),
        sa.Column('expected_harvest_date', sa.Date(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP'), onupdate=sa.text('CURRENT_TIMESTAMP')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'crop', 'district', 'variety_code', 'sowing_date', name='uix_user_crop_plan')
    )
    op.create_index(op.f('ix_crop_plans_id'), 'crop_plans', ['id'], unique=False)
    op.create_index(op.f('ix_crop_plans_user_id'), 'crop_plans', ['user_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_crop_plans_user_id'), table_name='crop_plans')
    op.drop_index(op.f('ix_crop_plans_id'), table_name='crop_plans')
    op.drop_table('crop_plans')
