import redis
import json
from typing import Optional, List
from datetime import datetime
from app.config.settings import settings
from app.config.logging import logger
import hashlib

class DateTimeEncoder(json.JSONEncoder):
    """Custom JSON encoder that handles datetime objects"""
    def default(self, obj):
        if isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)


class RedisClient:
    def __init__(self):
        self.client = redis.Redis(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            db=settings.REDIS_DB,
            password=settings.REDIS_PASSWORD,
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
        )
        self._test_connection()

    def _test_connection(self):
        try:
            self.client.ping()
            logger.info("Redis connected successfully")
        except Exception as e:
            logger.error(f"Redis connection failed: {e}")
            raise

    # URL Cache
    def is_url_processed(self, url: str) -> bool:
        return self.client.exists(f"url:{url}") > 0

    def cache_url(self, url: str, ttl: int = 86400 * 7):  # 7 days
        self.client.setex(f"url:{url}", ttl, "1")

    # Embedding Cache
    def get_embedding(self, text_hash: str) -> Optional[List[float]]:
        key = f"embedding:{text_hash}"
        data = self.client.get(key)
        if data:
            return json.loads(data)
        return None

    def cache_embedding(self, text_hash: str, embedding: List[float], ttl: int = 86400 * 30):
        key = f"embedding:{text_hash}"
        self.client.setex(key, ttl, json.dumps(embedding))

    # Feed Cache
    def get_feed_items(self, feed_key: str) -> List[dict]:
        data = self.client.get(f"feed:{feed_key}")
        if data:
            return json.loads(data)
        return []

    def cache_feed_items(self, feed_key: str, items: List[dict], ttl: int = 3600):
        """Save feed with datetime serialization support"""
        self.client.setex(
            f"feed:{feed_key}", 
            ttl, 
            json.dumps(items, cls=DateTimeEncoder)
        )

    def generate_text_hash(self, text: str) -> str:
        return hashlib.sha256(text.encode('utf-8')).hexdigest()


redis_client = RedisClient()