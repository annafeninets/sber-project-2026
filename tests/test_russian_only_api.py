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

    response = await main.get_articles(db=object())

    assert response == {"total": 0, "articles": []}
    assert requested["language"] == "ru"


@pytest.mark.asyncio
async def test_stories_endpoint_removes_non_russian_articles(monkeypatch) -> None:
    russian = SimpleNamespace(
        id=1,
        title="Русская статья",
        url="https://example.ru",
        source="Example",
        language="ru",
        original_language="en",
        updated_at=None,
    )
    foreign = SimpleNamespace(
        id=2,
        title="Foreign article",
        url="https://example.com",
        source="Example",
        language="en",
        original_language="en",
        updated_at=None,
    )
    story = SimpleNamespace(
        id=10,
        title="История",
        summary="Описание.",
        topic="Тема",
        cluster_id="cluster",
        created_at=None,
        articles=[russian, foreign],
        updated_at=None,
    )

    class Repository:
        def list_recent(self, limit):
            return [story]

    monkeypatch.setattr(main, "StoryRepository", lambda db: Repository())

    response = await main.get_stories(db=object())

    assert response["total_stories"] == 1
    assert response["stories"][0]["size"] == 1
    assert response["stories"][0]["articles"][0]["id"] == russian.id


@pytest.mark.asyncio
async def test_topic_language_is_forced_to_russian(monkeypatch) -> None:
    topic = SimpleNamespace(language=None)

    class Repository:
        def get_or_create(self, **kwargs):
            return topic

        def commit(self):
            return None

    monkeypatch.setattr(main, "TopicRepository", lambda db: Repository())
    payload = main.TopicCreateRequest(query="Тема", language="fr")

    response = await main.create_topic(payload, db=object())

    assert response.language == "ru"
