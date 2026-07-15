import asyncio
import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config.logging import logger
from app.config.settings import settings
from app.pipeline import run_discovery_cycle
from app.storage.postgres import init_db
from app.storage.qdrant import qdrant_client
from app.storage.redis import redis_client


async def async_main():
    logger.info("Starting News Aggregator")
    logger.info(f"Environment: {settings.APP_ENV}")

    # 1. Infrastructure
    init_db()

    logger.info("Testing Redis...")
    redis_client.client.ping()
    logger.info("Redis OK")

    logger.info("Testing Qdrant...")
    collections = qdrant_client.client.get_collections()
    logger.info(f"Qdrant collections: {len(collections.collections)}")

    logger.info("Storage infrastructure initialized successfully")

    logger.info("Running background discovery cycle (no query)...")
    result = await run_discovery_cycle(query=None, limit=50)

    logger.info(f"Discovered {result['discovered']} articles, saved {result['new_articles']} new")
    logger.info(f"Built {result['stories']} stories")

    if result["sample_titles"]:
        logger.info(f"Sample: {result['sample_titles'][0]}")

    logger.info("News Aggregator cycle completed successfully!")


def main():
    asyncio.run(async_main())


if __name__ == "__main__":
    main()
