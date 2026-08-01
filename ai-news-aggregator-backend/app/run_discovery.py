import asyncio
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.config.logging import logger
from app.config.settings import settings
from app.discovery.clients.service import DiscoveryService
from app.storage.postgres import init_db
from app.storage.qdrant import qdrant_client
from app.storage.redis import redis_client


async def run_discovery(limit: int = 80):
    logger.info("=== AI News Aggregator - Discovery Only Mode ===")
    logger.info(f"Environment: {settings.APP_ENV}")

    # 1. Инициализация инфраструктуры
    logger.info("Initializing storage...")
    init_db()

    logger.info("Testing Redis...")
    redis_client.client.ping()
    logger.info("Redis OK")

    logger.info("Testing Qdrant...")
    collections = qdrant_client.client.get_collections()
    logger.info(f"Qdrant collections: {len(collections.collections)}")
    logger.info("Qdrant OK")

    logger.info("Storage infrastructure initialized successfully")

    # 2. Discovery
    logger.info("Running Discovery...")
    discovery = DiscoveryService()
    raw_articles = await discovery.discover(limit=limit)

    logger.info(f"Discovered {len(raw_articles)} unique articles")

    # Показываем примеры
    if raw_articles:
        logger.info("\nSample articles:")
        for i, article in enumerate(raw_articles[:8], 1):
            title = article.get("title", "No title")
            source = article.get("source", "Unknown")
            logger.info(f"  {i:2d}. [{source}] {title[:90]}...")

    return raw_articles


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=80, help="Maximum articles to discover")
    args = parser.parse_args()

    asyncio.run(run_discovery(limit=args.limit))
