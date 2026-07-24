"""drop_article_category_column

Revision ID: b6ed82a3f279
Revises: d42b2b1a5ca0
Create Date: 2026-07-24 09:27:31.844466
Article.category (app.processing.topics, zero-shot classification в одну
из 7 газетных рубрик) снята: дублировала app.processing.story_topics
(тот же приём — zero-shot по эмбеддингам, почти совпадающая таксономия из
20 тем), но, в отличие от него, никогда ни в одном API-ответе не
использовалась — только писалась при обогащении статьи и всё.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b6ed82a3f279"
down_revision: Union[str, Sequence[str], None] = "d42b2b1a5ca0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_index("ix_articles_category", table_name="articles")
    op.drop_column("articles", "category")


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column("articles", sa.Column("category", sa.String(length=50), nullable=True))
    op.create_index("ix_articles_category", "articles", ["category"], unique=False)