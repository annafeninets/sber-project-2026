from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select

from app.core.models import Notification

from .base import BaseRepository


class NotificationRepository(BaseRepository):
    def create(
        self,
        user_id: int,
        story_id: int,
        message: str,
        trigger_id: int | None = None,
        story_update_id: int | None = None,
    ) -> Notification:
        notification = Notification(
            user_id=user_id,
            story_id=story_id,
            story_update_id=story_update_id,
            trigger_id=trigger_id,
            message=message,
        )
        self.db.add(notification)
        self.commit()
        self.db.refresh(notification)
        return notification

    def exists_for_update(self, user_id: int, story_update_id: int) -> bool:
        """
        Идемпотентность: Trigger Engine может быть вызван повторно за один и
        тот же StoryUpdate (например при доливке статей в ещё непрочитанный
        батч) — не плодить дубликаты уведомлений об одном и том же событии.
        """
        stmt = select(Notification.id).where(
            Notification.user_id == user_id,
            Notification.story_update_id == story_update_id,
        )
        return self.db.execute(stmt).first() is not None

    def list_for_user(self, user_id: int, unread_only: bool = False, limit: int = 50) -> Sequence[Notification]:
        stmt = select(Notification).where(Notification.user_id == user_id)
        if unread_only:
            stmt = stmt.where(Notification.read_at.is_(None))
        stmt = stmt.order_by(Notification.created_at.desc()).limit(limit)
        return self.db.execute(stmt).scalars().all()

    def mark_read(self, notification_id: int, user_id: int) -> Notification | None:
        notification = self.db.get(Notification, notification_id)
        if not notification or notification.user_id != user_id:
            return None
        if notification.read_at is None:
            notification.read_at = datetime.utcnow()
            self.commit()
        return notification