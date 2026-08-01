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
    # This test verifies translation/persistence, not the real ML enrichment
    # models. Loading KeyBERT and spaCy here makes the unit suite download and
    # initialise production models and can stall an otherwise isolated test.
    monkeypatch.setattr(ingestion_pipeline.settings, "ARTICLE_ENRICHMENT_ENABLED", False)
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


@pytest.mark.asyncio
async def test_fast_collection_returns_before_semantic_indexing(monkeypatch) -> None:
    links: list[tuple[int, int]] = []

    class FakeDiscovery:
        async def discover(self, query=None, limit=80):
            return [{"url": "https://example.com/new"}]

    class FakeArticleRepository:
        def __init__(self, db):
            pass

        def get_by_url(self, url):
            return SimpleNamespace(id=20, language="ru")

    class FakeTopicRepository:
        def __init__(self, db):
            pass

        def link_article(self, topic_id, article_id):
            links.append((topic_id, article_id))

        def mark_run(self, topic_id):
            pass

    async def fake_process_articles(articles, **kwargs):
        assert kwargs["enrich_articles"] is False
        kwargs["article_saved_callback"](20)
        kwargs["ai_batch_callback"]([{"url": "https://example.com/new"}, {"url": "https://example.com/foreign"}])
        return [{"id": 20, "title": "Новая статья", "summary_generated_by": "ai"}]

    monkeypatch.setattr(pipeline, "DiscoveryService", FakeDiscovery)
    monkeypatch.setattr(pipeline, "ArticleRepository", FakeArticleRepository)
    monkeypatch.setattr(pipeline, "TopicRepository", FakeTopicRepository)
    monkeypatch.setattr(pipeline, "get_db", lambda: nullcontext(object()))
    monkeypatch.setattr(pipeline, "process_articles", fake_process_articles)
    monkeypatch.setattr(
        pipeline,
        "_index_articles",
        lambda articles: pytest.fail("semantic indexing must be deferred"),
    )

    result = await pipeline.run_discovery_cycle(
        query="demo",
        topic_id=7,
        defer_semantic_processing=True,
        ai_batch_callback=lambda batch: None,
    )

    assert result["article_ids"] == [20]
    assert result["semantic_processing"] == "queued"
    assert result["pending_ai_articles"] == 2
    assert result["ai_summaries"] == 1
    assert (7, 20) in links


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


# --------------------------------------------------------------------------
# app.pipeline._repair_pending_embeddings — батчит эмбеддинг/Qdrant так же,
# как _index_articles, вместо одного вызова каждой модели на статью.
# --------------------------------------------------------------------------


class FakeArticleRepositoryForRepair:
    def __init__(self, db):
        pass

    def list_without_embedding(self, limit=100):
        return self.pending

    def update_embedding(self, article_id, embedding_id):
        self.updated.append((article_id, embedding_id))


def _install_repair_fakes(monkeypatch, pending, update_embedding_side_effect=None):
    FakeArticleRepositoryForRepair.pending = pending
    FakeArticleRepositoryForRepair.updated = []
    if update_embedding_side_effect:
        FakeArticleRepositoryForRepair.update_embedding = update_embedding_side_effect
    monkeypatch.setattr(pipeline, "ArticleRepository", FakeArticleRepositoryForRepair)
    monkeypatch.setattr(pipeline, "get_db", lambda: nullcontext(object()))
    return FakeArticleRepositoryForRepair


def test_repair_pending_embeddings_batches_model_and_qdrant_calls(monkeypatch) -> None:
    pending = [
        SimpleNamespace(
            id=1,
            content="Текст первой статьи",
            title="Первая",
            url="u1",
            source="s",
            language="ru",
            original_language="ru",
        ),
        SimpleNamespace(
            id=2,
            content="Текст второй статьи",
            title="Вторая",
            url="u2",
            source="s",
            language="ru",
            original_language="ru",
        ),
    ]
    repo_cls = _install_repair_fakes(monkeypatch, pending)

    embeddings_calls = []
    qdrant_calls = []
    monkeypatch.setattr(
        pipeline,
        "embedding_model",
        SimpleNamespace(get_embeddings=lambda texts: embeddings_calls.append(texts) or [[0.1], [0.2]]),
    )
    monkeypatch.setattr(
        pipeline,
        "qdrant_client",
        SimpleNamespace(add_articles=lambda batch: qdrant_calls.append(batch) or ["point-1", "point-2"]),
    )

    pipeline._repair_pending_embeddings(skip_ids=set())

    assert len(embeddings_calls) == 1  # один вызов модели на весь батч, не два
    assert embeddings_calls[0] == ["Текст первой статьи", "Текст второй статьи"]
    assert len(qdrant_calls) == 1  # один вызов Qdrant на весь батч, не два
    assert [item["article_id"] for item in qdrant_calls[0]] == [1, 2]
    assert repo_cls.updated == [(1, "point-1"), (2, "point-2")]


def test_repair_pending_embeddings_respects_skip_ids(monkeypatch) -> None:
    pending = [
        SimpleNamespace(id=1, content="текст", title="t", url="u1", source="s", language="ru", original_language="ru"),
        SimpleNamespace(id=2, content="текст", title="t", url="u2", source="s", language="ru", original_language="ru"),
    ]
    repo_cls = _install_repair_fakes(monkeypatch, pending)
    monkeypatch.setattr(
        pipeline, "embedding_model", SimpleNamespace(get_embeddings=lambda texts: [[0.1] for _ in texts])
    )
    monkeypatch.setattr(
        pipeline, "qdrant_client", SimpleNamespace(add_articles=lambda batch: [f"p{i}" for i in range(len(batch))])
    )

    pipeline._repair_pending_embeddings(skip_ids={1})

    assert [article_id for article_id, _ in repo_cls.updated] == [2]


def test_repair_pending_embeddings_does_nothing_when_no_pending_articles(monkeypatch) -> None:
    _install_repair_fakes(monkeypatch, pending=[])

    def exploding(*args, **kwargs):
        raise AssertionError("model/Qdrant must not be called when there is nothing to repair")

    monkeypatch.setattr(pipeline, "embedding_model", SimpleNamespace(get_embeddings=exploding))
    monkeypatch.setattr(pipeline, "qdrant_client", SimpleNamespace(add_articles=exploding))

    pipeline._repair_pending_embeddings(skip_ids=set())  # не должно упасть


def test_repair_pending_embeddings_swallows_whole_batch_failure(monkeypatch) -> None:
    """Если упал сам батч-вызов (эмбеддинг или Qdrant), функция не падает — статьи просто попадут в следующий вызов."""
    pending = [
        SimpleNamespace(id=1, content="текст", title="t", url="u1", source="s", language="ru", original_language="ru")
    ]
    repo_cls = _install_repair_fakes(monkeypatch, pending)

    def broken_get_embeddings(texts):
        raise RuntimeError("model not loaded")

    monkeypatch.setattr(pipeline, "embedding_model", SimpleNamespace(get_embeddings=broken_get_embeddings))
    monkeypatch.setattr(pipeline, "qdrant_client", SimpleNamespace(add_articles=lambda batch: ["p1"]))

    pipeline._repair_pending_embeddings(skip_ids=set())  # не должно упасть

    assert repo_cls.updated == []


def test_repair_pending_embeddings_continues_after_one_articles_update_fails(monkeypatch) -> None:
    """Батч посчитан один раз, но запись в Postgres — всё ещё по статье; падение на одной не должно останавливать остальные."""
    pending = [
        SimpleNamespace(id=1, content="текст", title="t", url="u1", source="s", language="ru", original_language="ru"),
        SimpleNamespace(id=2, content="текст", title="t", url="u2", source="s", language="ru", original_language="ru"),
    ]

    def flaky_update_embedding(self, article_id, embedding_id):
        if article_id == 1:
            raise RuntimeError("db write failed")
        self.updated.append((article_id, embedding_id))

    repo_cls = _install_repair_fakes(monkeypatch, pending, update_embedding_side_effect=flaky_update_embedding)
    monkeypatch.setattr(
        pipeline, "embedding_model", SimpleNamespace(get_embeddings=lambda texts: [[0.1] for _ in texts])
    )
    monkeypatch.setattr(pipeline, "qdrant_client", SimpleNamespace(add_articles=lambda batch: ["p1", "p2"]))

    pipeline._repair_pending_embeddings(skip_ids=set())

    assert repo_cls.updated == [(2, "p2")]
