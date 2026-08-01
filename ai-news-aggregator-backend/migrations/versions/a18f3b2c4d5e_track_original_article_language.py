"""track original article language

Revision ID: a18f3b2c4d5e
Revises: d52b65a9e844
Create Date: 2026-07-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a18f3b2c4d5e"
down_revision: str | Sequence[str] | None = "d52b65a9e844"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("articles", sa.Column("original_language", sa.String(length=10), nullable=True))
    op.execute("UPDATE articles SET original_language = COALESCE(language, 'unknown')")


def downgrade() -> None:
    op.drop_column("articles", "original_language")
