"""add_password_hash_to_users

Revision ID: 35d2f2c69203
Revises: 4bb9bf969f0d
Create Date: 2026-07-20 17:12:49.189697

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '35d2f2c69203'
down_revision: Union[str, None] = '4bb9bf969f0d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Добавляем колонку password_hash
    op.add_column('users', sa.Column('password_hash', sa.String(), nullable=False, server_default=''))


def downgrade() -> None:
    # Удаляем колонку при откате
    op.drop_column('users', 'password_hash')