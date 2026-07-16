from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from app import pipeline
from app.ingestion.pipeline import _build_summary, _fallback_from_feed


def test_feed_metadata_fallback_strips_html() -> None:
    article = _fallback_from_feed(
        {
            "title": "Fallback news",
            "summary": "<b>Short</b> &amp; useful description",
            "source": "Example",
        },
        "https://example.com/fallback",
    )

    assert article is not None
    assert article["text"] == "Short & useful description"
    assert article["source"] == "Example"


def test_feed_metadata_fallback_does_not_keep_truncated_fragment() -> None:
    article = _fallback_from_feed(
        {"title": "Полный заголовок", "summary": "Оборванное описание новости ..."},
        "https://example.com/truncated",
    )

    assert article is not None
    assert article["text"] == "Полный заголовок"


def test_summary_contains_only_complete_sentences() -> None:
    summary = _build_summary(
        "Первое полное предложение. Второе полное предложение! Третье предложение? Незаконченный фрагмент",
        "Заголовок",
    )

    assert summary == "Первое полное предложение. Второе полное предложение!"


@pytest.mark.asyncio
async def test_discovery_links_new_and_existing_articles_before_indexing(monkeypatch) -> None:
    links: list[tuple[int, int]] = []

    class FakeDiscovery:
        async def discover(self, query=None, limit=80):
            return [
                {"url": "https://example.com/existing"},
                {"url": "https://example.com/new"},
            ]

    class FakeArticleRepository:
        def __init__(self, db):
            pass

        def get_by_url(self, url):
            if url == "https://example.com/existing":
                return SimpleNamespace(id=10, language="ru")
            if url == "https://example.com/new":
                return SimpleNamespace(id=20, language="ru")
            return None

    class FakeTopicRepository:
        def __init__(self, db):
            pass

        def link_article(self, topic_id, article_id):
            links.append((topic_id, article_id))

        def mark_run(self, topic_id):
            pass

    async def fake_process_articles(articles):
        return [{"id": 20, "text": "new"}]

    def fake_index_articles(articles):
        assert set(links) == {(7, 10), (7, 20)}
        return []

    monkeypatch.setattr(pipeline, "DiscoveryService", FakeDiscovery)
    monkeypatch.setattr(pipeline, "ArticleRepository", FakeArticleRepository)
    monkeypatch.setattr(pipeline, "TopicRepository", FakeTopicRepository)
    monkeypatch.setattr(pipeline, "get_db", lambda: nullcontext(object()))
    monkeypatch.setattr(pipeline, "process_articles", fake_process_articles)
    monkeypatch.setattr(pipeline, "_index_articles", fake_index_articles)
    monkeypatch.setattr(pipeline, "_repair_pending_embeddings", lambda ids: None)
    monkeypatch.setattr(pipeline.story_builder, "build_stories", lambda articles: [])
    monkeypatch.setattr(pipeline, "_persist_stories", lambda stories, topic_label=None: [])

    result = await pipeline.run_discovery_cycle(query="demo", topic_id=7, summarize=False)

    assert result["matched_articles"] == 2
    assert set(links) == {(7, 10), (7, 20)}
