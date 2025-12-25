import os
import random
from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct, VectorParams, Distance

QDRANT_URL = os.getenv("QDRANT_URL", "http://qdrant:6333")
client = QdrantClient(url=QDRANT_URL)
COLLECTION_NAME = "ideas_collection"

def init_qdrant():
    try:
        client.get_collection(COLLECTION_NAME)
    except:
        client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(size=384, distance=Distance.COSINE)
        )

def get_embedding(text: str):
    # Mock embedding for demo speed
    random.seed(len(text))
    return [random.random() for _ in range(384)]

def upsert_idea_vector(idea_id: str, title: str, description: str):
    text = f"{title} {description}"
    # Use hash of ID for integer ID requirement in Qdrant (simplification)
    int_id = int(str(int(idea_id, 16))[:10])
    client.upsert(
        collection_name=COLLECTION_NAME,
        points=[PointStruct(id=int_id, vector=get_embedding(text), payload={"title": title, "desc": description})]
    )

def search_similar_ideas(query: str):
    return client.search(collection_name=COLLECTION_NAME, query_vector=get_embedding(query), limit=5)