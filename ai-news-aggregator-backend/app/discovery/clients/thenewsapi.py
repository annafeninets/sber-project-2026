import httpx

from app.config.logging import logger
from app.config.settings import settings
from app.core.enums import SourceType
from app.discovery.base import DiscoverySource


class TheNewsAPIService(DiscoverySource):
    def __init__(self):
        self.api_key = settings.THENEWSAPI_KEY

    @property
    def source_type(self) -> SourceType:
        return SourceType.THNEWSAPI

    async def fetch(self, query: str | None = None, limit: int = 20):
        # query игнорируется: это фид последних новостей, не поисковой движок
        if not self.api_key:
            return []
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(
                    "https://newsapi.org/v2/everything",
                    params={"q": query or "world news", "sortBy": "publishedAt", "apiKey": self.api_key},
                )
            if resp.status_code == 200:
                data = resp.json()
                articles = []
                for item in data.get("articles", [])[:limit]:
                    articles.append(
                        {
                            "title": item["title"],
                            "url": item["url"],
                            "text": item.get("description", ""),
                            "source": item["source"]["name"],
                            "published_date": item.get("publishedAt"),
                            "source_type": self.source_type.value,
                        }
                    )
                logger.info(f"TheNewsAPI returned {len(articles)} articles")
                return articles
            return []
        except Exception as e:
            logger.error(f"TheNewsAPI error: {e}")
            return []


thenewsapi = TheNewsAPIService()
