"""editorial experience, importance and starter topics

Revision ID: e72a9f4c1b30
Revises: c31f6a2b9d10
Create Date: 2026-07-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e72a9f4c1b30"
down_revision: str | Sequence[str] | None = "c31f6a2b9d10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


SYSTEM_TOPICS = (
    ("искусственный интеллект", "Искусственный интеллект"),
    ("технологии и гаджеты", "Технологии"),
    ("наука и открытия", "Наука"),
    ("экономика и рынки", "Экономика"),
    ("мировая политика", "Мировая политика"),
    ("здоровье и медицина", "Здоровье"),
    ("космос", "Космос"),
    ("стартапы и бизнес", "Стартапы"),
)


def _replace_fk(table: str, column: str, target: str, constraint: str) -> None:
    op.drop_constraint(constraint, table, type_="foreignkey")
    op.create_foreign_key(constraint, table, target, [column], ["id"], ondelete="CASCADE")


def upgrade() -> None:
    op.add_column(
        "articles",
        sa.Column("importance_score", sa.Float(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "articles",
        sa.Column("summary_generated_by", sa.String(length=20), nullable=False, server_default="extractive"),
    )
    op.create_index("ix_articles_importance_score", "articles", ["importance_score"], unique=False)
    op.create_index("ix_articles_published_date", "articles", ["published_date"], unique=False)
    op.execute(
        """
        WITH story_scores AS (
            SELECT
                sa.story_id,
                LEAST(
                    1.0,
                    0.12 + LEAST(COUNT(*), 8) * 0.06
                    + LEAST(COUNT(DISTINCT NULLIF(a.source, '')), 6) * 0.10
                ) AS score
            FROM story_articles AS sa
            JOIN articles AS a ON a.id = sa.article_id
            GROUP BY sa.story_id
        ),
        article_scores AS (
            SELECT sa.article_id, MAX(ss.score) AS score
            FROM story_articles AS sa
            JOIN story_scores AS ss ON ss.story_id = sa.story_id
            GROUP BY sa.article_id
        )
        UPDATE articles AS article
        SET importance_score = article_scores.score
        FROM article_scores
        WHERE article.id = article_scores.article_id
        """
    )

    _replace_fk("topic_articles", "topic_id", "topics", "topic_articles_topic_id_fkey")
    _replace_fk("topic_articles", "article_id", "articles", "topic_articles_article_id_fkey")
    _replace_fk("story_articles", "story_id", "stories", "story_articles_story_id_fkey")
    _replace_fk("story_articles", "article_id", "articles", "story_articles_article_id_fkey")
    _replace_fk("user_topics", "user_id", "users", "user_topics_user_id_fkey")
    _replace_fk("user_topics", "topic_id", "topics", "user_topics_topic_id_fkey")

    topics = sa.table(
        "topics",
        sa.column("query", sa.String),
        sa.column("label", sa.String),
        sa.column("language", sa.String),
        sa.column("is_system", sa.Boolean),
        sa.column("is_active", sa.Boolean),
        sa.column("owner_id", sa.Integer),
        sa.column("created_at", sa.DateTime),
    )
    connection = op.get_bind()
    for query, label in SYSTEM_TOPICS:
        exists = connection.scalar(
            sa.select(sa.literal(True)).where(
                sa.exists(
                    sa.select(topics.c.query).where(
                        sa.func.lower(topics.c.query) == query.lower(),
                        topics.c.owner_id.is_(None),
                    )
                )
            )
        )
        if not exists:
            connection.execute(
                topics.insert().values(
                    query=query,
                    label=label,
                    language="ru",
                    is_system=True,
                    is_active=True,
                    owner_id=None,
                    created_at=sa.func.now(),
                )
            )


def downgrade() -> None:
    op.drop_index("ix_articles_published_date", table_name="articles")
    op.drop_index("ix_articles_importance_score", table_name="articles")
    op.drop_column("articles", "summary_generated_by")
    op.drop_column("articles", "importance_score")
