from app.discovery.clients.rss_client import RSSClient
from app.discovery.clients.searchapi import searchapi
from app.discovery.clients.tavily import tavily
from app.discovery.clients.thenewsapi import thenewsapi
from app.discovery.clients.serper import serper
from app.discovery.clients.currents import currents
from app.discovery.clients.mediacloud_source import mediacloud_service
from app.discovery.clients.miniflux import miniflux_service
from app.config.logging import logger


class DiscoveryRegistry:
    """
    Центральный реестр всех источников.
    Легко добавлять/отключать источники.
    """

    def __init__(self):
        self._sources = [
            RSSClient([
                "https://lenta.ru/rss",
                "https://www.rbc.ru/rss/main/",
                "https://feeds.bbci.co.uk/news/rss.xml",
                "https://rss.nytimes.com/services/xml/rss/nyt/World.xml",
            ]),
            searchapi,
            tavily,
            serper,
            thenewsapi,
            currents,
            mediacloud_service,
            miniflux_service,
        ]
        logger.info(f"DiscoveryRegistry initialized with {len(self._sources)} sources")

    def get_sources(self):
        return self._sources

    def get_source_by_type(self, source_type: str):
        """Получить конкретный источник по типу (если нужно)"""
        for source in self._sources:
            if getattr(source, 'source_type', None) and source.source_type.value == source_type:
                return source
        return None