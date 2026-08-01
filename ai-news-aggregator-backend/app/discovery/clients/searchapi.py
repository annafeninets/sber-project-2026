import requests
from typing import List, Dict, Optional
from app.config.settings import settings
from app.config.logging import logger
from app.discovery.base import DiscoverySource
from app.core.enums import SourceType


class SearchApiSource(DiscoverySource):
    def __init__(self):
        self.api_key = settings.SEARCHAPI_API_KEY

    @property
    def source_type(self) -> SourceType:
        return SourceType.SEARCHAPI

    async def fetch(self, limit: int = 15, query: Optional[str] = None) -> List[Dict]:
        if not self.api_key:
            return []

        try:
            search_query = query or "новости Россия"
            resp = requests.get(
                "https://www.searchapi.io/api/v1/search",
                params={
                    "api_key": self.api_key,
                    "engine": "google",
                    "q": search_query,
                    "num": limit,
                    "gl": "ru",
                    "hl": "ru"
                },
                timeout=15
            )

            if resp.status_code != 200:
                return []

            data = resp.json()
            articles = []
            for item in data.get("organic_results", [])[:limit]:
                articles.append({
                    "title": item.get("title"),
                    "url": item.get("link"),
                    "text": item.get("snippet", ""),
                    "source": "SearchApi.io",
                    "published_date": None,
                    "source_type": self.source_type.value,
                })
            logger.info(f"SearchApiSource → {len(articles)} results for '{search_query}'")
            return articles
        except Exception as e:
            logger.error(f"SearchApiSource error: {e}")
            return []
searchapi = SearchApiSource()