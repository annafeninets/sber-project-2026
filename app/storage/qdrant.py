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
            host=settings.QDRANT_HOST,
            port=settings.QDRANT_PORT,
            api_key=settings.QDRANT_API_KEY,
            timeout=20,
            # The compatibility probe performs a network request during module
            # import. It delayed every API process and test run when Qdrant was
            # still starting, while the health endpoint already verifies the
            # real connection explicitly.
            check_compatibility=False,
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
        return self.add_articles([{"vector": vector, "payload": payload, "article_id": article_id}])[0]

    def add_articles(self, articles: list[dict]) -> list[str]:
        """Upsert an article batch with one Qdrant request."""
        if not articles:
            return []
        self._ensure_collection()
        timestamp = int(time.time())
        point_ids = [str(uuid.uuid4()) for _ in articles]
        points = [
            PointStruct(
                id=point_id,
                vector=article["vector"],
                payload={**article["payload"], "article_id": article.get("article_id"), "timestamp": timestamp},
            )
            for point_id, article in zip(point_ids, articles, strict=True)
        ]
        self.client.upsert(collection_name=self.collection_name, points=points)
        return point_ids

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
