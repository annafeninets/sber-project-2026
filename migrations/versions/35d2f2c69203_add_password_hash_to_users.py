"""add_password_hash_to_users

Revision ID: 35d2f2c69203
Revises: 4bb9bf969f0d
Create Date: 2026-07-20 17:12:49.189697

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "35d2f2c69203"
down_revision: str | None = "4bb9bf969f0d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # `password_hash` is already created by c31f6a2b9d10. This revision was
    # generated on a parallel branch and used to add the same column again,
    # which made upgrades from the production editorial revision fail with
    # DuplicateColumn. Keep the revision as a no-op so existing Alembic chains
    # remain valid.
    pass


def downgrade() -> None:
    # The column belongs to c31f6a2b9d10, not to this compatibility revision.
    pass
