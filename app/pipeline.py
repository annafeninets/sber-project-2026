"""
Единая точка входа в цикл discovery -> ingestion -> embeddings -> Qdrant -> кластеризация.

Используется из трёх мест:
  - CLI (app/main.py, app/run_discovery.py) — фоновый прогон без query
  - API /discovery/search — разовый поиск по запросу пользователя
  - API /discovery/run-topics — плановый прогон по базе топиков
"""
from typing import Optional, Dict, Any, List
import uuid
import asyncio
from app.discovery.clients.service import DiscoveryService
from app.ingestion.pipeline import process_articles
from app.processing.embeddings import embedding_model
from app.processing.clustering import story_builder
from app.storage.qdrant import qdrant_client
from app.storage.postgres import get_db
from app.storage.repositories.topic_repository import TopicRepository
from app.storage.repositories.story_repository import StoryRepository
from app.core.schemas import StoryBase
from pydantic import HttpUrl, ValidationError
from app.config.logging import logger
from app.opencode_runner import (
    OpenCodeError,
    OpenCodeTimeoutError,
    run_opencode_news_summary,
)
from app.schemas import Article, SummarizeNewsRequest

async def run_discovery_cycle(
    query: Optional[str] = None,
    topic_id: Optional[int] = None,
    limit: int = 80,
    summarize: bool = True,
    max_stories_to_summarize: int = 5,
) -> Dict[str, Any]:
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

    for article in processed:
        text = article.get("text", "")[:2000]
        emb = embedding_model.get_embedding(text)
        article["embedding"] = emb

        qdrant_client.add_article(
            vector=emb,
            payload={
                "title": article.get("title"),
                "url": article.get("url"),
                "source": article.get("source"),
                "language": article.get("language"),
            },
            article_id=article.get("id"),
        )

    stories = story_builder.build_stories(processed) if processed else []
    saved_story_ids = _persist_stories(stories, topic_label=query)

    if summarize and saved_story_ids:
        await asyncio.to_thread(_summarize_stories, saved_story_ids, max_stories_to_summarize)

    if topic_id and processed:
        with get_db() as db:
            topic_repo = TopicRepository(db)
            for article in processed:
                article_id = article.get("id")
                if article_id:
                    topic_repo.link_article(topic_id, article_id)
            topic_repo.mark_run(topic_id)

    return {
        "query": query,
        "topic_id": topic_id,
        "discovered": len(raw_articles),
        "new_articles": len(processed),
        "stories": len(stories),
        "saved_story_ids": saved_story_ids,
        "sample_titles": [a.get("title") for a in processed[:5]],
    }


def _persist_stories(stories: List[Dict[str, Any]], topic_label: Optional[str] = None) -> List[int]:
    """
    Сохраняет кластеры, построенные story_builder'ом, в Postgres (Story + StoryArticle).

    Пока что каждый прогон создаёт новые Story "с нуля" — статьи о
    продолжающемся событии из разных прогонов не объединяются в одну историю
    автоматически.
    """
    if not stories:
        return []

    saved_ids: List[int] = []
    with get_db() as db:
        story_repo = StoryRepository(db)
        for story in stories:
            articles = story.get("articles", [])
            if not articles:
                continue

            cluster_id = f"{uuid.uuid4().hex[:16]}"
            db_story = story_repo.create(StoryBase(
                title=story.get("title", "Untitled Story"),
                summary=None,
                topic=topic_label,
                cluster_id=cluster_id,
            ))

            for article in articles:
                article_id = article.get("id")
                if article_id:
                    story_repo.add_article_to_story(db_story.id, article_id)

            saved_ids.append(db_story.id)

    logger.info(f"Persisted {len(saved_ids)} stories to Postgres")
    return saved_ids


def _to_http_url(value: str | None) -> HttpUrl | None:
    """Преобразует строку в HttpUrl или возвращает None."""
    if not value:
        return None
    try:
        return HttpUrl(value)
    except ValidationError:
        return None


def _summarize_stories(story_ids: List[int], max_stories: int = 5, max_articles_per_story: int = 15) -> None:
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

                article_objects.append(Article(
                    title=a.title or "Untitled",
                    url=url,
                    source=a.source or "unknown",
                    published_at=a.published_date.isoformat() if a.published_date else None,
                    language=a.language or "en",
                    description=getattr(a, "description", None),
                    text=getattr(a, "content", None),
                ))

            if not article_objects:
                logger.warning(f"Story {story.id} has no articles with valid URLs, skipping")
                continue

            logger.info(f"Summarizing story {story.id} with {len(article_objects)} articles")

            try:
                request = SummarizeNewsRequest(
                    articles=article_objects,
                    target_language="ru",
                    top_k=5
                )

                summary = run_opencode_news_summary(request)

                story.summary = summary
                db.commit()
                logger.info(f"Story {story.id} summarized successfully")

            except OpenCodeTimeoutError as e:
                logger.error(f"Timeout summarizing story {story.id}: {e}")
                story.summary = f"[Таймаут суммаризации: {str(e)}]"
                db.commit()

            except OpenCodeError as e:
                logger.error(f"OpenCode error summarizing story {story.id}: {e}")
                story.summary = f"[Ошибка суммаризации: {str(e)}]"
                db.commit()

            except Exception as e:
                logger.error(f"Unexpected error summarizing story {story.id}: {e}")

    logger.info("Summarization complete")

async def run_search(query: str, limit: int = 50) -> Dict[str, Any]:
    """
    Поиск по запросу пользователя. Находит существующий топик с таким же query
    (повторный поиск по той же теме копит статьи в один пул) либо создаёт новый.
    """
    with get_db() as db:
        topic_repo = TopicRepository(db)
        topic = topic_repo.get_or_create(query=query, is_system=False)
        topic_id = topic.id

    return await run_discovery_cycle(query=query, topic_id=topic_id, limit=limit)


async def run_topic(topic_id: int, limit: int = 80) -> Dict[str, Any]:
    """Прогон discovery по конкретному топику из базы (например, по кнопке 'обновить')."""
    with get_db() as db:
        topic_repo = TopicRepository(db)
        topic = topic_repo.get_by_id(topic_id)
        if not topic:
            raise ValueError(f"Topic {topic_id} not found")
        query = topic.query

    return await run_discovery_cycle(query=query, topic_id=topic_id, limit=limit)


async def run_all_active_topics(limit_per_topic: int = 50) -> Dict[str, Any]:
    """
    Плановый прогон discovery по всем активным топикам в базе.
    Пока вызывается вручную через API, потом это будет точка
    подключения планировщика (APScheduler/Celery beat), который будет
    дёргать эту функцию.
    """
    with get_db() as db:
        topic_repo = TopicRepository(db)
        topics = list(topic_repo.list_all(only_active=True))

    results: List[Dict[str, Any]] = []
    for topic in topics:
        try:
            result = await run_discovery_cycle(query=topic.query, topic_id=topic.id, limit=limit_per_topic)
            results.append(result)
        except Exception as e:
            logger.error(f"Discovery for topic {topic.id} ({topic.query}) failed: {e}")
            results.append({"topic_id": topic.id, "query": topic.query, "error": str(e)})

    return {"topics_processed": len(topics), "results": results}