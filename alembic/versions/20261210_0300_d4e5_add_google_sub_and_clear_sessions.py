"""add users.google_sub; invalidate all existing sessions

Session tokens are now stored only as SHA-256 hashes and delivered via
httpOnly cookies, so every pre-existing session row is invalidated.

Revision ID: d4e5f6a7b8c9
Revises: ('c8d9e0f1a2b3', '20261210_account')
Create Date: 2026-12-10

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd4e5f6a7b8c9'
down_revision: Union[str, None] = ('c8d9e0f1a2b3', '20261210_account')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('users', sa.Column('google_sub', sa.String(length=255), nullable=True))
    op.create_unique_index('ix_users_google_sub', 'users', ['google_sub'])
    # Invalidate all existing sessions (hash storage + cookie change).
    op.execute('DELETE FROM sessions')


def downgrade() -> None:
    op.drop_index('ix_users_google_sub', table_name='users')
    op.drop_column('users', 'google_sub')
