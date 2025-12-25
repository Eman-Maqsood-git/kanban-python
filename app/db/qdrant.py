import os
from types import SimpleNamespace

# Provide a safe dummy client so importing the module won't fail when qdrant-client isn't installed
class _DummyClient:
    def upsert(self, *args, **kwargs):
        return None
    def search(self, *args, **kwargs):
        return []
    def delete(self, *args, **kwargs):
        return None
    def get_collection(self, *args, **kwargs):
        raise RuntimeError("qdrant client not available")
    def create_collection(self, *args, **kwargs):
        return None

qdrant = SimpleNamespace(qdrant=_DummyClient())


def connect_qdrant():
    """Connect to Qdrant and ensure the `ideas_vectors` collection exists.
    If qdrant-client isn't installed the function becomes a no-op and the dummy client remains.
    """
    global qdrant
    try:
        from qdrant_client import QdrantClient
        from qdrant_client.http import models as rest_models
    except Exception:
        # leave the dummy client in place
        return

    url = os.environ.get("QDRANT_URL", "http://qdrant:6333")
    client = QdrantClient(url=url)
    qdrant = SimpleNamespace(qdrant=client)

    collection_name = "ideas_vectors"
    vector_size = int(os.environ.get("EMBEDDING_DIM", 384))

    vectors_config = rest_models.VectorParams(size=vector_size, distance=rest_models.Distance.COSINE)

    try:
        # try to get info about collection; if it doesn't exist, create it
        client.get_collection(collection_name=collection_name)
    except Exception:
        try:
            client.create_collection(collection_name=collection_name, vectors_config=vectors_config)
        except Exception:
            pass
