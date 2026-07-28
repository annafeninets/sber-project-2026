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

    def get_sentence_transformer(self) -> SentenceTransformer:
        """
        Доступ к уже загруженной модели для переиспользования сторонними
        библиотеками, которые сами не хотят возиться с
        нашим кэшем в Redis — так BGE-M3 не грузится в память дважды.
        """
        return self._get_model()

    def get_embedding(self, text: str) -> list[float]:
        """Get embedding with Redis cache"""
        return self.get_embeddings([text])[0]

    def get_embeddings(self, texts: list[str]) -> list[list[float]]:
        """Resolve cached vectors and encode all cache misses in one model batch."""
        if not texts:
            return []

        zero = [0.0] * settings.EMBEDDING_DIMENSION
        results: list[list[float] | None] = [None] * len(texts)
        pending_indices: list[int] = []
        pending_hashes: list[str] = []
        pending_texts: list[str] = []

        for index, value in enumerate(texts):
            text = (value or "")[:2000]
            if len(text.strip()) < 10:
                results[index] = list(zero)
                continue
            text_hash = redis_client.generate_text_hash(text)
            cached = redis_client.get_embedding(text_hash)
            if cached:
                results[index] = cached
                continue
            pending_indices.append(index)
            pending_hashes.append(text_hash)
            pending_texts.append(text)

        if pending_texts:
            model = self._get_model()
            with torch.no_grad():
                encoded = model.encode(
                    pending_texts,
                    batch_size=min(8, len(pending_texts)),
                    normalize_embeddings=True,
                ).tolist()  # type: ignore
            for index, text_hash, embedding in zip(pending_indices, pending_hashes, encoded, strict=True):
                if len(embedding) != settings.EMBEDDING_DIMENSION:
                    raise ValueError(
                        f"Embedding model returned {len(embedding)} dimensions; expected {settings.EMBEDDING_DIMENSION}"
                    )
                results[index] = embedding
                redis_client.cache_embedding(text_hash, embedding)

        return [embedding if embedding is not None else list(zero) for embedding in results]


embedding_model = EmbeddingModel()
