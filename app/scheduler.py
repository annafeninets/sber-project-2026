"""
Планировщик для автоматического прогона discovery по активным топикам.

Используется AsyncIOScheduler (не BackgroundScheduler) намеренно: FastAPI/uvicorn
уже крутит event loop, и AsyncIOScheduler планирует корутины прямо в нём, без
отдельных потоков — run_all_active_topics можно передавать как есть, без
обёрток asyncio.run().

Подключается через lifespan в app/api/main.py: старт при поднятии приложения,
остановка при shutdown.
"""
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from app.pipeline import run_all_active_topics
from app.config.settings import settings
from app.config.logging import logger

scheduler = AsyncIOScheduler()

JOB_ID = "run_all_active_topics"


async def _scheduled_discovery_run() -> None:
    logger.info("Scheduled discovery run starting...")
    try:
        result = await run_all_active_topics(limit_per_topic=50)
        logger.info(
            f"Scheduled discovery run finished: {result['topics_processed']} topics processed"
        )
    except Exception as e:
        logger.error(f"Scheduled discovery run failed: {e}")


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
    scheduler.start()
    logger.info(f"Scheduler started: discovery every {settings.DISCOVERY_SCHEDULE_HOURS}h")


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")