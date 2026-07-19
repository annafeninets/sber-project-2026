"""Celery worker for explicitly requested, long-running collection jobs.

There is intentionally no Celery Beat schedule: news collection starts only
after an API request or an explicit CLI invocation.
"""

import asyncio

from celery import Celery

from app.config.logging import logger
from app.config.settings import settings
from app.pipeline import run_all_active_topics, run_topic
from app.storage.redis import redis_client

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
)


@celery_app.task(bind=True, name="news.run_topic")
def run_topic_task(self, topic_id: int, limit: int = 20) -> dict:
    task_id = self.request.id

    def report(phase: str, progress: int, message: str) -> None:
        self.update_state(
            state="PROGRESS",
            meta={"phase": phase, "progress": progress, "message": message},
        )

    try:
        report("starting", 1, "Задача принята worker")
        return asyncio.run(run_topic(topic_id=topic_id, limit=limit, progress_callback=report))
    finally:
        redis_client.release_topic_job(topic_id, task_id)


@celery_app.task(name="news.run_all_active_topics")
def run_all_topics_task(limit_per_topic: int = 50) -> dict:
    logger.info("Starting an explicitly requested collection for all active topics")
    return asyncio.run(run_all_active_topics(limit_per_topic=limit_per_topic))
