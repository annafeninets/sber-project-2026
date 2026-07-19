"""production accounts, read state, topic ownership, and story tracking

Revision ID: c31f6a2b9d10
Revises: a18f3b2c4d5e
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c31f6a2b9d10"
down_revision: str | Sequence[str] | None = "a18f3b2c4d5e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("password_hash", sa.String(length=255), nullable=True))
    op.execute("UPDATE users SET password_hash = '!legacy-account-reset-required' WHERE password_hash IS NULL")
    op.alter_column("users", "password_hash", existing_type=sa.String(length=255), nullable=False)

    op.drop_index("ix_topics_query", table_name="topics")
    op.create_index("ix_topics_query", "topics", ["query"], unique=False)
    op.add_column("topics", sa.Column("owner_id", sa.Integer(), nullable=True))
    op.create_index("ix_topics_owner_id", "topics", ["owner_id"], unique=False)
    op.create_foreign_key("fk_topics_owner_id_users", "topics", "users", ["owner_id"], ["id"], ondelete="CASCADE")
    # Preserve demo custom topics by assigning them to their earliest subscriber.
    op.execute(
        """
        UPDATE topics AS topic
        SET owner_id = subscription.user_id
        FROM (
            SELECT topic_id, MIN(user_id) AS user_id
            FROM user_topics
            GROUP BY topic_id
        ) AS subscription
        WHERE topic.id = subscription.topic_id
          AND topic.is_system = FALSE
          AND topic.owner_id IS NULL
        """
    )
    op.create_unique_constraint("uq_topics_owner_query", "topics", ["owner_id", "query"])

    op.add_column("stories", sa.Column("topic_id", sa.Integer(), nullable=True))
    op.add_column("stories", sa.Column("centroid", sa.JSON(), nullable=True))
    op.add_column("stories", sa.Column("updated_at", sa.DateTime(), nullable=True))
    op.execute("UPDATE stories SET updated_at = created_at WHERE updated_at IS NULL")
    op.alter_column("stories", "updated_at", existing_type=sa.DateTime(), nullable=False)
    op.create_index("ix_stories_topic_id", "stories", ["topic_id"], unique=False)
    op.create_foreign_key("fk_stories_topic_id_topics", "stories", "topics", ["topic_id"], ["id"], ondelete="SET NULL")

    op.create_table(
        "refresh_tokens",
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("token_hash"),
    )
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"], unique=False)
    op.create_index("ix_refresh_tokens_expires_at", "refresh_tokens", ["expires_at"], unique=False)

    op.create_table(
        "user_reads",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("article_id", sa.Integer(), nullable=False),
        sa.Column("read_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["article_id"], ["articles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "article_id"),
    )


def downgrade() -> None:
    op.drop_table("user_reads")
    op.drop_index("ix_refresh_tokens_expires_at", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_user_id", table_name="refresh_tokens")
    op.drop_table("refresh_tokens")

    op.drop_constraint("fk_stories_topic_id_topics", "stories", type_="foreignkey")
    op.drop_index("ix_stories_topic_id", table_name="stories")
    op.drop_column("stories", "updated_at")
    op.drop_column("stories", "centroid")
    op.drop_column("stories", "topic_id")

    op.drop_constraint("uq_topics_owner_query", "topics", type_="unique")
    op.drop_constraint("fk_topics_owner_id_users", "topics", type_="foreignkey")
    op.drop_index("ix_topics_owner_id", table_name="topics")
    op.drop_column("topics", "owner_id")
    op.drop_index("ix_topics_query", table_name="topics")
    op.create_index("ix_topics_query", "topics", ["query"], unique=True)

    op.drop_column("users", "password_hash")
