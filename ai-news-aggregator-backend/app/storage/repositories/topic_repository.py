from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, or_, select

from app.core.models import Article, Topic, TopicArticle

from .base import BaseRepository


class TopicRepository(BaseRepository):
    def get_by_id(self, topic_id: int) -> Topic | None:
        return self.db.get(Topic, topic_id)

    def get_by_query(self, query: str, owner_id: int | None = None) -> Topic | None:
        stmt = select(Topic).where(func.lower(Topic.query) == query.strip().lower())
        stmt = stmt.where(Topic.owner_id == owner_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_or_create(
        self, query: str, label: str | None = None, is_system: bool = False, owner_id: int | None = None
    ) -> Topic:
        """
        Возвращает существующий топик с таким query, либо создаёт новый.
        Используется в двух случаях: когда пользователь ищет что-то сам (is_system=False) и когда система предлагает стандартные темы при первом знакомстве с сервисом (is_system=True).
        """
        normalized_query = query.strip()
        existing = self.get_by_query(normalized_query, owner_id=owner_id)
        if existing:
            return existing

        topic = Topic(
            query=normalized_query,
            label=(label or normalized_query).strip(),
            language="ru",
            is_system=is_system,
            is_active=True,
            owner_id=owner_id,
        )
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

    def list_visible(self, user_id: int) -> Sequence[Topic]:
        stmt = (
            select(Topic)
            .where((Topic.is_system == True) | (Topic.owner_id == user_id))  # noqa: E712
            .order_by(Topic.is_system.desc(), Topic.label.asc())
        )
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

    def get_articles_page(
        self,
        topic_id: int,
        offset: int,
        limit: int,
        query: str | None = None,
        source: str | None = None,
        published_from: datetime | None = None,
        published_to: datetime | None = None,
        sort: str = "newest",
        important_only: bool = False,
    ) -> tuple[list[Article], int]:
        effective_date = func.coalesce(Article.published_date, Article.created_at)
        filters = [TopicArticle.topic_id == topic_id, Article.language == "ru"]
        if query and query.strip():
            # Было: ILIKE '%query%' по title/summary/content — ведущий "%"
            # не даёт использовать обычный B-tree индекс (full scan по всем
            # статьям темы на каждый запрос, ещё и по самому длинному полю).
            # Теперь на Postgres — full-text search по GIN-индексированной
            # search_vector (см. миграцию f443037dab41). websearch_to_tsquery,
            # а не plainto_tsquery — понимает "фразы в кавычках", -исключения
            # и OR, привычные пользователю поисковой строки, и не падает на
            # произвольной пунктуации так, как это делает to_tsquery.
            #
            # На других диалектах (SQLite в юнит-тестах — tsvector/
            # websearch_to_tsquery там физически не существуют) — старый
            # ILIKE-фолбэк: он медленнее, но юнит-тесты гоняются на
            # in-memory SQLite ради скорости и простоты, а не ради
            # реалистичной производительности поиска.
            if self.db.get_bind().dialect.name == "postgresql":
                filters.append(Article.search_vector.op("@@")(func.websearch_to_tsquery("russian", query.strip())))
            else:
                escaped = query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                pattern = f"%{escaped}%"
                filters.append(
                    or_(
                        Article.title.ilike(pattern, escape="\\"),
                        Article.summary.ilike(pattern, escape="\\"),
                        Article.content.ilike(pattern, escape="\\"),
                    )
                )
        if source:
            filters.append(Article.source == source)
        if published_from:
            filters.append(effective_date >= published_from)
        if published_to:
            filters.append(effective_date <= published_to)
        if important_only:
            filters.append(Article.importance_score >= 0.45)

        total = self.db.scalar(select(func.count()).select_from(TopicArticle).join(Article).where(*filters)) or 0
        ordering = (
            (Article.importance_score.desc(), effective_date.desc(), Article.id.desc())
            if sort == "important"
            else (effective_date.desc(), Article.importance_score.desc(), Article.id.desc())
        )
        stmt = (
            select(Article)
            .join(TopicArticle, TopicArticle.article_id == Article.id)
            .where(*filters)
            .order_by(*ordering)
            .offset(offset)
            .limit(limit)
        )
        return list(self.db.execute(stmt).scalars().all()), total

    def list_sources(self, topic_id: int) -> list[str]:
        stmt = (
            select(Article.source)
            .join(TopicArticle, TopicArticle.article_id == Article.id)
            .where(
                TopicArticle.topic_id == topic_id,
                Article.language == "ru",
                Article.source.is_not(None),
                Article.source != "",
            )
            .distinct()
            .order_by(Article.source.asc())
        )
        return [source for source in self.db.execute(stmt).scalars().all() if source is not None]

    def list_articles_without_ai_summary(self, topic_id: int, limit: int = 20) -> list[Article]:
        stmt = (
            select(Article)
            .join(TopicArticle, TopicArticle.article_id == Article.id)
            .where(
                TopicArticle.topic_id == topic_id,
                Article.language == "ru",
                Article.summary_generated_by != "ai",
                Article.content.is_not(None),
            )
            .order_by(func.coalesce(Article.published_date, Article.created_at).desc())
            .limit(limit)
        )
        return list(self.db.execute(stmt).scalars().all())
