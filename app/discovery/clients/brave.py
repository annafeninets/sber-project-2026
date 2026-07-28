import httpx

from app.config.logging import logger
from app.config.settings import settings
from app.core.enums import SourceType
from app.discovery.base import DiscoverySource


class BraveSearchService(DiscoverySource):
    """
    Brave Search API (https://api.search.brave.com/app/documentation/web-search) —
    общий веб-поиск, как SearchApi/Tavily/Serper: находит что угодно
    похожее на запрос без гарантии тематической близости, поэтому входит в
    GENERIC_SEARCH_SOURCE_TYPES (relevance-фильтр и понижение веса
    применяются к нему так же, как к остальным трём).
    """

    def __init__(self):
        self.api_key = settings.BRAVE_API_KEY

    @property
    def source_type(self) -> SourceType:
        return SourceType.BRAVE

    async def fetch(self, query: str | None = None, limit: int = 20) -> list[dict]:
        if not self.api_key:
            return []
        if not query:
            logger.info("Brave Search: query не задан, пропускаю (это поисковый источник)")
            return []

        try:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.get(
                    "https://api.search.brave.com/res/v1/web/search",
                    headers={
                        "Accept": "application/json",
                        "Accept-Encoding": "gzip",
                        "X-Subscription-Token": self.api_key,
                    },
                    params={
                        "q": query,
                        # API отдаёт максимум 20 результатов за страницу.
                        "count": min(limit, 20),
                        "search_lang": "ru",
                        "country": "all",
                        "freshness": "pw",  # past week — только относительно свежее для discovery
                    },
                )

            if response.status_code != 200:
                logger.warning(f"Brave Search error {response.status_code}: {response.text[:200]}")
                return []

            data = response.json()
            articles = []
            for item in data.get("web", {}).get("results", [])[:limit]:
                articles.append(
                    {
                        "title": item.get("title"),
                        "url": item.get("url"),
                        "text": item.get("description", ""),
                        "source": "Brave Search",
                        # Brave отдаёт относительное "age" (например "3 days ago"),
                        # не ISO-дату - строгой published_date у него нет.
                        "published_date": None,
                        "source_type": self.source_type.value,
                    }
                )
            logger.info(f"Brave Search returned {len(articles)} results for '{query}'")
            return articles
        except Exception as e:
            logger.error(f"Brave Search exception: {e}")
            return []


brave = BraveSearchService()
