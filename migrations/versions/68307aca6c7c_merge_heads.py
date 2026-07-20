"""merge_heads

Revision ID: 68307aca6c7c
Revises: bd3d3db90976, fdcadff835d0
Create Date: 2026-07-20 22:22:18.414140

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '68307aca6c7c'
down_revision: Union[str, Sequence[str], None] = ('bd3d3db90976', 'fdcadff835d0')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
