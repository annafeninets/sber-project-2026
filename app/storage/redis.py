import hashlib
import json
from datetime import datetime
from typing import Any, cast

import redis

from app.config.logging import logger
from app.config.settings import settings


class DateTimeEncoder(json.JSONEncoder):
    """Custom JSON encoder that handles datetime objects"""

    def default(self, obj: Any) -> Any:
        if isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)


class RedisClient:
    def __init__(self) -> None:
        self.client = redis.Redis(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            db=settings.REDIS_DB,
            password=settings.REDIS_PASSWORD,
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
        )

    def ping(self) -> bool:
        try:
            return bool(self.client.ping())
        except Exception as e:
            logger.error(f"Redis connection failed: {e}")
            raise

    # URL Cache
    def is_url_processed(self, url: str) -> bool:
        return self.client.exists(f"url:{url}") > 0

    def cache_url(self, url: str, ttl: int = 86400 * 7) -> None:  # 7 days
        self.client.setex(f"url:{url}", ttl, "1")

    # Embedding Cache
    def get_embedding(self, text_hash: str) -> list[float] | None:
        key = f"embedding:{text_hash}"
        data = self.client.get(key)
        if data:
            return json.loads(cast(str, data))
        return None

    def cache_embedding(self, text_hash: str, embedding: list[float], ttl: int = 86400 * 30) -> None:
        key = f"embedding:{text_hash}"
        self.client.setex(key, ttl, json.dumps(embedding))

    # Feed Cache
    def get_feed_items(self, feed_key: str) -> list[dict]:
        data = self.client.get(f"feed:{feed_key}")
        if data:
            return json.loads(cast(str, data))
        return []

    def cache_feed_items(self, feed_key: str, items: list[dict], ttl: int = 3600) -> None:
        """Save feed with datetime serialization support"""
        self.client.setex(f"feed:{feed_key}", ttl, json.dumps(items, cls=DateTimeEncoder))

    def generate_text_hash(self, text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    # Manual topic collection locks. Celery workers remove the lock on finish.
    def acquire_topic_job(self, topic_id: int, task_id: str, ttl: int) -> bool:
        return bool(self.client.set(f"topic-job:{topic_id}", task_id, nx=True, ex=ttl))

    def get_topic_job(self, topic_id: int) -> str | None:
        key = f"topic-job:{topic_id}"
        data = self.client.get(key)
        if data is not None:
            return cast(str, data)
        return None

    def release_topic_job(self, topic_id: int, task_id: str) -> None:
        key = f"topic-job:{topic_id}"
        with self.client.pipeline() as pipe:
            while True:
                try:
                    pipe.watch(key)
                    if pipe.get(key) != task_id:
                        pipe.unwatch()
                        return
                    pipe.multi()
                    pipe.delete(key)
                    pipe.execute()
                    return
                except redis.WatchError:
                    continue

    # Троттлинг периодической проверки накопленной статистики качества
    # источников — без него каждый
    # обычный прогон discovery заново пересчитывал бы и логировал то же самое
    # об одних и тех же давно известных проблемных источниках.
    def try_acquire_quality_check_lock(self, ttl: int) -> bool:
        return bool(self.client.set("source-quality-check:lock", "1", nx=True, ex=ttl))


redis_client = RedisClient()