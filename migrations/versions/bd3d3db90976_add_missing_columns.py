"""add_missing_columns

Revision ID: bd3d3db90976
Revises: fdcadff835d0
Create Date: 2026-07-20 22:18:53.719739

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "bd3d3db90976"
down_revision: str | None = "35d2f2c69203"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # importance_score/summary_generated_by and stories.topic_id/centroid are
    # already created by e72a9f4c1b30 and c31f6a2b9d10. Only source_type is
    # genuinely new on this branch. Repeating the other DDL broke upgrades
    # from the production editorial schema with DuplicateColumn.
    op.add_column("articles", sa.Column("source_type", sa.String(length=20), nullable=True))


def downgrade() -> None:
    op.drop_column("articles", "source_type")
