"""add_missing_columns

Revision ID: bd3d3db90976
Revises: fdcadff835d0
Create Date: 2026-07-20 22:18:53.719739

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'bd3d3db90976'
down_revision: Union[str, None] = '35d2f2c69203'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Добавляем колонки в articles
    op.add_column('articles', sa.Column('source_type', sa.String(length=20), nullable=True))
    op.add_column('articles', sa.Column('importance_score', sa.Float(), server_default='0.0', nullable=False))
    op.add_column('articles', sa.Column('summary_generated_by', sa.String(length=20), server_default='extractive', nullable=False))
    
    # Добавляем колонки в stories
    op.add_column('stories', sa.Column('topic_id', sa.Integer(), nullable=True))
    op.add_column('stories', sa.Column('centroid', sa.JSON(), nullable=True))
    
    # Добавляем внешний ключ для stories.topic_id
    op.create_foreign_key('fk_stories_topic_id', 'stories', 'topics', ['topic_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    # Удаляем внешний ключ
    op.drop_constraint('fk_stories_topic_id', 'stories', type_='foreignkey')
    
    # Удаляем колонки из stories
    op.drop_column('stories', 'centroid')
    op.drop_column('stories', 'topic_id')
    
    # Удаляем колонки из articles
    op.drop_column('articles', 'summary_generated_by')
    op.drop_column('articles', 'importance_score')
    op.drop_column('articles', 'source_type')