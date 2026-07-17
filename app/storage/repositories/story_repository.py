from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select

from app.core.models import Story, StoryArticle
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
        association = StoryArticle(story_id=story_id, article_id=article_id)
        self.db.add(association)
        self.commit()

    def has_article(self, story_id: int, article_id: int) -> bool:
        """
        Нужно перед добавлением статьи в существующую Story.
        """
        return self.db.get(StoryArticle, {"story_id": story_id, "article_id": article_id}) is not None

    def list_recent(self, limit: int = 20) -> Sequence[Story]:
        stmt = select(Story).order_by(Story.created_at.desc()).limit(limit)
        return self.db.execute(stmt).scalars().all()

    def list_recent_with_centroid(self, updated_after: datetime) -> Sequence[Story]:
        """
        Кандидаты на "продолжение" новым кластером: истории, у которых уже
        посчитан centroid_embedding и которые обновлялись не раньше
        updated_after, давно неактивные истории намеренно не попадают в сверку.
        """
        stmt = select(Story).where(
            Story.centroid_embedding.is_not(None),
            Story.updated_at >= updated_after,
        )
        return self.db.execute(stmt).scalars().all()

    def set_centroid(self, story: Story, centroid: list[float] | None, article_count: int) -> None:
        """Задать centroid новой Story сразу после её создания."""
        story.centroid_embedding = centroid
        story.article_count = article_count
        self.commit()

    def update_centroid(self, story: Story, centroid: list[float], article_count: int) -> None:
        """
        Обновить centroid существующей Story после того, как в неё добавлены
        статьи из нового прогона discovery. updated_at обновляется явно, чтобы гарантированно отразить момент
        именно этого слияния.
        """
        story.centroid_embedding = centroid
        story.article_count = article_count
        story.updated_at = datetime.utcnow()
        self.commit()