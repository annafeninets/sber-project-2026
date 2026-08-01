import httpx

from app.config.logging import logger
from app.config.settings import settings
from app.core.enums import SourceType
from app.discovery.base import DiscoverySource


class TavilyService(DiscoverySource):
    def __init__(self):
        self.api_key = settings.TAVILY_API_KEY

    @property
    def source_type(self) -> SourceType:
        return SourceType.TAVILY

    async def fetch(self, query: str | None = None, limit: int = 15):
        if not self.api_key:
            return []
        if not query:
            logger.info("Tavily: query не задан, пропускаю (это поисковый источник)")
            return []
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.post(
                    "https://api.tavily.com/search",
                    json={
                        "api_key": self.api_key,
                        "query": query,
                        "search_depth": "basic",
                        "max_results": limit,
                        "include_answer": False,
                    },
                )
            if response.status_code == 200:
                data = response.json()
                articles = []
                for item in data.get("results", []):
                    articles.append(
                        {
                            "title": item["title"],
                            "url": item["url"],
                            "text": item.get("content", ""),
                            "source": "Tavily",
                            "published_date": None,
                            "source_type": self.source_type.value,
                        }
                    )
                logger.info(f"Tavily returned {len(articles)} results")
                return articles
            else:
                logger.warning(f"Tavily error: {response.status_code}")
                return []
        except Exception as e:
            logger.error(f"Tavily exception: {e}")
            return []


tavily = TavilyService()
