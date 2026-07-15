import asyncio
from datetime import datetime, timedelta

import mediacloud.api

from app.config.logging import logger
from app.config.settings import settings
from app.core.enums import SourceType
from app.discovery.base import DiscoverySource


class MediaCloudSource(DiscoverySource):
    def __init__(self):
        self.api_key = settings.MEDIACLOUD_API_KEY
        self.collection_ids = settings.mediacloud_collection_id_list
        self._client = None

    @property
    def source_type(self) -> SourceType:
        return SourceType.MEDIACLOUD

    def _get_client(self):
        if self._client is None:
            self._client = mediacloud.api.SearchApi(self.api_key)
        return self._client

    async def fetch(self, limit: int = 30, query: str | None = None) -> list[dict]:
        if not self.api_key or not self.collection_ids:
            logger.warning("MediaCloud: API key or collection_ids not set")
            return []

        try:
            client = self._get_client()
            end_date = datetime.utcnow().date()
            start_date = end_date - timedelta(days=2)

            search_query = query or "*"

            stories, _ = await asyncio.to_thread(
                client.story_list,
                search_query,
                start_date,
                end_date,
                collection_ids=self.collection_ids,
            )

            articles = []
            for story in stories[:limit]:
                articles.append(
                    {
                        "title": story.get("title"),
                        "url": story.get("url"),
                        "text": story.get("description", ""),
                        "source": story.get("media_name", "MediaCloud"),
                        "published_date": story.get("publish_date"),
                        "source_type": self.source_type.value,
                    }
                )

            logger.info(f"MediaCloudSource → {len(articles)} stories")
            return articles

        except Exception as e:
            logger.error(f"MediaCloudSource error: {e}")
            return []


mediacloud_service = MediaCloudSource()
