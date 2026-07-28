from datetime import datetime
from types import SimpleNamespace

import pytest

from app.api import main


@pytest.mark.asyncio
async def test_articles_endpoint_always_requests_russian_articles(monkeypatch) -> None:
    requested = {}

    class Repository:
        def get_recent(self, **kwargs):
            requested.update(kwargs)
            return []

    monkeypatch.setattr(main, "ArticleRepository", lambda db: Repository())

    response = main.get_articles(db=object())

    assert response == {"total": 0, "articles": []}
    assert requested["language"] == "ru"


@pytest.mark.asyncio
async def test_stories_endpoint_removes_non_russian_articles(monkeypatch) -> None:
    now = datetime.utcnow()
    russian = SimpleNamespace(
        id=1,
        title="Русская статья",
        url="https://example.ru",
        source="Example",
        language="ru",
        original_language="en",
        published_date=now,
        created_at=now,
        importance_score=0.5,
        entities=[{"text": "OpenAI", "type": "ORG"}],
        source_type="rss",
    )
    foreign = SimpleNamespace(
        id=2,
        title="Foreign article",
        url="https://example.com",
        source="Example",
        language="en",
        original_language="en",
        published_date=now,
        created_at=now,
        importance_score=0.2,
        entities=[],
        source_type="rss",
    )
    story = SimpleNamespace(
        id=10,
        title="История",
        topic="Тема",
        topic_id=7,
        cluster_id="cluster",
        created_at=now,
        updated_at=now,
    )
    # Последнее обновление сюжета — именно оно,
    # а не Story напрямую, теперь несёт summary и список статей батча.
    latest_update = SimpleNamespace(
        story_id=10,
        summary="Описание.",
        created_at=now,
        articles=[russian, foreign],
    )

    class Repository:
        def list_visible(self, user_id, topic_id, limit):
            return [story]

        def list_latest_unread_updates(self, story_ids, user_id):
            assert story_ids == [10]
            return {10: latest_update}

    monkeypatch.setattr(main, "StoryRepository", lambda db: Repository())

    # /stories теперь также обогащает карточку темами, достоверностью,
    # популярностью и персонализированным рейтингом сортировки
    class TopicRepoStub:
        def get_topics_for_stories(self, story_ids):
            assert story_ids == [10]
            return {}

    class ActionRepoStub:
        def get_popularity_stats(self, story_ids):
            assert story_ids == [10]
            return {}

        def get_topic_affinity(self, user_id):
            return {}

    class UserRepoStub:
        def list_topics(self, user_id):
            return []

    class UserTriggerRepoStub:
        def list_topic_ids_for_user(self, user_id):
            return set()

    monkeypatch.setattr(main, "CanonicalTopicRepository", lambda db: TopicRepoStub())
    monkeypatch.setattr(main, "UserActionRepository", lambda db: ActionRepoStub())
    monkeypatch.setattr(main, "UserRepository", lambda db: UserRepoStub())
    monkeypatch.setattr(main, "UserTriggerRepository", lambda db: UserTriggerRepoStub())

    response = main.get_stories(user=SimpleNamespace(id=1), db=object())

    assert response["total"] == 1
    assert response["items"][0]["articleCount"] == 1
    assert response["items"][0]["articles"][0]["id"] == str(russian.id)
    assert response["items"][0]["summary"] == "Описание."
    assert response["items"][0]["topics"] == []
    assert response["items"][0]["popularity"] == {"opens": 0, "totalInterestScore": 0}
    assert response["items"][0]["trustScore"] == 1.0
    assert response["items"][0]["topEntities"] == [{"text": "OpenAI", "type": "ORG"}]
    assert "personalizedScore" in response["items"][0]


def test_custom_topic_is_owned_by_current_user(monkeypatch) -> None:
    topic = SimpleNamespace(
        id=8,
        query="Тема",
        label="Тема",
        is_system=False,
        owner_id=42,
        last_run_at=None,
    )
    calls = {}

    class Repository:
        def get_by_query(self, query, owner_id):
            return None

        def get_or_create(self, **kwargs):
            calls.update(kwargs)
            return topic

    monkeypatch.setattr(main, "TopicRepository", lambda db: Repository())
    monkeypatch.setattr(main, "UserRepository", lambda db: SimpleNamespace(subscribe=lambda user_id, topic_id: None))
    payload = main.TopicCreateRequest(name="Тема")

    response = main.create_topic(payload, user=SimpleNamespace(id=42), db=object())

    assert calls["owner_id"] == 42
    assert response["ownerId"] == "42"
