import asyncio
import math
from datetime import datetime
from time import mktime, struct_time
from typing import Any, cast
from urllib.parse import parse_qs, quote_plus, urlparse

import feedparser
import httpx

from app.config.logging import logger
from app.core.enums import SourceType
from app.discovery.base import DiscoverySource
from app.storage.redis import redis_client


class RSSClient(DiscoverySource):
    def __init__(self, feed_urls: list[str]):
        self.feed_urls = feed_urls

    @property
    def source_type(self) -> SourceType:
        return SourceType.RSS

    async def fetch(self, query: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        all_entries: list[dict[str, Any]] = []
        feed_urls = self.feed_urls
        if query and query.strip():
            encoded_query = quote_plus(query.strip())
            markets = (("ru-RU", "ru"), ("en-US", "en"), ("fr-FR", "fr"), ("de-DE", "de"))
            feed_urls = [
                f"https://www.bing.com/news/search?q={encoded_query}&format=rss&mkt={market}&setlang={language}"
                for market, language in markets
            ]

        per_feed_limit = max(1, math.ceil(limit / max(1, len(feed_urls))))

        async with httpx.AsyncClient(
            timeout=httpx.Timeout(15.0),
            follow_redirects=True,
            headers={"User-Agent": "ai-news-aggregator/0.1"},
        ) as client:
            for url in feed_urls:
                cache_key = f"feed:{url}"
                cached = redis_client.get_feed_items(cache_key)

                if cached:
                    logger.info(f"Using cached feed for {url}")
                    all_entries.extend(cached)
                    continue

                try:
                    response = await client.get(url)
                    response.raise_for_status()
                    feed = await asyncio.to_thread(feedparser.parse, response.content)
                    source = getattr(getattr(feed, "feed", None), "title", url)
                    entries = [
                        _normalize_entry(entry, source, self.source_type) for entry in feed.entries[:per_feed_limit]
                    ]

                    redis_client.cache_feed_items(cache_key, entries)
                    all_entries.extend(entries)
                    logger.info(f"Fetched {len(entries)} items from {url}")
                except Exception as exc:
                    logger.error(f"Failed to fetch RSS {url}: {exc}")

        return all_entries[:limit]


def _normalize_entry(entry: Any, source: str, source_type: SourceType) -> dict[str, Any]:
    entry_source = getattr(entry, "source", None)
    entry_source_title = getattr(entry, "news_source", None) or getattr(entry_source, "title", None)
    return {
        "url": _unwrap_bing_news_url(getattr(entry, "link", None)),
        "title": getattr(entry, "title", ""),
        "source": entry_source_title or source,
        "published_date": _published_datetime(entry),
        "summary": getattr(entry, "summary", None),
        "source_type": source_type.value,
    }


def _unwrap_bing_news_url(value: str | None) -> str | None:
    if not value:
        return value
    parsed = urlparse(value)
    if parsed.netloc.lower() not in {"bing.com", "www.bing.com"} or parsed.path != "/news/apiclick.aspx":
        return value
    target = parse_qs(parsed.query).get("url", [None])[0]
    return target or value


def _published_datetime(entry: Any) -> datetime | None:
    time_value = getattr(entry, "published_parsed", None) or getattr(entry, "updated_parsed", None)
    if time_value:
        parsed = _datetime_from_time_value(time_value)
        if parsed is not None:
            return parsed

    date_value = getattr(entry, "published", None)
    if not isinstance(date_value, str):
        return None

    for date_format in (
        "%a, %d %b %Y %H:%M:%S %Z",
        "%a, %d %b %Y %H:%M:%S",
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%d %H:%M:%S",
    ):
        try:
            return datetime.strptime(date_value.strip(), date_format)
        except ValueError:
            continue
    return None


def _datetime_from_time_value(time_value: Any) -> datetime | None:
    try:
        if isinstance(time_value, struct_time):
            return datetime.fromtimestamp(mktime(time_value))

        values = [int(value) if isinstance(value, (int, float)) else 0 for value in time_value[:9]]
        values.extend([0] * (9 - len(values)))
        time_tuple = cast("tuple[int, int, int, int, int, int, int, int, int]", tuple(values))
        return datetime.fromtimestamp(mktime(time_tuple))
    except (OverflowError, TypeError, ValueError):
        pass

    try:
        values = [int(value) if isinstance(value, (int, float)) else 1 for value in time_value[:6]]
        if len(values) < 3:
            return None
        year, month, day = values[:3]
        hour, minute, second = (values[3:] + [0, 0, 0])[:3]
        return datetime(year, month, day, hour, minute, second)
    except (OverflowError, TypeError, ValueError):
        return None
