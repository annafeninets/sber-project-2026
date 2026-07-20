import asyncio
from urllib.parse import urlparse

from app.config.logging import logger
from app.config.settings import settings
from app.discovery.clients.currents import currents
from app.discovery.clients.mediacloud_source import mediacloud_service
from app.discovery.clients.miniflux import miniflux_service
from app.discovery.clients.rss_client import RSSClient
from app.discovery.clients.searchapi import searchapi
from app.discovery.clients.serper import serper
from app.discovery.clients.tavily import tavily
from app.discovery.clients.thenewsapi import thenewsapi

SOURCE_TIMEOUT_SECONDS = 30


def _domain_of(url: str) -> str:
    try:
        return urlparse(url).netloc.lower().removeprefix("www.")
    except ValueError:
        return ""


class DiscoveryService:
    def __init__(self):
        self.sources = [
            RSSClient(
                [
                    "https://lenta.ru/rss",
                    "https://www.rbc.ru/rss/main/",
                    "https://feeds.bbci.co.uk/news/rss.xml",
                    "https://rss.nytimes.com/services/xml/rss/nyt/World.xml",
                ]
            ),
            searchapi,
            tavily,
            serper,
            thenewsapi,
            currents,
            mediacloud_service,
            miniflux_service,
        ]

    async def discover(self, query: str | None = None, limit: int = 200) -> list[dict]:
        """
        Централизованная точка входа в discovery.

        query=None  -> "фоновый" режим: только источники-фиды отдают последние
                        новости, поисковые движки (SearchApi/Tavily/Serper) себя
                        пропускают, MediaCloud использует wildcard "*".
        query="..." -> целевой поиск по теме/запросу: поисковые движки реально
                        ищут по нему, фиды по-прежнему просто отдают последнее.
        """

        async def fetch_source(source):
            try:
                source_name = getattr(source, "source_type", type(source).__name__)
                async with asyncio.timeout(SOURCE_TIMEOUT_SECONDS):
                    articles = await source.fetch(query=query, limit=35)
                return source_name, articles
            except TimeoutError:
                source_name = getattr(source, "source_type", type(source).__name__)
                logger.warning(f"Source {source_name} timed out after {SOURCE_TIMEOUT_SECONDS} seconds")
                return source_name, []
            except Exception as e:
                source_name = type(source).__name__
                logger.warning(f"Source {source_name} failed: {e}")
                return source_name, []

        fetched = await asyncio.gather(*(fetch_source(source) for source in self.sources))
        denylist = settings.source_domain_denylist_set
        all_articles = []
        seen_urls = set()
        for source_name, articles in fetched:
            added = 0
            denied = 0
            for article in articles:
                url = article.get("url")
                if not url or url in seen_urls:
                    continue
                if denylist and _domain_of(url) in denylist:
                    denied += 1
                    continue
                seen_urls.add(url)
                all_articles.append(article)
                added += 1
            denied_note = f", skipped {denied} denylisted" if denied else ""
            logger.info(
                f"Source {source_name} contributed {added} unique articles"
                f" (total fetched: {len(articles)}{denied_note})"
            )

        logger.info(f"Total unique articles discovered: {len(all_articles)}")
        return all_articles[:limit]