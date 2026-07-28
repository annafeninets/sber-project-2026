"""add article search vector

Revision ID: f443037dab41
Revises: 94d45e6dec29
Create Date: 2026-07-25 08:40:18.590439

TopicRepository.get_articles_page строил ILIKE '%query%' по title/summary/
content — ведущий "%" делает обычный B-tree индекс бесполезным, то есть это
full scan по всем статьям темы на каждый поисковый запрос, причём по самому
длинному полю (content). Заменяется на Postgres full-text search: STORED
generated tsvector-колонка (Postgres сама поддерживает её в актуальном
состоянии на каждый INSERT/UPDATE — не нужно ничего пересчитывать из
Python) + GIN-индекс. 'russian' — встроенная конфигурация text search,
идущая с любой стандартной установкой Postgres, не требует расширений (в
отличие от pg_trgm).

title/summary/content — разные веса (A/B/C): совпадение в заголовке значит
больше, чем совпадение где-то в теле статьи, ts_rank потом может это
использовать (сейчас сортировка по-прежнему по дате/важности, а не по
релевантности — это можно добавить отдельно, не меняя сам факт перехода на FTS).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "f443037dab41"
down_revision: str | Sequence[str] | None = "94d45e6dec29"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE articles ADD COLUMN search_vector tsvector
        GENERATED ALWAYS AS (
            setweight(to_tsvector('russian', coalesce(title, '')), 'A') ||
            setweight(to_tsvector('russian', coalesce(summary, '')), 'B') ||
            setweight(to_tsvector('russian', coalesce(content, '')), 'C')
        ) STORED
        """
    )
    op.create_index(
        "ix_articles_search_vector",
        "articles",
        ["search_vector"],
        unique=False,
        postgresql_using="gin",
    )


def downgrade() -> None:
    op.drop_index("ix_articles_search_vector", table_name="articles")
    op.execute("ALTER TABLE articles DROP COLUMN search_vector")
