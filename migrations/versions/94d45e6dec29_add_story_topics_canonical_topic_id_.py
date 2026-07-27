"""add story topics canonical topic id index

Revision ID: 94d45e6dec29
Revises: 47bc3fc75eb2
Create Date: 2026-07-25 08:24:32.208652

story_topics — составной PK (story_id, canonical_topic_id), у него есть
индекс, но начинающийся с story_id, а не с canonical_topic_id. StoryRepository.
list_top_recent (используется Digest Generator'ом для ai_weekly/politics_daily/
economy_daily) фильтрует именно по canonical_topic_id — без отдельного
индекса это seq scan по мере роста таблицы.
"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "94d45e6dec29"
down_revision: Union[str, Sequence[str], None] = "47bc3fc75eb2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_index("ix_story_topics_canonical_topic_id", "story_topics", ["canonical_topic_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_story_topics_canonical_topic_id", table_name="story_topics")