"""add_source_quality_samples

Revision ID: 98c65f2c640e
Revises: 91f8c5a867db
Create Date: 2026-07-21 16:53:23.464315

Раньше качество discovery-источников было видно только через ручной прогон
tests/test_source_quality.py. Эта таблица копится сама по себе на каждом
обычном ingestion-прогоне, так что кандидаты в
SOURCE_DOMAIN_DENYLIST или на понижение веса source_type видны по агрегату
за последние N дней автоматически.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "98c65f2c640e"
down_revision: str | Sequence[str] | None = "91f8c5a867db"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "source_quality_samples",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_type", sa.String(length=20), nullable=True),
        sa.Column("domain", sa.String(length=255), nullable=False),
        sa.Column("outcome", sa.String(length=20), nullable=False),
        sa.Column("text_length", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("language_unknown", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_source_quality_samples_source_type", "source_quality_samples", ["source_type"])
    op.create_index("ix_source_quality_samples_domain", "source_quality_samples", ["domain"])
    op.create_index("ix_source_quality_samples_created_at", "source_quality_samples", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_source_quality_samples_created_at", table_name="source_quality_samples")
    op.drop_index("ix_source_quality_samples_domain", table_name="source_quality_samples")
    op.drop_index("ix_source_quality_samples_source_type", table_name="source_quality_samples")
    op.drop_table("source_quality_samples")
