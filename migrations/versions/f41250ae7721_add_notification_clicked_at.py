"""add notification clicked at

Revision ID: f41250ae7721
Revises: f443037dab41
Create Date: 2026-07-27 09:37:20.952962

Notification.clicked_at — отдельно от read_at ("отметил как прочитанное" в
списке /notifications): пользователь реально перешёл по уведомлению к
Story. Без этого сигнала нечем измерить, работает ли Trigger Engine, а не
просто шумит — см. NotificationRepository.get_engagement_stats и
POST /notifications/{id}/click.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f41250ae7721"
down_revision: Union[str, Sequence[str], None] = "f443037dab41"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("notifications", sa.Column("clicked_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("notifications", "clicked_at")