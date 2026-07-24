"""
Тесты Digest Generator (app.digest_generator): без какой-либо LLM-обработки
берёт лучшие Story за окно времени и кладёт в БД. generate_digest сама
открывает get_db() — подменяется через nullcontext (тот же приём, что и в
test_pipeline.py для _tag_story_topics/_check_source_quality).
"""

from contextlib import nullcontext
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from app import digest_generator
from app.config.settings import settings

_NOW = datetime(2026, 1, 1, 12, 0, 0)


class FakeCanonicalTopicRepo:
    def __init__(self, db):
        pass

    def get_by_slug(self, slug):
        return self.topics_by_slug.get(slug)


class FakeStoryRepo:
    def __init__(self, db):
        pass

    def list_top_recent(self, *, since, until, canonical_topic_id, limit):
        self.calls.append(
            dict(since=since, until=until, canonical_topic_id=canonical_topic_id, limit=limit)
        )
        return self.stories


class FakeDigestRepo:
    def __init__(self, db):
        pass

    def create(self, *, digest_type, title, story_ids, period_start, period_end):
        digest = SimpleNamespace(
            digest_type=digest_type, title=title, story_ids=story_ids, period_start=period_start, period_end=period_end
        )
        self.created.append(digest)
        return digest


def _install(monkeypatch, *, stories=None, topics_by_slug=None):
    FakeCanonicalTopicRepo.topics_by_slug = topics_by_slug or {}
    FakeStoryRepo.stories = stories if stories is not None else []
    FakeStoryRepo.calls = []
    FakeDigestRepo.created = []
    monkeypatch.setattr(digest_generator, "CanonicalTopicRepository", FakeCanonicalTopicRepo)
    monkeypatch.setattr(digest_generator, "StoryRepository", FakeStoryRepo)
    monkeypatch.setattr(digest_generator, "DigestRepository", FakeDigestRepo)
    monkeypatch.setattr(digest_generator, "get_db", lambda: nullcontext(object()))
    return FakeStoryRepo, FakeDigestRepo


def test_unknown_digest_type_raises_value_error() -> None:
    with pytest.raises(ValueError):
        digest_generator.generate_digest("no_such_digest_type")


def test_returns_none_and_does_not_save_when_no_stories_in_window(monkeypatch) -> None:
    _, digest_repo = _install(monkeypatch, stories=[])

    result = digest_generator.generate_digest("morning", now=_NOW)

    assert result is None
    assert digest_repo.created == []


def test_returns_none_when_canonical_topic_slug_is_not_found(monkeypatch) -> None:
    """ai_weekly фильтруется по slug='ai' — если справочник почему-то не содержит такой темы, дайджест не собирается."""
    story_repo, digest_repo = _install(monkeypatch, topics_by_slug={})

    result = digest_generator.generate_digest("ai_weekly", now=_NOW)

    assert result is None
    assert digest_repo.created == []
    assert story_repo.calls == []  # даже не пытались запросить Story без валидного canonical_topic_id


def test_generates_digest_from_top_stories_with_correct_period(monkeypatch) -> None:
    monkeypatch.setattr(settings, "DIGEST_MORNING_LOOKBACK_HOURS", 12)
    monkeypatch.setattr(settings, "DIGEST_STORY_LIMIT", 10)
    stories = [SimpleNamespace(id=1), SimpleNamespace(id=2), SimpleNamespace(id=3)]
    story_repo, digest_repo = _install(monkeypatch, stories=stories)

    result = digest_generator.generate_digest("morning", now=_NOW)

    assert result is not None
    assert result.digest_type == "morning"
    assert result.title == "Утренний дайджест"
    assert result.story_ids == [1, 2, 3]
    assert result.period_start == _NOW - timedelta(hours=12)
    assert result.period_end == _NOW
    assert story_repo.calls[0]["canonical_topic_id"] is None
    assert story_repo.calls[0]["limit"] == 10


def test_topic_filtered_digest_passes_the_resolved_canonical_topic_id(monkeypatch) -> None:
    ai_topic = SimpleNamespace(id=5, slug="ai")
    stories = [SimpleNamespace(id=42)]
    story_repo, _ = _install(monkeypatch, stories=stories, topics_by_slug={"ai": ai_topic})

    result = digest_generator.generate_digest("ai_weekly", now=_NOW)

    assert result.story_ids == [42]
    assert story_repo.calls[0]["canonical_topic_id"] == 5


def test_lookback_hours_are_read_from_settings_at_call_time(monkeypatch) -> None:
    """DIGEST_CONFIGS читает lookback_hours лениво из settings — переопределение settings перед вызовом должно применяться без перезагрузки модуля."""
    monkeypatch.setattr(settings, "DIGEST_EVENING_LOOKBACK_HOURS", 6)
    stories = [SimpleNamespace(id=1)]
    _install(monkeypatch, stories=stories)

    result = digest_generator.generate_digest("evening", now=_NOW)

    assert result.period_start == _NOW - timedelta(hours=6)


def test_all_five_digest_types_are_configured() -> None:
    assert set(digest_generator.DIGEST_CONFIGS) == {
        "morning",
        "evening",
        "ai_weekly",
        "politics_daily",
        "economy_daily",
    }


def test_generate_all_scheduled_digests_maps_type_to_story_count(monkeypatch) -> None:
    def fake_generate_digest(digest_type, now=None):
        if digest_type == "morning":
            return SimpleNamespace(story_ids=[1, 2, 3])
        return None  # evening: пустое окно, дайджест не собран

    monkeypatch.setattr(digest_generator, "generate_digest", fake_generate_digest)

    result = digest_generator.generate_all_scheduled_digests(["morning", "evening"])

    assert result == {"morning": 3, "evening": 0}