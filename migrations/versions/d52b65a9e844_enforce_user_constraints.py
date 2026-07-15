"""enforce user constraints

Revision ID: d52b65a9e844
Revises: 7fa43aeb0288
Create Date: 2026-07-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d52b65a9e844"
down_revision: str | Sequence[str] | None = "7fa43aeb0288"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Older developer databases may contain placeholder users created before
    # email/created_at were introduced. Preserve them with deterministic values.
    op.execute("UPDATE users SET email = 'legacy-' || id || '@invalid.local' WHERE email IS NULL OR btrim(email) = ''")
    op.execute("UPDATE users SET created_at = CURRENT_TIMESTAMP WHERE created_at IS NULL")
    op.alter_column("users", "email", existing_type=sa.String(length=255), nullable=False)
    op.alter_column("users", "created_at", existing_type=sa.DateTime(), nullable=False)


def downgrade() -> None:
    op.alter_column("users", "created_at", existing_type=sa.DateTime(), nullable=True)
    op.alter_column("users", "email", existing_type=sa.String(length=255), nullable=True)
