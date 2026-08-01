"""Celery worker for explicitly requested, long-running collection jobs.

There is intentionally no Celery Beat schedule: news collection starts only
after an API request or an explicit CLI invocation.
"""

import asyncio

from celery import Celery

from app.config.logging import logger
from app.config.settings import settings
from app.ingestion.pipeline import persist_localized_articles
from app.pipeline import postprocess_topic_articles, run_all_active_topics, run_topic
from app.storage.postgres import get_db
from app.storage.redis import redis_client
from app.storage.repositories.topic_repository import TopicRepository
from app.translation import translate_articles_to_russian

celery_app = Celery(
    "ai-news-aggregator",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    result_expires=86400,
    broker_connection_retry_on_startup=True,
    timezone="UTC",
    task_routes={
        "news.run_topic": {"queue": "collection"},
        "news.run_all_active_topics": {"queue": "collection"},
        "news.localize_articles": {"queue": "ai"},
        "news.postprocess_topic": {"queue": "semantic"},
    },
)


@celery_app.task(bind=True, name="news.run_topic")
def run_topic_task(self, topic_id: int, limit: int = 20) -> dict:
    task_id = self.request.id

    def report(phase: str, progress: int, message: str) -> None:
        # Progress callbacks can run inside ``asyncio.to_thread``. Celery's
        # request context is thread-local, so ``self.update_state()`` without
        # an explicit id sees ``request.id=None`` in that thread and raises.
        # Capture the id once in the task thread and always pass it explicitly.
        if not task_id:
            logger.warning("Cannot publish collection progress: Celery task id is missing")
            return
        self.update_state(
            task_id=task_id,
            state="PROGRESS",
            meta={"phase": phase, "progress": progress, "message": message},
        )

    try:
        report("starting", 1, "Задача принята worker")
        ai_task_ids: list[str] = []

        def queue_ai_batch(batch: list[dict]) -> None:
            task = celery_app.send_task("news.localize_articles", args=[topic_id, batch])
            ai_task_ids.append(task.id)

        result = asyncio.run(
            run_topic(
                topic_id=topic_id,
                limit=limit,
                progress_callback=report,
                defer_semantic_processing=True,
                ai_batch_callback=queue_ai_batch,
            )
        )
        result["ai_task_ids"] = ai_task_ids
        article_ids = result.get("article_ids") or []
        if article_ids and not result.get("pending_ai_articles"):
            celery_app.send_task(
                "news.postprocess_topic",
                args=[topic_id, article_ids, result.get("query")],
            )
        return result
    finally:
        redis_client.release_topic_job(topic_id, task_id)


@celery_app.task(name="news.run_all_active_topics")
def run_all_topics_task(limit_per_topic: int = 50) -> dict:
    logger.info("Starting an explicitly requested collection for all active topics")
    return asyncio.run(run_all_active_topics(limit_per_topic=limit_per_topic))


@celery_app.task(name="news.localize_articles")
def localize_articles_task(topic_id: int, articles: list[dict]) -> dict:
    """Translate and summarize one small batch without blocking collection."""
    logger.info(f"Starting unified AI processing for {len(articles)} article(s)")
    localized = translate_articles_to_russian(articles)

    def link_article(article_id: int) -> None:
        with get_db() as db:
            TopicRepository(db).link_article(topic_id, article_id)

    persisted = persist_localized_articles(localized, article_saved_callback=link_article)
    article_ids = [article["id"] for article in persisted if article.get("id")]
    if article_ids:
        celery_app.send_task("news.postprocess_topic", args=[topic_id, article_ids])
    return {"topic_id": topic_id, "articles": len(article_ids)}


@celery_app.task(name="news.postprocess_topic", ignore_result=True)
def postprocess_topic_task(topic_id: int, article_ids: list[int], query: str | None = None) -> dict:
    logger.info(f"Starting deferred semantic processing for {len(article_ids)} article(s)")
    return postprocess_topic_articles(topic_id=topic_id, article_ids=article_ids, query=query)
