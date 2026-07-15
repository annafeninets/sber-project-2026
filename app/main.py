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
from app.storage.postgres import get_db
from app.storage.repositories.story_repository import StoryRepository
        

async def async_main(summarize: bool = True):
    logger.info("Starting News Aggregator")
    logger.info(f"Environment: {settings.APP_ENV}")
    logger.info(f"Summarization: {'ON' if summarize else 'OFF'}")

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
    result = await run_discovery_cycle(
        query=None, 
        limit=50,
        summarize=summarize
    )

    logger.info(f"Discovered {result['discovered']} articles, saved {result['new_articles']} new")
    logger.info(f"Built {result['stories']} stories")
    
    if summarize and result.get('saved_story_ids'):
        logger.info("Stories were summarized")
        
        with get_db() as db:
            story_repo = StoryRepository(db)
            for story_id in result['saved_story_ids'][:2]:
                story = story_repo.get_by_id(story_id)
                if story and story.summary:
                    logger.info(f"Story {story_id} summary: {story.summary[:150]}...")

    if result["sample_titles"]:
        logger.info(f"Sample: {result['sample_titles'][0]}")

    logger.info("News Aggregator cycle completed successfully!")


def main():
    summarize = True
    if len(sys.argv) > 1:
        if sys.argv[1] in ['--no-summarize', '--no-summary']:
            summarize = False
        elif sys.argv[1] in ['--help', '-h']:
            print("Usage: python app/main.py [--no-summarize] [--help]")
            print("  --no-summarize  - Disable story summarization")
            print("  --help          - Show this help")
            return
    
    asyncio.run(async_main(summarize))


if __name__ == "__main__":
    main()
