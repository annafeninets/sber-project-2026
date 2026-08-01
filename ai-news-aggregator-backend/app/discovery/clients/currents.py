import httpx

from app.config.logging import logger
from app.config.settings import settings
from app.core.enums import SourceType
from app.discovery.base import DiscoverySource


class CurrentsAPIService(DiscoverySource):
    """
    Источник новостей CurrentsAPI (https://currentsapi.services).
    Используется стабильный /v1/latest-news эндпоинт.
    """

    def __init__(self):
        self.api_key = settings.CURRENTS_API_KEY

    @property
    def source_type(self) -> SourceType:
        return SourceType.CURRENTS

    async def fetch(self, query: str | None = None, limit: int = 30) -> list[dict]:
        # query игнорируется: /v1/latest-news отдаёт общий фид, а не поиск
        if not self.api_key:
            return []
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.get(
                    "https://api.currentsapi.services/v1/latest-news",
                    params={
                        "apiKey": self.api_key,
                        "page_size": min(limit, 20),
                    },
                )
            if response.status_code == 200:
                data = response.json()
                articles = []
                for item in data.get("news", [])[:limit]:
                    articles.append(
                        {
                            "title": item.get("title"),
                            "url": item.get("url"),
                            "text": item.get("description", ""),
                            "source": "CurrentsAPI",
                            "published_date": item.get("published"),
                            "source_type": self.source_type.value,
                        }
                    )
                logger.info(f"CurrentsAPI returned {len(articles)} articles")
                return articles
            else:
                logger.warning(f"CurrentsAPI error: {response.status_code} {response.text[:200]}")
                return []
        except Exception as e:
            logger.error(f"CurrentsAPI exception: {e}")
            return []


currents = CurrentsAPIService()
