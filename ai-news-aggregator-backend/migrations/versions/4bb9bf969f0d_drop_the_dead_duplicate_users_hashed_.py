"""Drop the dead duplicate users.hashed_password column.

Revision ID: 4bb9bf969f0d
Revises: b0913482bf87
Create Date: 2026-07-20

users.hashed_password was added by b0913482bf87 as a transitional column
while two parallel auth implementations existed (the live one writing
password_hash, and an unused app/api/auth.py router writing
hashed_password). The router was never wired into the app and has since
been deleted; password_hash remains the single, live column. Dropping the
duplicate removes a column that could silently drift out of sync with the
one actually used to verify logins.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "4bb9bf969f0d"
down_revision: str | Sequence[str] | None = "b0913482bf87"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("users", "hashed_password")


def downgrade() -> None:
    op.add_column("users", sa.Column("hashed_password", sa.String(length=255), nullable=True))
    op.execute("UPDATE users SET hashed_password = password_hash")
