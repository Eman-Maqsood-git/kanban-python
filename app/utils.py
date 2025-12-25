import os

# Try to load a real sentence-transformers model, but fall back to a lightweight deterministic
# hash-based embedding so tests and lightweight runs don't require large dependencies.
try:
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')

    def embed_text(text: str):
        return model.encode(text).tolist()
except Exception:
    import hashlib

    def _hash_embed(text: str, dim: int = int(os.environ.get("EMBEDDING_DIM", 8))):
        # deterministic pseudo-embedding based on SHA256.
        h = hashlib.sha256(text.encode('utf-8')).digest()
        out = []
        for i in range(dim):
            b = h[i % len(h)]
            # scale to -1..1
            out.append((b / 255.0) * 2.0 - 1.0)
        return out

    def embed_text(text: str):
        return _hash_embed(text)
