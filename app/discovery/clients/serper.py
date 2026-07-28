import httpx

from app.config.logging import logger
from app.config.settings import settings
from app.core.enums import SourceType
from app.discovery.base import DiscoverySource


class SerperService(DiscoverySource):
    def __init__(self):
        self.api_key = settings.SERPER_API_KEY

    @property
    def source_type(self) -> SourceType:
        return SourceType.SERPER

    async def fetch(self, query: str | None = None, limit: int = 20):
        if not self.api_key:
            logger.warning("Serper API key not configured")
            return []
        if not query:
            logger.info("Serper: query не задан, пропускаю (это поисковый источник)")
            return []

        try:
            payload = {"q": query, "num": limit, "gl": "us", "hl": "en", "autocorrect": True}

            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.post(
                    "https://google.serper.dev/search",
                    headers={"X-API-KEY": self.api_key, "Content-Type": "application/json"},
                    json=payload,
                )

            if response.status_code == 200:
                data = response.json()
                articles = []

                # Основные органические результаты
                for item in data.get("organic", [])[:limit]:
                    articles.append(
                        {
                            "title": item.get("title"),
                            "url": item.get("link"),
                            "text": item.get("snippet", ""),
                            "source": "Serper",
                            "published_date": None,
                            "source_type": self.source_type.value,
                        }
                    )

                logger.info(f"Serper returned {len(articles)} results for '{query}'")
                return articles
            else:
                logger.warning(f"Serper error {response.status_code}: {response.text}")
                return []

        except Exception as e:
            logger.error(f"Serper exception: {e}")
            return []


serper = SerperService()
