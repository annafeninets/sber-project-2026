import httpx

from app.config.logging import logger
from app.config.settings import settings
from app.core.enums import SourceType
from app.discovery.base import DiscoverySource


class MinifluxService(DiscoverySource):
    """
    Источник новостей Miniflux (self-hosted RSS-ридер). Надо ещё донастроить
    """

    def __init__(self):
        self.base_url = settings.MINIFLUX_BASE_URL
        self.api_key = settings.MINIFLUX_API_KEY

    @property
    def source_type(self) -> SourceType:
        return SourceType.MINIFLUX

    async def fetch(self, query: str | None = None, limit: int = 50) -> list[dict]:
        # query игнорируется: Miniflux отдаёт непрочитанные записи из RSS-подписок, а не поиск
        if not self.base_url or not self.api_key:
            return []
        try:
            base = self.base_url.rstrip("/")
            if base.endswith("/v1"):
                base = base[:-3].rstrip("/")
            url = f"{base}/v1/entries"
            headers = {"X-Auth-Token": self.api_key}
            params = {
                "status": "unread",
                "limit": limit,
                "order": "published_at",
                "direction": "desc",
            }
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.get(url, headers=headers, params=params)
            if response.status_code == 200:
                data = response.json()
                articles = []
                for entry in data.get("entries", []):
                    feed = entry.get("feed") or {}
                    articles.append(
                        {
                            "title": entry.get("title"),
                            "url": entry.get("url"),
                            "text": entry.get("content", ""),
                            "source": feed.get("title", "Miniflux"),
                            "published_date": entry.get("published_at"),
                            "source_type": self.source_type.value,
                        }
                    )
                logger.info(f"Miniflux returned {len(articles)} entries")
                return articles
            else:
                logger.warning(f"Miniflux error: {response.status_code} {response.text[:200]}")
                return []
        except Exception as e:
            logger.error(f"Miniflux exception: {e}")
            return []


miniflux_service = MinifluxService()
