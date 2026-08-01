from sqlalchemy import select
from typing import Optional, Sequence
from datetime import datetime
from app.core.models import User, Topic, UserTopic
from .base import BaseRepository


class UserRepository(BaseRepository):
    def get_by_id(self, user_id: int) -> Optional[User]:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> Optional[User]:
        stmt = select(User).where(User.email == email)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_or_create(self, email: str) -> User:
        existing = self.get_by_email(email)
        if existing:
            return existing
        user = User(email=email)
        self.db.add(user)
        self.commit()
        self.db.refresh(user)
        return user

    def subscribe(self, user_id: int, topic_id: int) -> None:
        """Подписать пользователя на топик (идемпотентно)"""
        exists = self.db.get(UserTopic, {"user_id": user_id, "topic_id": topic_id})
        if exists:
            return
        link = UserTopic(user_id=user_id, topic_id=topic_id, subscribed_at=datetime.utcnow())
        self.db.add(link)
        self.commit()

    def unsubscribe(self, user_id: int, topic_id: int) -> bool:
        link = self.db.get(UserTopic, {"user_id": user_id, "topic_id": topic_id})
        if not link:
            return False
        self.db.delete(link)
        self.commit()
        return True

    def list_topics(self, user_id: int) -> Sequence[Topic]:
        user = self.get_by_id(user_id)
        if not user:
            return []
        return user.topics