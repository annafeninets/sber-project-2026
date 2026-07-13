import feedparser
from typing import List, Dict, Any, cast, Optional
from datetime import datetime
from time import mktime, struct_time
from app.discovery.base import DiscoverySource
from app.core.enums import SourceType
from app.config.logging import logger
from app.storage.redis import redis_client


class RSSClient(DiscoverySource):
    def __init__(self, feed_urls: List[str]):
        self.feed_urls = feed_urls

    @property
    def source_type(self) -> SourceType:
        return SourceType.RSS

    async def fetch(self, query: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        # query игнорируется: список RSS-фидов фиксирован
        all_entries: List[Dict[str, Any]] = []

        for url in self.feed_urls:
            cache_key = f"feed:{url}"
            cached = redis_client.get_feed_items(cache_key)

            if cached:
                logger.info(f"Using cached feed for {url}")
                all_entries.extend(cached)
                continue

            try:
                feed = feedparser.parse(url)
                entries: List[Dict[str, Any]] = []

                for entry in feed.entries[:limit]:
                    published: datetime | None = None

                    time_struct = None
                    if hasattr(entry, 'published_parsed') and entry.published_parsed:
                        time_struct = entry.published_parsed
                    elif hasattr(entry, 'updated_parsed') and entry.updated_parsed:
                        time_struct = entry.updated_parsed

                    if time_struct:
                        try:
                            if isinstance(time_struct, struct_time):
                                published = datetime.fromtimestamp(mktime(time_struct))
                            else:
                                time_list: list[int] = []
                                for val in time_struct[:9]:
                                    if isinstance(val, (int, float)):
                                        time_list.append(int(val))
                                    else:
                                        time_list.append(0)
                                while len(time_list) < 9:
                                    time_list.append(0)

                                time_tuple = cast(
                                    "tuple[int, int, int, int, int, int, int, int, int]",
                                    tuple(time_list)
                                )
                                published = datetime.fromtimestamp(mktime(time_tuple))
                        except Exception:
                            pass

                        if not published and isinstance(time_struct, (tuple, list)):
                            try:
                                clean: list[int] = []
                                for val in time_struct[:6]:
                                    if isinstance(val, (int, float)):
                                        clean.append(int(val))
                                    else:
                                        clean.append(1)  
                                
                                if len(clean) >= 3:  
                                    y, m, d = clean[0], clean[1], clean[2]
                                    h = clean[3] if len(clean) > 3 else 0
                                    min_ = clean[4] if len(clean) > 4 else 0
                                    s = clean[5] if len(clean) > 5 else 0
                                    published = datetime(y, m, d, h, min_, s)
                            except Exception:
                                pass

                    if not published and hasattr(entry, 'published') and isinstance(entry.published, str):
                        date_str = str(entry.published).strip()
                        formats = [
                            "%a, %d %b %Y %H:%M:%S %Z",
                            "%a, %d %b %Y %H:%M:%S",
                            "%Y-%m-%dT%H:%M:%SZ",
                            "%Y-%m-%d %H:%M:%S",
                        ]
                        for fmt in formats:
                            try:
                                published = datetime.strptime(date_str, fmt)
                                break
                            except Exception:
                                continue

                    article: Dict[str, Any] = {
                        "url": getattr(entry, "link", None),
                        "title": getattr(entry, "title", ""),
                        "source": getattr(getattr(feed, "feed", None), "title", url),
                        "published_date": published,
                        "summary": getattr(entry, "summary", None),
                        "source_type": self.source_type.value,
                    }
                    entries.append(article)

                # Кэширование
                redis_client.cache_feed_items(cache_key, entries)
                all_entries.extend(entries)
                logger.info(f"Fetched {len(entries)} items from {url}")

            except Exception as e:
                logger.error(f"Failed to fetch RSS {url}: {e}")

        return all_entries[:limit]