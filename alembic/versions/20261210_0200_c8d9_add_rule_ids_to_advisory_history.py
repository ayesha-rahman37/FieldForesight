"""add rule_ids and rulebook_version to advisory_history

Revision ID: c8d9e0f1a2b3
Revises: b7c8d9e0f1a2
Create Date: 2026-12-10

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c8d9e0f1a2b3'
down_revision: Union[str, None] = 'b7c8d9e0f1a2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('advisory_history', sa.Column('rule_ids', sa.Text(), nullable=True))
    op.add_column('advisory_history', sa.Column('rulebook_version', sa.String(length=80), nullable=True))


def downgrade() -> None:
    op.drop_column('advisory_history', 'rulebook_version')
    op.drop_column('advisory_history', 'rule_ids')
