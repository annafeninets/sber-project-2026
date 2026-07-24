from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select

from app.core.models import Digest, Story

from .base import BaseRepository


class DigestRepository(BaseRepository):
    def create(
        self,
        digest_type: str,
        title: str,
        story_ids: list[int],
        period_start: datetime,
        period_end: datetime,
    ) -> Digest:
        digest = Digest(
            digest_type=digest_type,
            title=title,
            story_ids=story_ids,
            period_start=period_start,
            period_end=period_end,
        )
        self.db.add(digest)
        self.commit()
        self.db.refresh(digest)
        return digest

    def get_latest(self, digest_type: str) -> Digest | None:
        stmt = (
            select(Digest)
            .where(Digest.digest_type == digest_type)
            .order_by(Digest.created_at.desc())
            .limit(1)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_id(self, digest_id: int) -> Digest | None:
        return self.db.get(Digest, digest_id)

    def stories_for_digest(self, digest: Digest) -> list[Story]:
        """
        Достаёт актуальные Story на момент запроса (не замороженный снимок
        JSON) — заголовок/summary могли обновиться уже после сборки
        дайджеста — и возвращает их в исходном порядке story_ids.
        """
        if not digest.story_ids:
            return []
        stmt = select(Story).where(Story.id.in_(digest.story_ids))
        by_id = {story.id: story for story in self.db.execute(stmt).scalars().all()}
        return [by_id[story_id] for story_id in digest.story_ids if story_id in by_id]