from datetime import datetime

from sqlalchemy import select

from app.core.models import UserAction

from .base import BaseRepository


class UserActionRepository(BaseRepository):
    """
    UserAction — одна строка на пару (user_id, story_id), обновляется по мере
    вовлечения. Каждый set_*/record_* метод здесь — частичное обновление:
    трогает только свои поля, не перезаписывает остальную вовлечённость.
    """

    def get(self, user_id: int, story_id: int) -> UserAction | None:
        return self.db.get(UserAction, {"user_id": user_id, "story_id": story_id})

    def get_or_create(self, user_id: int, story_id: int) -> UserAction:
        action = self.get(user_id, story_id)
        if action is None:
            action = UserAction(user_id=user_id, story_id=story_id)
            self.db.add(action)
            self.commit()
            self.db.refresh(action)
        return action

    def record_open(self, user_id: int, story_id: int) -> UserAction:
        action = self.get_or_create(user_id, story_id)
        action.opened = True
        action.updated_at = datetime.utcnow()
        self.commit()
        return action

    def record_progress(self, user_id: int, story_id: int, read_time_seconds: int, scroll_depth: float) -> UserAction:
        """
        Несколько отдельных заходов в одну и ту же историю копят степень
        вовлечённости — берём максимум с уже сохранённым значением.
        """
        action = self.get_or_create(user_id, story_id)
        action.opened = True
        action.read_time_seconds = max(action.read_time_seconds, read_time_seconds)
        action.scroll_depth = max(action.scroll_depth, min(scroll_depth, 1.0))
        action.progress_reported = True
        action.updated_at = datetime.utcnow()
        self.commit()
        return action

    def set_liked(self, user_id: int, story_id: int, liked: bool) -> UserAction:
        action = self.get_or_create(user_id, story_id)
        action.liked = liked
        if liked:
            action.disliked = False
        action.updated_at = datetime.utcnow()
        self.commit()
        return action

    def set_disliked(self, user_id: int, story_id: int, disliked: bool) -> UserAction:
        action = self.get_or_create(user_id, story_id)
        action.disliked = disliked
        if disliked:
            action.liked = False
        action.updated_at = datetime.utcnow()
        self.commit()
        return action

    def set_bookmarked(self, user_id: int, story_id: int, bookmarked: bool) -> UserAction:
        action = self.get_or_create(user_id, story_id)
        action.bookmarked = bookmarked
        action.updated_at = datetime.utcnow()
        self.commit()
        return action

    def set_shared(self, user_id: int, story_id: int, shared: bool) -> UserAction:
        action = self.get_or_create(user_id, story_id)
        action.shared = shared
        action.updated_at = datetime.utcnow()
        self.commit()
        return action

    def set_opened_source(self, user_id: int, story_id: int, opened_source: bool) -> UserAction:
        action = self.get_or_create(user_id, story_id)
        action.opened_source = opened_source
        action.updated_at = datetime.utcnow()
        self.commit()
        return action

    def list_for_user(self, user_id: int, limit: int = 500) -> list[UserAction]:
        stmt = (
            select(UserAction)
            .where(UserAction.user_id == user_id)
            .order_by(UserAction.updated_at.desc())
            .limit(limit)
        )
        return list(self.db.execute(stmt).scalars().all())