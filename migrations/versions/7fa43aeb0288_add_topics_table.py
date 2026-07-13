"""add_topics_table

Revision ID: 7fa43aeb0288
Revises: 2d27a69c960c
Create Date: 2026-07-10 17:49:25.092879

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '7fa43aeb0288'
down_revision: Union[str, Sequence[str], None] = '2d27a69c960c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema - добавляем только таблицы для тем и связанные с ними"""
    # ### Создаем таблицу topics ###
    op.create_table('topics',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('query', sa.String(length=500), nullable=False),
        sa.Column('label', sa.String(length=200), nullable=True),
        sa.Column('language', sa.String(length=10), nullable=True),
        sa.Column('is_system', sa.Boolean(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('last_run_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_topics_id'), 'topics', ['id'], unique=False)
    op.create_index(op.f('ix_topics_query'), 'topics', ['query'], unique=True)
    
    # ### Создаем таблицу topic_articles (связь тем со статьями) ###
    op.create_table('topic_articles',
        sa.Column('topic_id', sa.Integer(), nullable=False),
        sa.Column('article_id', sa.Integer(), nullable=False),
        sa.Column('matched_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['article_id'], ['articles.id'], ),
        sa.ForeignKeyConstraint(['topic_id'], ['topics.id'], ),
        sa.PrimaryKeyConstraint('topic_id', 'article_id')
    )
    
    # ### Создаем таблицу user_topics (подписки пользователей на темы) ###
    op.create_table('user_topics',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('topic_id', sa.Integer(), nullable=False),
        sa.Column('subscribed_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['topic_id'], ['topics.id'], ),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('user_id', 'topic_id')
    )
    
    # ### Добавляем новые колонки в таблицу users (если их нет) ###
    # Добавляем колонку email
    op.add_column('users', sa.Column('email', sa.String(length=255), nullable=True))
    # Добавляем колонку created_at
    op.add_column('users', sa.Column('created_at', sa.DateTime(), nullable=True))
    
    # Создаем индексы для новых колонок
    op.create_index(op.f('ix_users_email'), 'users', ['email'], unique=True)
    op.create_index(op.f('ix_users_id'), 'users', ['id'], unique=False)
    
    # ### Изменяем существующие колонки (если нужно) ###
    # Делаем created_at в articles NOT NULL
    op.alter_column('articles', 'created_at',
               existing_type=postgresql.TIMESTAMP(),
               nullable=False)
    # Делаем updated_at в articles NOT NULL
    op.alter_column('articles', 'updated_at',
               existing_type=postgresql.TIMESTAMP(),
               nullable=False)
    # Делаем cluster_id в stories NOT NULL
    op.alter_column('stories', 'cluster_id',
               existing_type=sa.VARCHAR(length=50),
               nullable=False)
    # Делаем created_at в stories NOT NULL
    op.alter_column('stories', 'created_at',
               existing_type=postgresql.TIMESTAMP(),
               nullable=False)


def downgrade() -> None:
    """Downgrade schema - откатываем изменения"""
    # ### Удаляем индексы ###
    op.drop_index(op.f('ix_users_id'), table_name='users')
    op.drop_index(op.f('ix_users_email'), table_name='users')
    
    # ### Удаляем колонки ###
    op.drop_column('users', 'created_at')
    op.drop_column('users', 'email')
    
    # ### Возвращаем изменения колонок ###
    op.alter_column('stories', 'created_at',
               existing_type=postgresql.TIMESTAMP(),
               nullable=True)
    op.alter_column('stories', 'cluster_id',
               existing_type=sa.VARCHAR(length=50),
               nullable=True)
    op.alter_column('articles', 'updated_at',
               existing_type=postgresql.TIMESTAMP(),
               nullable=True)
    op.alter_column('articles', 'created_at',
               existing_type=postgresql.TIMESTAMP(),
               nullable=True)
    
    # ### Удаляем таблицы ###
    op.drop_table('user_topics')
    op.drop_table('topic_articles')
    op.drop_index(op.f('ix_topics_query'), table_name='topics')
    op.drop_index(op.f('ix_topics_id'), table_name='topics')
    op.drop_table('topics')