from collections.abc import Sequence
from datetime import datetime, timedelta

import numpy as np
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
        if self.db.get(StoryArticle, {"story_id": story_id, "article_id": article_id}):
            return
        association = StoryArticle(story_id=story_id, article_id=article_id)
        self.db.add(association)
        self.commit()

    def list_recent(self, limit: int = 20) -> Sequence[Story]:
        stmt = select(Story).order_by(Story.created_at.desc()).limit(limit)
        return self.db.execute(stmt).scalars().all()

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
        story.summary = None
        story.updated_at = datetime.utcnow()
        self.commit()
        return story
