from sentence_transformers import SentenceTransformer
import torch
from typing import List
from app.storage.redis import redis_client
from app.config.logging import logger

class EmbeddingModel:
    def __init__(self, model_name: str = "BAAI/bge-m3"):
        self.model_name = model_name
        logger.info(f"Loading embedding model: {model_name}")
        self.model = SentenceTransformer(model_name)
        self.model.eval()
        logger.info("Embedding model loaded successfully")

    def get_embedding(self, text: str) -> List[float]:
        """Get embedding with Redis cache"""
        if not text or len(text.strip()) < 10:
            return [0.0] * 1024

        text_hash = redis_client.generate_text_hash(text[:2000])

        # Check cache
        cached = redis_client.get_embedding(text_hash)
        if cached:
            return cached

        # Compute embedding
        with torch.no_grad():
            embedding = self.model.encode(text, normalize_embeddings=True).tolist()

        # Cache
        redis_client.cache_embedding(text_hash, embedding)

        return embedding

embedding_model = EmbeddingModel()