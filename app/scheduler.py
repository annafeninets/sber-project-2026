"""
Планировщик для автоматического прогона discovery по активным топикам.

Используется AsyncIOScheduler (не BackgroundScheduler) намеренно: FastAPI/uvicorn
уже крутит event loop, и AsyncIOScheduler планирует корутины прямо в нём, без
отдельных потоков — run_all_active_topics можно передавать как есть, без
обёрток asyncio.run().
"""
import asyncio

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.config.logging import logger
from app.config.settings import settings
from app.digest_generator import generate_all_scheduled_digests
from app.pipeline import run_all_active_topics

scheduler = AsyncIOScheduler()

JOB_ID = "run_all_active_topics"
MORNING_DIGEST_JOB_ID = "generate_morning_digests"
EVENING_DIGEST_JOB_ID = "generate_evening_digest"


async def _scheduled_discovery_run() -> None:
    logger.info("Scheduled discovery run starting...")
    try:
        result = await run_all_active_topics(limit_per_topic=50)
        logger.info(
            f"Scheduled discovery run finished: {result['topics_processed']} topics processed"
        )
    except Exception as e:
        logger.error(f"Scheduled discovery run failed: {e}")


async def _scheduled_morning_digests() -> None:
    """Утренний дайджест + дневные тематические (политика/экономика) и недельный AI-дайджест — все вместе, одним утренним прогоном."""
    logger.info("Scheduled morning digests starting...")
    try:
        result = await asyncio.to_thread(
            generate_all_scheduled_digests,
            ["morning", "politics_daily", "economy_daily", "ai_weekly"],
        )
        logger.info(f"Scheduled morning digests finished: {result}")
    except Exception as e:
        logger.error(f"Scheduled morning digests failed: {e}")


async def _scheduled_evening_digest() -> None:
    logger.info("Scheduled evening digest starting...")
    try:
        result = await asyncio.to_thread(generate_all_scheduled_digests, ["evening"])
        logger.info(f"Scheduled evening digest finished: {result}")
    except Exception as e:
        logger.error(f"Scheduled evening digest failed: {e}")


def start_scheduler() -> None:
    if not settings.ENABLE_SCHEDULER:
        logger.info("Scheduler disabled via ENABLE_SCHEDULER=False")
        return

    if scheduler.running:
        return

    scheduler.add_job(
        _scheduled_discovery_run,
        trigger="interval",
        hours=settings.DISCOVERY_SCHEDULE_HOURS,
        id=JOB_ID,
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )

    if settings.DIGEST_GENERATION_ENABLED:
        scheduler.add_job(
            _scheduled_morning_digests,
            trigger="cron",
            hour=settings.DIGEST_MORNING_HOUR,
            minute=0,
            id=MORNING_DIGEST_JOB_ID,
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        scheduler.add_job(
            _scheduled_evening_digest,
            trigger="cron",
            hour=settings.DIGEST_EVENING_HOUR,
            minute=0,
            id=EVENING_DIGEST_JOB_ID,
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )

    scheduler.start()
    logger.info(f"Scheduler started: discovery every {settings.DISCOVERY_SCHEDULE_HOURS}h")


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")