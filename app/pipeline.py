"""
Единая точка входа в цикл discovery -> ingestion -> embeddings -> Qdrant -> кластеризация.

Используется из трёх мест:
  - CLI (app/main.py, app/run_discovery.py) — фоновый прогон без query
  - API /discovery/search — разовый поиск по запросу пользователя
  - API /discovery/run-topics — плановый прогон по базе топиков
"""

import asyncio
import uuid
from datetime import datetime, timedelta
from typing import Any

from pydantic import HttpUrl, ValidationError

from app.config.logging import logger
from app.config.settings import settings
from app.core.models import Story
from app.core.schemas import StoryBase
from app.discovery.clients.service import DiscoveryService
from app.ingestion.pipeline import process_articles
from app.opencode_runner import (
    OpenCodeError,
    OpenCodeTimeoutError,
    run_opencode_news_summary,
)
from app.processing import story_linker
from app.processing.clustering import story_builder
from app.processing.embeddings import embedding_model
from app.schemas import Article, SummarizeNewsRequest
from app.storage.postgres import get_db
from app.storage.qdrant import qdrant_client
from app.storage.repositories.article_repository import ArticleRepository
from app.storage.repositories.story_repository import StoryRepository
from app.storage.repositories.topic_repository import TopicRepository


async def run_discovery_cycle(
    query: str | None = None,
    topic_id: int | None = None,
    limit: int = 80,
    summarize: bool = True,
    max_stories_to_summarize: int = 5,
) -> dict[str, Any]:
    """
    Один полный проход пайплайна. topic_id, если передан, привязывает найденные статьи к топику.

    max_stories_to_summarize ограничивает число историй, которые реально уходят
    в OpenCode за один прогон (каждый вызов — отдельный subprocess до 180 сек).
    Без этого лимита прогон с десятками историй растягивается на часы.
    Саммаризируются самые крупные кластеры (больше статей = вероятнее реальное
    событие, а не случайный синглтон).
    """
    discovery = DiscoveryService()
    raw_articles = await discovery.discover(query=query, limit=limit)
    logger.info(
        f"Discovered {len(raw_articles)} raw articles" + (f" for query='{query}'" if query else " (background mode)")
    )

    processed = await process_articles(raw_articles)

    matched_article_ids: set[int] = {article["id"] for article in processed if article.get("id")}
    if topic_id:
        with get_db() as db:
            article_repo = ArticleRepository(db)
            topic_repo = TopicRepository(db)
            for raw_article in raw_articles:
                url = raw_article.get("url")
                existing = article_repo.get_by_url(url) if url else None
                if existing and existing.language == "ru":
                    matched_article_ids.add(existing.id)
            for article_id in matched_article_ids:
                topic_repo.link_article(topic_id, article_id)

    indexed_articles = await asyncio.to_thread(_index_articles, processed)
    indexed_ids = {article["id"] for article in indexed_articles if article.get("id")}
    await asyncio.to_thread(_repair_pending_embeddings, indexed_ids)

    stories = story_builder.build_stories(indexed_articles) if indexed_articles else []
    saved_story_ids = _persist_stories(stories, topic_label=query)

    if summarize and saved_story_ids:
        await asyncio.to_thread(_summarize_stories, saved_story_ids, max_stories_to_summarize)

    if topic_id:
        with get_db() as db:
            topic_repo = TopicRepository(db)
            topic_repo.mark_run(topic_id)

    return {
        "query": query,
        "topic_id": topic_id,
        "discovered": len(raw_articles),
        "new_articles": len(processed),
        "matched_articles": len(matched_article_ids),
        "indexed_articles": len(indexed_articles),
        "stories": len(stories),
        "saved_story_ids": saved_story_ids,
        "sample_titles": [a.get("title") for a in processed[:5]],
    }


def _index_articles(articles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    indexed = []
    for article in articles:
        article_id = article.get("id")
        try:
            embedding = embedding_model.get_embedding(article.get("text", "")[:2000])
            point_id = qdrant_client.add_article(
                vector=embedding,
                payload={
                    "title": article.get("title"),
                    "url": article.get("url"),
                    "source": article.get("source"),
                    "language": article.get("language"),
                    "original_language": article.get("original_language"),
                },
                article_id=article_id,
            )
            if article_id:
                with get_db() as db:
                    ArticleRepository(db).update_embedding(article_id, point_id)
            article["embedding"] = embedding
            indexed.append(article)
        except Exception as exc:
            logger.exception(f"Failed to index article {article_id}: {exc}")
    return indexed


def _repair_pending_embeddings(skip_ids: set[int], limit: int = 50) -> None:
    """Retry articles left in Postgres after a previous Qdrant/model failure."""
    with get_db() as db:
        repo = ArticleRepository(db)
        pending = [article for article in repo.list_without_embedding(limit=limit) if article.id not in skip_ids]
        for article in pending:
            try:
                embedding = embedding_model.get_embedding((article.content or "")[:2000])
                point_id = qdrant_client.add_article(
                    vector=embedding,
                    payload={
                        "title": article.title,
                        "url": article.url,
                        "source": article.source,
                        "language": article.language,
                        "original_language": article.original_language,
                    },
                    article_id=article.id,
                )
                repo.update_embedding(article.id, point_id)
                logger.info(f"Repaired Qdrant index for article {article.id}")
            except Exception as exc:
                logger.warning(f"Could not repair article {article.id}: {exc}")


def _persist_stories(stories: list[dict[str, Any]], topic_label: str | None = None) -> list[int]:
    """
    Сохраняет кластеры, построенные story_builder'ом, в Postgres (Story + StoryArticle).

    Сквозной story-tracking между прогонами: прежде чем создать новую Story,
    каждый новый кластер сверяется по косинусной близости centroid'а его
    эмбеддингов с centroid'ами уже существующих, недавно обновлявшихся Story
    (см. app.processing.story_linker и STORY_MATCH_* в настройках). Если
    находится достаточно похожая история — статьи добавляются в неё (и её
    centroid пересчитывается), а не создают отдельную запись. Так статья про
    продолжающееся событие, пришедшая в другом прогоне discovery (например,
    завтра), пополняет ту же Story, а не порождает дубликат.

    Если STORY_MATCH_ENABLED выключен или для кластера не нашлось эмбеддингов
    (не должно происходить в норме, но не должно и падать) — поведение
    полностью совпадает со старым: каждый кластер становится новой Story.
    """
    if not stories:
        return []

    saved_ids: list[int] = []
    with get_db() as db:
        story_repo = StoryRepository(db)

        candidates: list[Story] = []
        if settings.STORY_MATCH_ENABLED:
            cutoff = datetime.utcnow() - timedelta(days=settings.STORY_MATCH_LOOKBACK_DAYS)
            candidates = list(story_repo.list_recent_with_centroid(cutoff))

        for story in stories:
            articles = story.get("articles", [])
            if not articles:
                continue

            cluster_embeddings = [a["embedding"] for a in articles if a.get("embedding") is not None]
            centroid = story_linker.compute_centroid(cluster_embeddings)

            matched_story = (
                story_linker.find_matching_story(
                    candidates,
                    centroid,
                    similarity_threshold=settings.STORY_MATCH_SIMILARITY_THRESHOLD,
                )
                if centroid is not None
                else None
            )

            if matched_story:
                added = 0
                for article in articles:
                    article_id = article.get("id")
                    if article_id and not story_repo.has_article(matched_story.id, article_id):
                        story_repo.add_article_to_story(matched_story.id, article_id)
                        added += 1

                merged_centroid, merged_count = story_linker.merge_centroid(
                    matched_story.centroid_embedding, matched_story.article_count, cluster_embeddings
                )
                story_repo.update_centroid(matched_story, merged_centroid, merged_count)

                logger.info(
                    f"Merged {added} new article(s) into existing story {matched_story.id} "
                    "(cross-run story continuation, not a new cluster)"
                )
                saved_ids.append(matched_story.id)
                continue

            cluster_id = f"{uuid.uuid4().hex[:16]}"
            db_story = story_repo.create(
                StoryBase(
                    title=story.get("title", "Untitled Story"),
                    summary=None,
                    topic=topic_label,
                    cluster_id=cluster_id,
                )
            )

            for article in articles:
                article_id = article.get("id")
                if article_id:
                    story_repo.add_article_to_story(db_story.id, article_id)

            if centroid is not None:
                story_repo.set_centroid(db_story, centroid, len(cluster_embeddings))
                # Доступна как кандидат для дальнейших кластеров этого же
                # прогона — редкий случай, когда DBSCAN не смог объединить их
                # сам, но по смыслу они всё же про одно и то же событие.
                candidates.append(db_story)

            saved_ids.append(db_story.id)

    unique_saved_ids = list(dict.fromkeys(saved_ids))
    logger.info(f"Persisted/updated {len(unique_saved_ids)} unique stories in Postgres")
    return unique_saved_ids


def _to_http_url(value: str | None) -> HttpUrl | None:
    """Преобразует строку в HttpUrl или возвращает None."""
    if not value:
        return None
    try:
        return HttpUrl(value)
    except ValidationError:
        return None


def _summarize_stories(story_ids: list[int], max_stories: int = 5, max_articles_per_story: int = 15) -> None:
    """
    Генерирует суммаризацию для историй через OpenCode.

    Синхронная функция — вызывается через asyncio.to_thread, чтобы не блокировать
    event loop на время последовательных subprocess-вызовов OpenCode.

    Саммаризируются не все story_ids, а только первые max_stories по размеру
    кластера (сортировка по количеству статей, по убыванию) — иначе прогон с
    десятками историй растягивается на часы (каждый вызов OpenCode — до 180 сек).
    """
    if not story_ids:
        return

    with get_db() as db:
        story_repo = StoryRepository(db)

        stories = [s for s in (story_repo.get_by_id(sid) for sid in story_ids) if s is not None]
        stories.sort(key=lambda s: len(s.articles), reverse=True)
        stories = stories[:max_stories]

        for story in stories:
            articles = story.articles[:max_articles_per_story]
            if not articles:
                continue

            article_objects = []
            for a in articles:
                url = _to_http_url(a.url)
                if not url:
                    continue

                article_objects.append(
                    Article(
                        title=a.title or "Untitled",
                        url=url,
                        source=a.source or "unknown",
                        published_at=a.published_date.isoformat() if a.published_date else None,
                        language=a.language or "en",
                        description=getattr(a, "description", None),
                        text=getattr(a, "content", None),
                    )
                )

            if not article_objects:
                logger.warning(f"Story {story.id} has no articles with valid URLs, skipping")
                continue

            logger.info(f"Summarizing story {story.id} with {len(article_objects)} articles")

            try:
                request = SummarizeNewsRequest(articles=article_objects, target_language="ru", top_k=5)

                summary = run_opencode_news_summary(request)

                story.summary = summary
                db.commit()
                logger.info(f"Story {story.id} summarized successfully")

            except OpenCodeTimeoutError as e:
                logger.error(f"Timeout summarizing story {story.id}: {e}")

            except OpenCodeError as e:
                logger.error(f"OpenCode error summarizing story {story.id}: {e}")

            except Exception as e:
                logger.error(f"Unexpected error summarizing story {story.id}: {e}")

    logger.info("Summarization complete")


async def run_search(query: str, limit: int = 50, summarize: bool = True) -> dict[str, Any]:
    """
    Поиск по запросу пользователя. Находит существующий топик с таким же query
    (повторный поиск по той же теме копит статьи в один пул) либо создаёт новый.

    summarize=True по умолчанию: пользователь, который явно что-то ищет, ждёт
    готовое саммари истории, а не только сырые статьи. Раньше здесь был
    захардкожен summarize=False — пользовательский поиск и ручной прогон
    топика (run_topic) вообще переставали суммаризировать свои истории.
    """
    with get_db() as db:
        topic_repo = TopicRepository(db)
        topic = topic_repo.get_or_create(query=query, is_system=False)
        topic_id = topic.id

    return await run_discovery_cycle(query=query, topic_id=topic_id, limit=limit, summarize=summarize)


async def run_topic(topic_id: int, limit: int = 80, summarize: bool = True) -> dict[str, Any]:
    """Прогон discovery по конкретному топику из базы (например, по кнопке 'обновить')."""
    with get_db() as db:
        topic_repo = TopicRepository(db)
        topic = topic_repo.get_by_id(topic_id)
        if not topic:
            raise ValueError(f"Topic {topic_id} not found")
        query = topic.query

    return await run_discovery_cycle(query=query, topic_id=topic_id, limit=limit, summarize=summarize)


async def run_all_active_topics(limit_per_topic: int = 50) -> dict[str, Any]:
    """
    Плановый прогон discovery по всем активным топикам в базе.
    Пока вызывается вручную через API, потом это будет точка
    подключения планировщика (APScheduler/Celery beat), который будет
    дёргать эту функцию.
    """
    with get_db() as db:
        topic_repo = TopicRepository(db)
        topics = list(topic_repo.list_all(only_active=True))

    results: list[dict[str, Any]] = []
    for topic in topics:
        try:
            result = await run_discovery_cycle(query=topic.query, topic_id=topic.id, limit=limit_per_topic)
            results.append(result)
        except Exception as e:
            logger.error(f"Discovery for topic {topic.id} ({topic.query}) failed: {e}")
            results.append({"topic_id": topic.id, "query": topic.query, "error": str(e)})

    return {"topics_processed": len(topics), "results": results}