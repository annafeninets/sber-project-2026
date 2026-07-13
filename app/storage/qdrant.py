from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, VectorParams, PointStruct
from typing import List, Dict, Optional
import uuid
import time
from app.config.settings import settings
from app.config.logging import logger

class QdrantStorage:
    def __init__(self):
        self.client = QdrantClient(
            host=settings.QDRANT_HOST,
            port=settings.QDRANT_PORT,
            timeout=20
        )
        self.collection_name = "news_articles"
        self._ensure_collection()

    def _ensure_collection(self):
        try:
            collections = self.client.get_collections().collections
            if not any(c.name == self.collection_name for c in collections):
                self.client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=VectorParams(size=1024, distance=Distance.COSINE),
                )
                logger.info(f"Created Qdrant collection: {self.collection_name}")
            else:
                logger.debug(f"Collection {self.collection_name} already exists")
        except Exception as e:
            logger.error(f"Qdrant error: {e}")

    def add_article(self, vector: List[float], payload: Dict, article_id: Optional[int] = None) -> str:
        point_id = str(uuid.uuid4())
        point = PointStruct(
            id=point_id,
            vector=vector,
            payload={
                **payload,
                "article_id": article_id,
                "timestamp": int(time.time())
            }
        )
        self.client.upsert(
            collection_name=self.collection_name,
            points=[point]
        )
        return point_id

    def search_similar(self, query_vector: List[float], limit: int = 10, score_threshold: float = 0.75):
        results = self.client.search( # type: ignore
            collection_name=self.collection_name,
            query_vector=query_vector,
            limit=limit,
            score_threshold=score_threshold,
        )
        return [hit.model_dump() for hit in results]

qdrant_client = QdrantStorage()