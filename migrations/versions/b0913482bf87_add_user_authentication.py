"""Integrate authentication and cross-run story tracking.

Revision ID: b0913482bf87
Revises: e72a9f4c1b30
Create Date: 2026-07-17 15:53:42.278996

This migration follows the production schema already present on the integration
branch.  It keeps existing accounts and refresh sessions while adapting them to
the models introduced by feature/AI-5-mergefix.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b0913482bf87"
down_revision: str | Sequence[str] | None = "e72a9f4c1b30"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("stories", sa.Column("centroid_embedding", sa.JSON(), nullable=True))
    op.add_column(
        "stories",
        sa.Column("article_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )

    op.add_column("users", sa.Column("hashed_password", sa.String(length=255), nullable=True))
    op.execute("UPDATE users SET hashed_password = password_hash WHERE hashed_password IS NULL")

    # The previous refresh-token table used token_hash as its primary key.  The
    # merged authentication repository uses an integer identity while retaining
    # token_hash as a unique, indexed lookup key.
    op.add_column(
        "refresh_tokens",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
    )
    op.drop_constraint("refresh_tokens_pkey", "refresh_tokens", type_="primary")
    op.create_primary_key("pk_refresh_tokens", "refresh_tokens", ["id"])
    op.create_unique_constraint("uq_refresh_tokens_token_hash", "refresh_tokens", ["token_hash"])
    op.create_index("ix_refresh_tokens_id", "refresh_tokens", ["id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_refresh_tokens_id", table_name="refresh_tokens")
    op.drop_constraint("uq_refresh_tokens_token_hash", "refresh_tokens", type_="unique")
    op.drop_constraint("pk_refresh_tokens", "refresh_tokens", type_="primary")
    op.create_primary_key("refresh_tokens_pkey", "refresh_tokens", ["token_hash"])
    op.drop_column("refresh_tokens", "id")

    op.drop_column("users", "hashed_password")
    op.drop_column("stories", "article_count")
    op.drop_column("stories", "centroid_embedding")
