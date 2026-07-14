from sqlalchemy import select
from app.core.models import Story, StoryArticle
from app.core.schemas import StoryBase
from .base import BaseRepository
from typing import Optional, Sequence

class StoryRepository(BaseRepository):
    def create(self, story_data: StoryBase) -> Story:
        db_story = Story(**story_data.model_dump(exclude_unset=True))
        self.db.add(db_story)
        self.commit()
        self.db.refresh(db_story)
        return db_story

    def get_by_id(self, story_id: int) -> Optional[Story]:
        return self.db.get(Story, story_id)

    def get_by_cluster_id(self, cluster_id: str) -> Optional[Story]:
        stmt = select(Story).where(Story.cluster_id == cluster_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def add_article_to_story(self, story_id: int, article_id: int):
        association = StoryArticle(story_id=story_id, article_id=article_id)
        self.db.add(association)
        self.commit()

    def list_recent(self, limit: int = 20) -> Sequence[Story]:
        stmt = select(Story).order_by(Story.created_at.desc()).limit(limit)
        return self.db.execute(stmt).scalars().all()