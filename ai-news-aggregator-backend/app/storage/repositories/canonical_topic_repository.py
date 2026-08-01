from collections.abc import Sequence

from sqlalchemy import delete, select

from app.core.models import CanonicalTopic, StoryTopic

from .base import BaseRepository


class CanonicalTopicRepository(BaseRepository):
    def list_all(self) -> Sequence[CanonicalTopic]:
        return self.db.execute(select(CanonicalTopic).order_by(CanonicalTopic.name)).scalars().all()

    def get_by_slug(self, slug: str) -> CanonicalTopic | None:
        return self.db.execute(select(CanonicalTopic).where(CanonicalTopic.slug == slug)).scalar_one_or_none()

    def map_slugs_to_ids(self, slugs: list[str]) -> dict[str, int]:
        if not slugs:
            return {}
        rows = self.db.execute(
            select(CanonicalTopic.slug, CanonicalTopic.id).where(CanonicalTopic.slug.in_(slugs))
        ).all()
        return {slug: topic_id for slug, topic_id in rows}

    def set_story_topics(self, story_id: int, scored_slugs: list[tuple[str, float]]) -> None:
        """
        Полностью заменяет теги истории на переданный набор (slug,
        similarity) — а не добавляет к уже имеющимся: пересчёт после
        нового батча статей должен отражать актуальное содержание Story
        целиком, а не накапливать теги от каждого прогона отдельно.
        Неизвестные slug (опечатка/устаревший справочник) пропускаются.
        """
        self.db.execute(delete(StoryTopic).where(StoryTopic.story_id == story_id))
        if not scored_slugs:
            self.commit()
            return
        slug_to_id = self.map_slugs_to_ids([slug for slug, _similarity in scored_slugs])
        for slug, similarity in scored_slugs:
            topic_id = slug_to_id.get(slug)
            if topic_id is None:
                continue
            self.db.add(StoryTopic(story_id=story_id, canonical_topic_id=topic_id, similarity=similarity))
        self.commit()

    def get_story_topics(self, story_id: int) -> Sequence[CanonicalTopic]:
        stmt = (
            select(CanonicalTopic)
            .join(StoryTopic, StoryTopic.canonical_topic_id == CanonicalTopic.id)
            .where(StoryTopic.story_id == story_id)
            .order_by(StoryTopic.similarity.desc())
        )
        return self.db.execute(stmt).scalars().all()

    def get_topics_for_stories(self, story_ids: list[int]) -> dict[int, list[CanonicalTopic]]:
        """story_id -> [CanonicalTopic, ...] (по убыванию similarity) для пачки историй разом — для /stories."""
        if not story_ids:
            return {}
        stmt = (
            select(StoryTopic.story_id, CanonicalTopic, StoryTopic.similarity)
            .join(CanonicalTopic, StoryTopic.canonical_topic_id == CanonicalTopic.id)
            .where(StoryTopic.story_id.in_(story_ids))
            .order_by(StoryTopic.story_id, StoryTopic.similarity.desc())
        )
        result: dict[int, list[CanonicalTopic]] = {}
        for story_id, topic, _similarity in self.db.execute(stmt).all():
            result.setdefault(story_id, []).append(topic)
        return result
