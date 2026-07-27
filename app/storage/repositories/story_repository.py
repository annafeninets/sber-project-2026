from collections.abc import Sequence
from datetime import datetime, timedelta

import numpy as np
from sqlalchemy import func, or_, select

from app.core.models import (
    Article,
    Story,
    StoryArticle,
    StoryTopic,
    StoryUpdate,
    StoryUpdateArticle,
    StoryUpdateRead,
    Topic,
)
from app.core.schemas import StoryBase

from .base import BaseRepository


class StoryRepository(BaseRepository):
    def create(self, story_data: StoryBase) -> Story:
        db_story = Story(**story_data.model_dump(exclude_unset=True))
        self.db.add(db_story)
        self.commit()
        self.db.refresh(db_story)
        return db_story

    def get_by_id(self, story_id: int) -> Story | None:
        return self.db.get(Story, story_id)

    def get_by_cluster_id(self, cluster_id: str) -> Story | None:
        stmt = select(Story).where(Story.cluster_id == cluster_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def add_article_to_story(self, story_id: int, article_id: int):
        """
        Не проверяет существование связи сама — вызывающая сторона (см.
        app.pipeline._persist_stories) уже отфильтровала статьи через
        get_linked_article_ids() одним batch-запросом на всю Story, вместо
        отдельного SELECT на каждую статью здесь.
        """
        association = StoryArticle(story_id=story_id, article_id=article_id)
        self.db.add(association)
        self.commit()

    def add_articles_to_story(self, story_id: int, article_ids: list[int]) -> None:
        """
        Batch-версия add_article_to_story: один INSERT + один commit на всю
        пачку новых статей сразу, вместо отдельного round-trip
        (INSERT+COMMIT) на каждую статью — самый частый вызов в
        _persist_stories, раньше означавший N лишних commit'ов на Story с N
        новыми статьями. Как и в add_article_to_story, существование связи
        здесь не проверяется — это уже сделано через
        get_linked_article_ids() до вызова.
        """
        if not article_ids:
            return
        self.db.add_all([StoryArticle(story_id=story_id, article_id=article_id) for article_id in article_ids])
        self.commit()

    def has_article(self, story_id: int, article_id: int) -> bool:
        return self.db.get(StoryArticle, {"story_id": story_id, "article_id": article_id}) is not None

    def get_linked_article_ids(self, story_id: int, article_ids: list[int]) -> set[int]:
        """Из переданных article_ids — те, что уже привязаны к этой Story, одним запросом (не has_article на каждую статью в цикле)."""
        if not article_ids:
            return set()
        stmt = select(StoryArticle.article_id).where(
            StoryArticle.story_id == story_id, StoryArticle.article_id.in_(article_ids)
        )
        return set(self.db.execute(stmt).scalars().all())

    def list_recent(self, limit: int = 20) -> Sequence[Story]:
        stmt = select(Story).order_by(Story.created_at.desc()).limit(limit)
        return self.db.execute(stmt).scalars().all()

    def list_recent_with_centroid(
        self,
        updated_after: datetime,
        topic_id: int | None = None,
    ) -> Sequence[Story]:
        stmt = select(Story).where(
            Story.centroid_embedding.is_not(None),
            Story.updated_at >= updated_after,
        )
        if topic_id is not None:
            stmt = stmt.where(Story.topic_id == topic_id)
        return self.db.execute(stmt).scalars().all()

    def set_centroid(self, story: Story, centroid: list[float] | None, article_count: int) -> None:
        story.centroid_embedding = centroid
        story.centroid = centroid
        story.article_count = article_count
        self.commit()

    def update_centroid(self, story: Story, centroid: list[float], article_count: int) -> None:
        story.centroid_embedding = centroid
        story.centroid = centroid
        story.article_count = article_count
        story.updated_at = datetime.utcnow()
        self.commit()

    def list_visible(self, user_id: int, topic_id: int | None = None, limit: int = 100) -> Sequence[Story]:
        stmt = (
            select(Story)
            .outerjoin(Topic, Topic.id == Story.topic_id)
            .where(or_(Story.topic_id.is_(None), Topic.is_system.is_(True), Topic.owner_id == user_id))
        )
        if topic_id is not None:
            stmt = stmt.where(Story.topic_id == topic_id)
        stmt = stmt.order_by(Story.updated_at.desc(), Story.created_at.desc()).limit(limit)
        return self.db.execute(stmt).scalars().unique().all()

    def get_visible_by_id(self, story_id: int, user_id: int) -> Story | None:
        stmt = (
            select(Story)
            .outerjoin(Topic, Topic.id == Story.topic_id)
            .where(
                Story.id == story_id,
                or_(Story.topic_id.is_(None), Topic.is_system.is_(True), Topic.owner_id == user_id),
            )
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def find_similar(
        self,
        centroid: list[float],
        topic_id: int | None,
        threshold: float = 0.82,
        lookback_days: int = 7,
    ) -> Story | None:
        stmt = select(Story).where(
            Story.topic_id == topic_id,
            Story.updated_at >= datetime.utcnow() - timedelta(days=lookback_days),
            Story.centroid.is_not(None),
        )
        best_story = None
        best_score = threshold
        vector = np.asarray(centroid, dtype=float)
        vector_norm = np.linalg.norm(vector)
        if not vector_norm:
            return None
        for story in self.db.execute(stmt).scalars():
            candidate = np.asarray(story.centroid, dtype=float)
            denominator = vector_norm * np.linalg.norm(candidate)
            if not denominator:
                continue
            score = float(np.dot(vector, candidate) / denominator)
            if score >= best_score:
                best_story = story
                best_score = score
        return best_story

    def update_cluster(
        self, story: Story, centroid: list[float], title: str, existing_article_count: int, new_article_count: int
    ) -> Story:
        old_count = existing_article_count
        total = old_count + new_article_count
        if story.centroid and total:
            story.centroid = [
                ((old * old_count) + (new * new_article_count)) / total
                for old, new in zip(story.centroid, centroid, strict=True)
            ]
        else:
            story.centroid = centroid
        story.title = title or story.title
        story.centroid_embedding = story.centroid
        story.article_count = total
        story.updated_at = datetime.utcnow()
        self.commit()
        return story

    def create_update(self, story_id: int, article_ids: list[int]) -> StoryUpdate:
        """
        Заводит новый "батч" сюжета — конкретный набор статей, привязанных к
        Story за один прогон discovery. Саммари заполняется отдельно, позже,
        составляется исключительно из article_ids этого батча, а не из всей истории Story.
        """
        update = StoryUpdate(story_id=story_id)
        self.db.add(update)
        self.commit()
        self.db.refresh(update)
        if article_ids:
            self.db.add_all(
                StoryUpdateArticle(story_update_id=update.id, article_id=article_id) for article_id in article_ids
            )
            self.commit()
            self.db.refresh(update)
        return update

    def get_latest_update(self, story_id: int) -> StoryUpdate | None:
        stmt = (
            select(StoryUpdate)
            .where(StoryUpdate.story_id == story_id)
            .order_by(StoryUpdate.id.desc())
            .limit(1)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def get_open_update(self, story_id: int) -> StoryUpdate | None:
        """
        Последнее обновление сюжета — но только если его ещё не прочитали.

        Нужно, чтобы новые статьи из очередного прогона discovery доливались
        в этот же батч, а не заводили параллельное
        новое обновление.

        Если последнее обновление уже кем-то прочитано — возвращает None:
        значит, начинать нужно новый батч, а не переписывать саммари,
        которое кто-то уже видел.
        """
        latest = self.get_latest_update(story_id)
        if latest is None:
            return None
        already_read_by_someone = self.db.execute(
            select(StoryUpdateRead.user_id).where(StoryUpdateRead.story_update_id == latest.id).limit(1)
        ).first()
        return None if already_read_by_someone else latest

    def append_to_update(self, update: StoryUpdate, article_ids: list[int]) -> None:
        """Доливает статьи в ещё непрочитанный батч и сбрасывает summary — пересобрать его на весь накопленный набор."""
        self.db.add_all(
            StoryUpdateArticle(story_update_id=update.id, article_id=article_id) for article_id in article_ids
        )
        update.summary = None
        self.commit()

    def list_updates_without_summary(self, topic_id: int, limit: int = 5) -> Sequence[StoryUpdate]:
        """
        Последние обновления которым ещё не сгенерировали саммари. 
        теперь саммари живёт на уровне конкретного батча (StoryUpdate), а не
        накопительно на всей Story.
        """
        latest_ids_subq = (
            select(StoryUpdate.story_id, func.max(StoryUpdate.id).label("latest_id"))
            .join(Story, Story.id == StoryUpdate.story_id)
            .where(Story.topic_id == topic_id)
            .group_by(StoryUpdate.story_id)
            .subquery()
        )
        stmt = (
            select(StoryUpdate)
            .join(latest_ids_subq, StoryUpdate.id == latest_ids_subq.c.latest_id)
            .where(StoryUpdate.summary.is_(None))
            .order_by(StoryUpdate.id.desc())
            .limit(limit)
        )
        return self.db.execute(stmt).scalars().all()

    def list_latest_unread_updates(self, story_ids: Sequence[int], user_id: int) -> dict[int, StoryUpdate]:
        """
        Для каждой Story из story_ids — её самое свежее обновление, но только
        если пользователь user_id его ещё не прочитал. Story, чьё последнее
        обновление уже прочитано, в результат не попадает вообще, пока не появится новый батч статей".
        """
        if not story_ids:
            return {}
        latest_ids_subq = (
            select(StoryUpdate.story_id, func.max(StoryUpdate.id).label("latest_id"))
            .where(StoryUpdate.story_id.in_(story_ids))
            .group_by(StoryUpdate.story_id)
            .subquery()
        )
        stmt = (
            select(StoryUpdate)
            .join(latest_ids_subq, StoryUpdate.id == latest_ids_subq.c.latest_id)
            .outerjoin(
                StoryUpdateRead,
                (StoryUpdateRead.story_update_id == StoryUpdate.id) & (StoryUpdateRead.user_id == user_id),
            )
            .where(StoryUpdateRead.story_update_id.is_(None))
        )
        updates = self.db.execute(stmt).scalars().all()
        return {update.story_id: update for update in updates}

    def list_top_recent(
        self,
        since: datetime,
        until: datetime,
        canonical_topic_id: int | None = None,
        limit: int = 10,
    ) -> Sequence[Story]:
        """
        Для Digest Generator — Story, обновившиеся в окне [since, until],
        отсортированные по максимальному importance_score среди их русскоязычных
        статей (тот же сигнал редакционной значимости, что и в карточке
        /stories) — без какой-либо LLM-обработки, просто агрегация уже
        готовых данных.
        """
        stmt = (
            select(Story)
            .join(StoryArticle, StoryArticle.story_id == Story.id)
            .join(Article, Article.id == StoryArticle.article_id)
            .where(Story.updated_at >= since, Story.updated_at <= until, Article.language == "ru")
        )
        if canonical_topic_id is not None:
            stmt = stmt.join(StoryTopic, StoryTopic.story_id == Story.id).where(
                StoryTopic.canonical_topic_id == canonical_topic_id
            )
        stmt = stmt.group_by(Story.id).order_by(func.max(Article.importance_score).desc()).limit(limit)
        return self.db.execute(stmt).scalars().all()

    def mark_all_updates_read(self, user_id: int, story_id: int) -> None:
        """
        Отмечает прочитанными все обновления сюжета сразу (включая самое
        свежее) — читая "текущее состояние" сюжета, пользователь тем самым
        закрывает и всё, что было раньше него.
        """
        update_ids = self.db.execute(select(StoryUpdate.id).where(StoryUpdate.story_id == story_id)).scalars().all()
        if not update_ids:
            return
        already_read = set(
            self.db.execute(
                select(StoryUpdateRead.story_update_id).where(
                    StoryUpdateRead.user_id == user_id,
                    StoryUpdateRead.story_update_id.in_(update_ids),
                )
            )
            .scalars()
            .all()
        )
        now = datetime.utcnow()
        new_rows = [
            StoryUpdateRead(user_id=user_id, story_update_id=update_id, read_at=now)
            for update_id in update_ids
            if update_id not in already_read
        ]
        if new_rows:
            self.db.add_all(new_rows)
            self.commit()