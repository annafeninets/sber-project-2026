from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, select

from app.core.models import Notification, UserAction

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

    def mark_clicked(self, notification_id: int, user_id: int) -> Notification | None:
        """
        Пользователь реально перешёл по уведомлению к Story — отдельный
        сигнал от read_at (который означает лишь "отметил как прочитанное"
        в списке /notifications, не обязательно переходил дальше). Клик
        подразумевает прочтение — read_at тоже выставляется, если ещё не
        был.
        """
        notification = self.db.get(Notification, notification_id)
        if not notification or notification.user_id != user_id:
            return None
        now = datetime.utcnow()
        if notification.clicked_at is None:
            notification.clicked_at = now
        if notification.read_at is None:
            notification.read_at = now
        self.commit()
        return notification

    def get_engagement_stats(self) -> dict:
        """
        Глобальная (не по одному пользователю) сводка по всем
        Notification — есть ли вообще смысл в Trigger Engine, а не просто
        шум, который никто не открывает:

        - total: сколько уведомлений всего создано
        - clicked: сколько из них пользователь реально открыл
        - click_rate: clicked / total (0.0 если уведомлений ещё не было)
        - clicked_and_opened_story: из кликнутых — сколько случаев, когда у
          пользователя есть UserAction.opened=True на ту же Story (клик
          действительно привёл к прочтению истории, а не просто к
          уведомлению-в-пустоту)
        """
        total = self.db.scalar(select(func.count(Notification.id))) or 0
        clicked = self.db.scalar(select(func.count(Notification.id)).where(Notification.clicked_at.is_not(None))) or 0

        clicked_and_opened_stmt = (
            select(func.count(func.distinct(Notification.id)))
            .join(
                UserAction,
                (UserAction.user_id == Notification.user_id) & (UserAction.story_id == Notification.story_id),
            )
            .where(Notification.clicked_at.is_not(None), UserAction.opened.is_(True))
        )
        clicked_and_opened = self.db.scalar(clicked_and_opened_stmt) or 0

        return {
            "total": total,
            "clicked": clicked,
            "click_rate": (clicked / total) if total else 0.0,
            "clicked_and_opened_story": clicked_and_opened,
        }
