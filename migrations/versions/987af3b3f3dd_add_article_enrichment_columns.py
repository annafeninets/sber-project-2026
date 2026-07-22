"""add_article_enrichment_columns

Revision ID: 987af3b3f3dd
Revises: 98c65f2c640e
Create Date: 2026-07-22 16:00:10.469372

Обогащение статьи: ключевые слова (KeyBERT), сущности (spaCy NER), рубрика
(zero-shot по эмбеддингам). Все три поля nullable — старые статьи, сохранённые
до этой миграции, просто не обогащены (ARTICLE_ENRICHMENT_ENABLED появился
одновременно), бэкфилл не требуется.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "987af3b3f3dd"
down_revision: Union[str, Sequence[str], None] = "98c65f2c640e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("articles", sa.Column("keywords", sa.JSON(), nullable=True))
    op.add_column("articles", sa.Column("entities", sa.JSON(), nullable=True))
    op.add_column("articles", sa.Column("category", sa.String(length=50), nullable=True))
    op.create_index("ix_articles_category", "articles", ["category"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_articles_category", table_name="articles")
    op.drop_column("articles", "category")
    op.drop_column("articles", "entities")
    op.drop_column("articles", "keywords")