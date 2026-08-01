from collections.abc import Sequence

from sqlalchemy import select

from app.core.models import Topic, UserTrigger

from .base import BaseRepository


class UserTriggerRepository(BaseRepository):
    """
    "Следить за: OpenAI / NVIDIA / Ukraine" — CRUD над UserTrigger, плюс
    обратный индекс topic_id -> список user_id для Trigger Engine (не
    гонять по одному запросу на пользователя при каждом обновлении Story).
    """

    def get_by_id(self, trigger_id: int) -> UserTrigger | None:
        return self.db.get(UserTrigger, trigger_id)

    def get_for_user_topic(self, user_id: int, topic_id: int) -> UserTrigger | None:
        stmt = select(UserTrigger).where(UserTrigger.user_id == user_id, UserTrigger.topic_id == topic_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def create(self, user_id: int, topic_id: int) -> UserTrigger:
        existing = self.get_for_user_topic(user_id, topic_id)
        if existing:
            return existing
        trigger = UserTrigger(user_id=user_id, topic_id=topic_id)
        self.db.add(trigger)
        self.commit()
        self.db.refresh(trigger)
        return trigger

    def list_for_user(self, user_id: int) -> Sequence[UserTrigger]:
        stmt = (
            select(UserTrigger)
            .join(Topic, Topic.id == UserTrigger.topic_id)
            .where(UserTrigger.user_id == user_id)
            .order_by(UserTrigger.created_at.desc())
        )
        return self.db.execute(stmt).scalars().all()

    def delete(self, trigger_id: int, user_id: int) -> bool:
        trigger = self.get_by_id(trigger_id)
        if not trigger or trigger.user_id != user_id:
            return False
        self.db.delete(trigger)
        self.commit()
        return True

    def list_user_ids_for_topic(self, topic_id: int) -> list[int]:
        """
        Обратный индекс для Trigger Engine: все user_id, следящие за этим
        topic_id, разом — без N+1 по каждому пользователю на каждую
        обновившуюся Story.
        """
        stmt = select(UserTrigger.user_id).where(UserTrigger.topic_id == topic_id)
        return list(self.db.execute(stmt).scalars().all())

    def list_topic_ids_for_user(self, user_id: int) -> set[int]:
        """
        Обратный индекс для формулы персонализации
        (app.personalization.compute_personalized_score): все topic_id,
        за которыми пользователь явно следит через триггер, разом на всю
        ленту — как и подписки (UserRepository.list_topics), без
        join на Topic, он тут не нужен.
        """
        stmt = select(UserTrigger.topic_id).where(UserTrigger.user_id == user_id)
        return set(self.db.execute(stmt).scalars().all())
