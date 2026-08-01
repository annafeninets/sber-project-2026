"""add_story_updates

Revision ID: 91f8c5a867db
Revises: 68307aca6c7c
Create Date: 2026-07-21 12:16:00.728633

Splits a Story's accumulated coverage into discrete "updates" (one per batch
of newly-linked articles from a single discovery run) so a user who has read
the current summary stops seeing that story — and only the articles/summary
of a later, genuinely NEW batch resurface once one exists.

Backfill: every existing Story gets exactly one StoryUpdate holding all of
its current articles and its current (possibly legacy) summary. Without
this, every pre-existing story would have zero updates and — per the new
"only show the latest update, and only if unread" rule implemented in
app.storage.repositories.story_repository.list_latest_unread_updates — would
simply vanish from every user's feed the moment this ships.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "91f8c5a867db"
down_revision: str | Sequence[str] | None = "68307aca6c7c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "story_updates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("story_id", sa.Integer(), sa.ForeignKey("stories.id", ondelete="CASCADE"), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_story_updates_story_id", "story_updates", ["story_id"])
    op.create_index("ix_story_updates_created_at", "story_updates", ["created_at"])

    op.create_table(
        "story_update_articles",
        sa.Column(
            "story_update_id", sa.Integer(), sa.ForeignKey("story_updates.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("article_id", sa.Integer(), sa.ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True),
    )

    op.create_table(
        "story_update_reads",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column(
            "story_update_id", sa.Integer(), sa.ForeignKey("story_updates.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("read_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )

    connection = op.get_bind()

    stories_table = sa.table(
        "stories",
        sa.column("id", sa.Integer),
        sa.column("summary", sa.Text),
        sa.column("created_at", sa.DateTime),
    )
    story_articles_table = sa.table(
        "story_articles",
        sa.column("story_id", sa.Integer),
        sa.column("article_id", sa.Integer),
    )
    story_updates_table = sa.table(
        "story_updates",
        sa.column("id", sa.Integer),
        sa.column("story_id", sa.Integer),
        sa.column("summary", sa.Text),
        sa.column("created_at", sa.DateTime),
    )
    story_update_articles_table = sa.table(
        "story_update_articles",
        sa.column("story_update_id", sa.Integer),
        sa.column("article_id", sa.Integer),
    )

    stories_rows = connection.execute(
        sa.select(stories_table.c.id, stories_table.c.summary, stories_table.c.created_at)
    ).fetchall()

    for story_id, summary, created_at in stories_rows:
        # Используем RETURNING для получения ID
        result = connection.execute(
            story_updates_table.insert()
            .values(story_id=story_id, summary=summary, created_at=created_at)
            .returning(story_updates_table.c.id)
        )
        update_id = result.fetchone()[0]

        article_ids = (
            connection.execute(
                sa.select(story_articles_table.c.article_id).where(story_articles_table.c.story_id == story_id)
            )
            .scalars()
            .all()
        )
        if article_ids:
            connection.execute(
                story_update_articles_table.insert(),
                [{"story_update_id": update_id, "article_id": article_id} for article_id in article_ids],
            )


def downgrade() -> None:
    op.drop_table("story_update_reads")
    op.drop_table("story_update_articles")
    op.drop_index("ix_story_updates_created_at", table_name="story_updates")
    op.drop_index("ix_story_updates_story_id", table_name="story_updates")
    op.drop_table("story_updates")
