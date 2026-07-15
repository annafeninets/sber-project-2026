import torch
from sentence_transformers import SentenceTransformer

from app.config.logging import logger
from app.config.settings import settings
from app.storage.redis import redis_client


class EmbeddingModel:
    def __init__(self, model_name: str = settings.EMBEDDING_MODEL):
        self.model_name = model_name
        self.model: SentenceTransformer | None = None

    def _get_model(self) -> SentenceTransformer:
        if self.model is not None:
            return self.model
        logger.info(f"Loading embedding model: {self.model_name}")
        self.model = SentenceTransformer(self.model_name)
        self.model.eval()
        logger.info("Embedding model loaded successfully")
        return self.model

    def get_embedding(self, text: str) -> list[float]:
        """Get embedding with Redis cache"""
        if not text or len(text.strip()) < 10:
            return [0.0] * settings.EMBEDDING_DIMENSION

        text_hash = redis_client.generate_text_hash(text[:2000])

        # Check cache
        cached = redis_client.get_embedding(text_hash)
        if cached:
            return cached

        # Compute embedding
        model = self._get_model()
        with torch.no_grad():
            embedding = model.encode(text, normalize_embeddings=True).tolist()

        if len(embedding) != settings.EMBEDDING_DIMENSION:
            raise ValueError(
                f"Embedding model returned {len(embedding)} dimensions; expected {settings.EMBEDDING_DIMENSION}"
            )

        # Cache
        redis_client.cache_embedding(text_hash, embedding)

        return embedding


embedding_model = EmbeddingModel()
