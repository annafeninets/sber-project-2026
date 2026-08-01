"""add_user_actions

Revision ID: 78f4966a14ad
Revises: 987af3b3f3dd
Create Date: 2026-07-23 15:56:25.948483

Один ряд на пару (user_id, story_id), обновляется по мере вовлечения
пользователя в конкретную Story (не событийный лог отдельных кликов).
Основа для Interest Score (app.personalization) и дальнейшей персонализации
ленты — см. этап 4 (Персонализация) обсуждения.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "78f4966a14ad"
down_revision: str | Sequence[str] | None = "987af3b3f3dd"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_actions",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("story_id", sa.Integer(), sa.ForeignKey("stories.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("opened", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("read_time_seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("scroll_depth", sa.Float(), nullable=False, server_default="0"),
        sa.Column("progress_reported", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("liked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("disliked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("bookmarked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("shared", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("opened_source", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_user_actions_story_id", "user_actions", ["story_id"])


def downgrade() -> None:
    op.drop_index("ix_user_actions_story_id", table_name="user_actions")
    op.drop_table("user_actions")
