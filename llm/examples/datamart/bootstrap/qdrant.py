"""Prepare the empty named vector used by the demo's dense retrieval fallback."""

import os

from qdrant_client import QdrantClient, models

collection = os.environ["QDRANT_COLLECTION"]
dimension = int(os.environ["EMBED_DIM"])
if dimension <= 0:
    raise ValueError("EMBED_DIM must be a positive integer")

client = QdrantClient(host="qdrant", port=6333)
try:
    if not client.collection_exists(collection):
        client.create_collection(
            collection_name=collection,
            vectors_config={"dense": models.VectorParams(size=dimension, distance=models.Distance.COSINE)},
        )

    vectors = client.get_collection(collection).config.params.vectors
    dense = vectors.get("dense") if isinstance(vectors, dict) else None
    if dense is None or dense.size != dimension or dense.distance != models.Distance.COSINE:
        raise ValueError(f"{collection}: expected named dense cosine vector with dimension {dimension}")
finally:
    client.close()
