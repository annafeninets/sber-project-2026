"""add_owner_id_to_topics

Revision ID: fdcadff835d0
Revises: 35d2f2c69203
Create Date: 2026-07-20 17:48:49.666833

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'fdcadff835d0'
down_revision: Union[str, None] = '35d2f2c69203'  # предыдущая миграция
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Добавляем колонку owner_id
    op.add_column('topics', sa.Column('owner_id', sa.Integer(), nullable=True))
    # Добавляем внешний ключ
    op.create_foreign_key('fk_topics_owner_id', 'topics', 'users', ['owner_id'], ['id'])


def downgrade() -> None:
    # Удаляем внешний ключ
    op.drop_constraint('fk_topics_owner_id', 'topics', type_='foreignkey')
    # Удаляем колонку
    op.drop_column('topics', 'owner_id')