import time
import uuid
from threading import Lock

from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, PointStruct, VectorParams

from app.config.logging import logger
from app.config.settings import settings


class QdrantStorage:
    def __init__(self):
        self.client = QdrantClient(
            host=settings.QDRANT_HOST, port=settings.QDRANT_PORT, api_key=settings.QDRANT_API_KEY, timeout=20
        )
        self.collection_name = settings.QDRANT_COLLECTION
        self._collection_ready = False
        self._collection_lock = Lock()

    def _ensure_collection(self):
        if self._collection_ready:
            return
        with self._collection_lock:
            if self._collection_ready:
                return
            collections = self.client.get_collections().collections
            if not any(c.name == self.collection_name for c in collections):
                self.client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=VectorParams(
                        size=settings.EMBEDDING_DIMENSION,
                        distance=Distance.COSINE,
                    ),
                )
                logger.info(f"Created Qdrant collection: {self.collection_name}")
            self._collection_ready = True

    def ping(self) -> bool:
        self.client.get_collections()
        return True

    def add_article(self, vector: list[float], payload: dict, article_id: int | None = None) -> str:
        self._ensure_collection()
        point_id = str(uuid.uuid4())
        point = PointStruct(
            id=point_id, vector=vector, payload={**payload, "article_id": article_id, "timestamp": int(time.time())}
        )
        self.client.upsert(collection_name=self.collection_name, points=[point])
        return point_id

    def search_similar(self, query_vector: list[float], limit: int = 10, score_threshold: float = 0.75):
        self._ensure_collection()
        results = self.client.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            limit=limit,
            score_threshold=score_threshold,
        )
        return [hit.model_dump() for hit in results.points]


qdrant_client = QdrantStorage()
