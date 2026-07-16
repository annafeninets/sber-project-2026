import asyncio

import pytest

from app.discovery.clients import rss_client, service
from app.discovery.clients.rss_client import RSSClient
from app.discovery.clients.service import DiscoveryService


@pytest.mark.asyncio
async def test_rss_client_downloads_feed_with_http_timeout(monkeypatch) -> None:
    feed_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><title>Example feed</title><item>
    <title>Example news</title><link>https://example.com/news</link>
    <pubDate>Wed, 15 Jul 2026 03:00:00 GMT</pubDate><description>Summary</description>
    </item></channel></rss>"""

    class FakeResponse:
        content = feed_xml

        def raise_for_status(self) -> None:
            return None

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url):
            assert url == "https://example.com/feed.xml"
            return FakeResponse()

    monkeypatch.setattr(rss_client.httpx, "AsyncClient", lambda **kwargs: FakeClient())
    monkeypatch.setattr(rss_client.redis_client, "get_feed_items", lambda key: None)
    monkeypatch.setattr(rss_client.redis_client, "cache_feed_items", lambda key, entries: None)

    articles = await RSSClient(["https://example.com/feed.xml"]).fetch(limit=5)

    assert len(articles) == 1
    assert articles[0]["title"] == "Example news"
    assert articles[0]["url"] == "https://example.com/news"
    assert articles[0]["published_date"].year == 2026


@pytest.mark.asyncio
async def test_discovery_source_timeout_does_not_block_other_sources(monkeypatch) -> None:
    class SlowSource:
        async def fetch(self, query=None, limit=35):
            await asyncio.sleep(1)
            return [{"url": "https://example.com/late"}]

    discovery = DiscoveryService.__new__(DiscoveryService)
    discovery.sources = [SlowSource()]
    monkeypatch.setattr(service, "SOURCE_TIMEOUT_SECONDS", 0.01)
    monkeypatch.setattr(service.redis_client, "is_url_processed", lambda url: False)

    assert await discovery.discover(limit=5) == []
