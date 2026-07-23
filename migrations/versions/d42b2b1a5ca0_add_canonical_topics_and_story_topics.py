"""add_canonical_topics_and_story_topics

Revision ID: d42b2b1a5ca0
Revises: 78f4966a14ad
Create Date: 2026-07-23 17:11:04.042797

Фиксированный справочник тем (не генерируется LLM, LLM/классификатор
выбирает теги ИЗ этого списка) + мульти-лейбл разметка Story. Сидируется
сразу 20 системных тем — без этого таблица создаётся пустой и разметка
классификатором (см. app.processing.story_topics) не находит ни одного
canonical_topic_id по slug при первом же прогоне.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d42b2b1a5ca0"
down_revision: Union[str, Sequence[str], None] = "78f4966a14ad"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (slug, name) — тот же порядок и состав, что в app.processing.story_topics.CANONICAL_TOPIC_SEEDS.
CANONICAL_TOPICS = [
    ("technology", "Technology"),
    ("ai", "AI"),
    ("cybersecurity", "Cybersecurity"),
    ("science", "Science"),
    ("medicine", "Medicine"),
    ("business", "Business"),
    ("finance", "Finance"),
    ("cryptocurrency", "Cryptocurrency"),
    ("politics", "Politics"),
    ("war", "War"),
    ("economy", "Economy"),
    ("climate", "Climate"),
    ("environment", "Environment"),
    ("sport", "Sport"),
    ("entertainment", "Entertainment"),
    ("gaming", "Gaming"),
    ("education", "Education"),
    ("transport", "Transport"),
    ("space", "Space"),
    ("energy", "Energy"),
]


def upgrade() -> None:
    """Upgrade schema."""
    canonical_topics = op.create_table(
        "canonical_topics",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    op.create_index("ix_canonical_topics_slug", "canonical_topics", ["slug"], unique=True)

    op.create_table(
        "story_topics",
        sa.Column("story_id", sa.Integer(), nullable=False),
        sa.Column("canonical_topic_id", sa.Integer(), nullable=False),
        sa.Column("similarity", sa.Float(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(["story_id"], ["stories.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["canonical_topic_id"], ["canonical_topics.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("story_id", "canonical_topic_id"),
    )

    op.bulk_insert(
        canonical_topics,
        [{"slug": slug, "name": name, "is_system": True} for slug, name in CANONICAL_TOPICS],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("story_topics")
    op.drop_index("ix_canonical_topics_slug", table_name="canonical_topics")
    op.drop_table("canonical_topics")