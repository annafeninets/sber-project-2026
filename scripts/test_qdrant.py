from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

client = QdrantClient("localhost", port=6333)

collection = "articles"

if client.collection_exists(collection):
    client.delete_collection(collection)

client.create_collection(
    collection_name=collection,
    vectors_config=VectorParams(
        size=1024,
        distance=Distance.COSINE
    ),
)

print("Qdrant works!")