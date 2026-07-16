from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select

from app.core.models import Article, Topic, TopicArticle

from .base import BaseRepository


class TopicRepository(BaseRepository):
    def get_by_id(self, topic_id: int) -> Topic | None:
        return self.db.get(Topic, topic_id)

    def get_by_query(self, query: str) -> Topic | None:
        stmt = select(Topic).where(Topic.query == query)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_or_create(self, query: str, label: str | None = None, is_system: bool = False) -> Topic:
        """
        Возвращает существующий топик с таким query, либо создаёт новый.
        Используется в двух случаях: когда пользователь ищет что-то сам (is_system=False) и когда система предлагает стандартные темы при первом знакомстве с сервисом (is_system=True).
        """
        existing = self.get_by_query(query)
        if existing:
            return existing

        topic = Topic(query=query, label=label or query, language="ru", is_system=is_system, is_active=True)
        self.db.add(topic)
        self.commit()
        self.db.refresh(topic)
        return topic

    def list_all(self, only_active: bool = False) -> Sequence[Topic]:
        stmt = select(Topic)
        if only_active:
            stmt = stmt.where(Topic.is_active == True)  # noqa: E712
        return self.db.execute(stmt).scalars().all()

    def list_system_topics(self) -> Sequence[Topic]:
        """Топики для выбора при регистрации пользователя"""
        stmt = select(Topic).where(Topic.is_system == True)  # noqa: E712
        return self.db.execute(stmt).scalars().all()

    def set_active(self, topic_id: int, is_active: bool) -> Topic | None:
        topic = self.get_by_id(topic_id)
        if topic:
            topic.is_active = is_active
            self.commit()
        return topic

    def mark_run(self, topic_id: int) -> None:
        topic = self.get_by_id(topic_id)
        if topic:
            topic.last_run_at = datetime.utcnow()
            self.commit()

    def delete(self, topic_id: int) -> bool:
        topic = self.get_by_id(topic_id)
        if topic:
            self.db.delete(topic)
            self.commit()
            return True
        return False

    def link_article(self, topic_id: int, article_id: int) -> None:
        """Привязать статью к топику (идемпотентно)"""
        exists = self.db.get(TopicArticle, {"topic_id": topic_id, "article_id": article_id})
        if exists:
            return
        link = TopicArticle(topic_id=topic_id, article_id=article_id)
        self.db.add(link)
        self.commit()

    def get_articles(self, topic_id: int, limit: int = 100) -> list[Article]:
        topic = self.get_by_id(topic_id)
        if not topic:
            return []
        russian_articles = [article for article in topic.articles if article.language == "ru"]
        return sorted(russian_articles, key=lambda a: a.created_at, reverse=True)[:limit]
