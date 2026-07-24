"""add triggers notifications digests

Revision ID: 47bc3fc75eb2
Revises: b6ed82a3f279
Create Date: 2026-07-24 12:50:07.501468
UserTrigger + Notification (Trigger Engine) и Digest (Digest Generator).

UserTrigger привязан к Topic (не к CanonicalTopic) — пользователь следит
за конкретным своим discovery-топиком (custom или системным), тем же,
что уже привязывается к Story.topic_id, поэтому сопоставление в Trigger
Engine — прямое сравнение id, без дополнительного NLP-сопоставления по
ключевым словам.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "47bc3fc75eb2"
down_revision: Union[str, Sequence[str], None] = "b6ed82a3f279"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "user_triggers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("topic_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["topic_id"], ["topics.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "topic_id", name="uq_user_triggers_user_topic"),
    )
    op.create_index("ix_user_triggers_user_id", "user_triggers", ["user_id"])
    op.create_index("ix_user_triggers_topic_id", "user_triggers", ["topic_id"])

    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("trigger_id", sa.Integer(), nullable=True),
        sa.Column("story_id", sa.Integer(), nullable=False),
        sa.Column("story_update_id", sa.Integer(), nullable=True),
        sa.Column("message", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("read_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["trigger_id"], ["user_triggers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["story_id"], ["stories.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["story_update_id"], ["story_updates.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
    op.create_index("ix_notifications_trigger_id", "notifications", ["trigger_id"])
    op.create_index("ix_notifications_story_id", "notifications", ["story_id"])
    op.create_index("ix_notifications_created_at", "notifications", ["created_at"])

    op.create_table(
        "digests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("digest_type", sa.String(length=30), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("story_ids", sa.JSON(), nullable=False),
        sa.Column("period_start", sa.DateTime(), nullable=False),
        sa.Column("period_end", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_digests_digest_type", "digests", ["digest_type"])
    op.create_index("ix_digests_created_at", "digests", ["created_at"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_digests_created_at", table_name="digests")
    op.drop_index("ix_digests_digest_type", table_name="digests")
    op.drop_table("digests")

    op.drop_index("ix_notifications_created_at", table_name="notifications")
    op.drop_index("ix_notifications_story_id", table_name="notifications")
    op.drop_index("ix_notifications_trigger_id", table_name="notifications")
    op.drop_index("ix_notifications_user_id", table_name="notifications")
    op.drop_table("notifications")

    op.drop_index("ix_user_triggers_topic_id", table_name="user_triggers")
    op.drop_index("ix_user_triggers_user_id", table_name="user_triggers")
    op.drop_table("user_triggers")