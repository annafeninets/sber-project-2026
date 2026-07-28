import httpx

from app.config.logging import logger
from app.config.settings import settings
from app.core.enums import SourceType
from app.discovery.base import DiscoverySource


class YouSearchService(DiscoverySource):
    """
    You.com Search API (https://documentation.you.com) — общий веб-поиск, как
    SearchApi/Tavily/Serper/Brave: входит в GENERIC_SEARCH_SOURCE_TYPES, те же
    relevance-фильтр и понижение веса применяются к нему так же, как к
    остальным.
    """

    def __init__(self):
        self.api_key = settings.YOU_API_KEY

    @property
    def source_type(self) -> SourceType:
        return SourceType.YOU

    async def fetch(self, query: str | None = None, limit: int = 20) -> list[dict]:
        if not self.api_key:
            return []
        if not query:
            logger.info("You.com: query не задан, пропускаю (это поисковый источник)")
            return []

        try:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.get(
                    "https://api.ydc-index.io/search",
                    headers={"X-API-Key": self.api_key},
                    params={"query": query, "num_web_results": min(limit, 20)},
                )

            if response.status_code != 200:
                logger.warning(f"You.com error {response.status_code}: {response.text[:200]}")
                return []

            data = response.json()
            articles = []
            for item in data.get("hits", [])[:limit]:
                snippets = item.get("snippets") or []
                articles.append(
                    {
                        "title": item.get("title"),
                        "url": item.get("url"),
                        "text": item.get("description") or (snippets[0] if snippets else ""),
                        "source": "You.com",
                        "published_date": None,
                        "source_type": self.source_type.value,
                    }
                )
            logger.info(f"You.com returned {len(articles)} results for '{query}'")
            return articles
        except Exception as e:
            logger.error(f"You.com exception: {e}")
            return []


you = YouSearchService()
