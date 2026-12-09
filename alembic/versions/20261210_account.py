"""Add private optional profile settings."""
from alembic import op
import sqlalchemy as sa

revision = '20261210_account'
down_revision = '20261209_farm_plans'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('account_profiles',
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('display_name', sa.String(80)), sa.Column('district', sa.String(80)), sa.Column('bio', sa.String(400)))


def downgrade():
    op.drop_table('account_profiles')
