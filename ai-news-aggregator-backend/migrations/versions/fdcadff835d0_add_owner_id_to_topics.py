"""add_owner_id_to_topics

Revision ID: fdcadff835d0
Revises: 35d2f2c69203
Create Date: 2026-07-20 17:48:49.666833

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "fdcadff835d0"
down_revision: str | None = "35d2f2c69203"  # предыдущая миграция
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # `topics.owner_id`, its index and FK are already created by
    # c31f6a2b9d10. This parallel-branch revision is intentionally retained as
    # a no-op so the merge revision keeps its historical parent IDs.
    pass


def downgrade() -> None:
    # The ownership column belongs to c31f6a2b9d10.
    pass
