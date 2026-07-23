from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from app import pipeline
from app.ingestion import pipeline as ingestion_pipeline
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


def test_index_articles_uses_single_embedding_and_qdrant_batch(monkeypatch) -> None:
    embedding_calls = []
    qdrant_batches = []
    updates = []

    class FakeRepository:
        def __init__(self, db):
            pass

        def update_embedding(self, article_id, point_id):
            updates.append((article_id, point_id))

    def get_embeddings(texts):
        embedding_calls.append(texts)
        return [[float(index), 1.0] for index, _ in enumerate(texts)]

    def add_articles(batch):
        qdrant_batches.append(batch)
        return [f"point-{index}" for index in range(len(batch))]

    monkeypatch.setattr(pipeline.embedding_model, "get_embeddings", get_embeddings)
    monkeypatch.setattr(pipeline.qdrant_client, "add_articles", add_articles)
    monkeypatch.setattr(pipeline, "ArticleRepository", FakeRepository)
    monkeypatch.setattr(pipeline, "get_db", lambda: nullcontext(object()))

    articles = [
        {"id": 1, "text": "first article text", "title": "First"},
        {"id": 2, "text": "second article text", "title": "Second"},
    ]
    result = pipeline._index_articles(articles)

    assert embedding_calls == [["first article text", "second article text"]]
    assert len(qdrant_batches) == 1
    assert len(qdrant_batches[0]) == 2
    assert updates == [(1, "point-0"), (2, "point-1")]
    assert len(result) == 2


def test_story_summarization_skips_single_article_clusters(monkeypatch) -> None:
    update = SimpleNamespace(id=100, story_id=1, summary=None, articles=[SimpleNamespace()])

    class FakeStoryRepository:
        def __init__(self, db):
            pass

        def get_latest_update(self, story_id):
            return update if story_id == 1 else None

    monkeypatch.setattr(pipeline, "StoryRepository", FakeStoryRepository)
    monkeypatch.setattr(pipeline, "get_db", lambda: nullcontext(object()))
    monkeypatch.setattr(
        pipeline,
        "run_opencode_news_summary",
        lambda request: pytest.fail("single-article story updates must not call the AI model"),
    )

    pipeline._summarize_stories([1])


@pytest.mark.asyncio
async def test_ingestion_translates_foreign_article_before_saving(monkeypatch) -> None:
    saved = []
    cached_urls = []
    quality_samples_added = []

    class FakeDb:
        def add(self, article):
            saved.append(article)

        def add_all(self, items):
            quality_samples_added.extend(items)

        def refresh(self, article):
            article.id = 42

        def rollback(self):
            pass

        def commit(self):
            pass

    class FakeRepository:
        def __init__(self, db):
            pass

        def get_by_url(self, url):
            return None

        def get_by_hash(self, content_hash):
            return None

        def commit(self):
            pass

    def fake_translate(articles):
        assert articles[0]["original_language"] == "fr"
        return [
            {
                **articles[0],
                "title": "Переведённый заголовок",
                "text": "Первое полное предложение. Второе полное предложение.",
                "summary": "ИИ подготовил краткое содержание переведённой статьи для карточки.",
                "summary_generated_by": "ai",
                "language": "ru",
            }
        ]

    monkeypatch.setattr(ingestion_pipeline.redis_client, "is_url_processed", lambda url: False)
    monkeypatch.setattr(ingestion_pipeline.redis_client, "cache_url", cached_urls.append)
    monkeypatch.setattr(ingestion_pipeline.downloader, "download", lambda url, max_retries: "<html></html>")
    monkeypatch.setattr(
        ingestion_pipeline,
        "extract_content",
        lambda page_html, url: {
            "url": url,
            "title": "Titre français",
            "text": "Texte français complet et suffisamment détaillé pour représenter un article réel, "
            "et non un simple extrait tronqué ou une page d'erreur vide, avec plusieurs phrases.",
            "source": "Exemple",
            "authors": [],
        },
    )
    monkeypatch.setattr(ingestion_pipeline, "detect_language", lambda value: "fr")
    monkeypatch.setattr(ingestion_pipeline, "translate_articles_to_russian", fake_translate)
    monkeypatch.setattr(ingestion_pipeline, "ArticleRepository", FakeRepository)
    monkeypatch.setattr(ingestion_pipeline, "get_db", lambda: nullcontext(FakeDb()))

    result = await ingestion_pipeline.process_articles([{"url": "https://example.fr/news"}])

    assert result[0]["id"] == 42
    assert saved[0].language == "ru"
    assert saved[0].original_language == "fr"
    assert saved[0].summary == "ИИ подготовил краткое содержание переведённой статьи для карточки."
    assert saved[0].summary_generated_by == "ai"
    assert cached_urls == ["https://example.fr/news"]
    # Реальный ingestion-прогон должен сам, без отдельного ручного теста,
    # записать сэмпл качества для этой статьи (домен + успешный исход).
    assert len(quality_samples_added) == 1
    assert quality_samples_added[0].domain == "example.fr"
    assert quality_samples_added[0].outcome == "ok"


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

    async def fake_process_articles(articles, **kwargs):
        if callback := kwargs.get("article_saved_callback"):
            callback(20)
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
    monkeypatch.setattr(pipeline, "_persist_stories", lambda stories, topic_id=None, topic_label=None: [])
    monkeypatch.setattr(pipeline, "_backfill_ai_summaries", lambda topic_id, limit: 0)
    monkeypatch.setattr(pipeline, "_check_source_quality", lambda: None)

    result = await pipeline.run_discovery_cycle(query="demo", topic_id=7, summarize=False)

    assert result["matched_articles"] == 2
    assert set(links) == {(7, 10), (7, 20)}

def test_update_article_importance_respects_auto_demoted_source_types(monkeypatch) -> None:
    """
    Обычный "живой" (не generic-search) source_type, автоматически внесённый
    в auto-demote _check_source_quality'ем, должен получить тот же потолок
    важности 0.35, что и статические GENERIC_SEARCH_SOURCE_TYPES — но только
    когда SOURCE_QUALITY_AUTO_ACTION_ENABLED включён.
    """
    article_a = SimpleNamespace(
        source="Example A", source_type="thenewsapi", url="https://not-a-real-domain.invalid/a", importance_score=0.0
    )
    article_b = SimpleNamespace(
        source="Example B", source_type="thenewsapi", url="https://not-a-real-domain.invalid/b", importance_score=0.0
    )
    story = SimpleNamespace(id=1, articles=[article_a, article_b])

    class FakeStoryRepository:
        def __init__(self, db):
            pass

        def get_by_id(self, story_id):
            return story if story_id == 1 else None

    monkeypatch.setattr(pipeline, "StoryRepository", FakeStoryRepository)
    monkeypatch.setattr(pipeline, "get_db", lambda: nullcontext(SimpleNamespace(commit=lambda: None)))
    monkeypatch.setattr(pipeline.settings, "SOURCE_DOMAIN_ALLOWLIST", "")

    monkeypatch.setattr(pipeline.settings, "SOURCE_QUALITY_AUTO_ACTION_ENABLED", False)
    monkeypatch.setattr(pipeline.redis_client, "get_auto_demoted_source_types", lambda: {"thenewsapi"})
    pipeline._update_article_importance([1])
    assert article_a.importance_score > 0.35  # auto-action выключен — потолок не применяется

    article_a.importance_score = 0.0
    article_b.importance_score = 0.0
    monkeypatch.setattr(pipeline.settings, "SOURCE_QUALITY_AUTO_ACTION_ENABLED", True)
    pipeline._update_article_importance([1])
    assert article_a.importance_score <= 0.35