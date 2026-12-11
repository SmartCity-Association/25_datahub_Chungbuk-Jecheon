"""Dense and sparse embedding clients.

Uses the OpenAI-compatible API for dense embeddings — works with both
the public OpenAI API and self-hosted vLLM.  Set
``OPENAI_EMBED_BASE_URL`` to point at vLLM; leave it empty to hit
``api.openai.com``.
"""

from __future__ import annotations

from app.config import settings
from app.telemetry import telemetry


@telemetry.observed(
    "ingest_worker.embedding.dense_batch",
    metadata=lambda texts: {"batch_size": len(texts)},
    model=lambda texts: settings.openai_embed_model,
    input_payload=lambda texts: {"batch_size": len(texts)},
)
def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed *texts* via the OpenAI-compatible embeddings endpoint."""
    from openai import OpenAI

    api_key = settings.openai_api_key
    if not api_key:
        if settings.openai_embed_base_url:
            api_key = "no-key"
        else:
            raise ValueError(
                "OPENAI_API_KEY is required when using the public OpenAI API. "
                "Set OPENAI_EMBED_BASE_URL for self-hosted vLLM."
            )

    client = OpenAI(
        api_key=api_key,
        base_url=settings.openai_embed_base_url or None,
        timeout=settings.http_timeout,
    )
    response = client.embeddings.create(
        model=settings.openai_embed_model,
        input=texts,
    )
    embeddings = [item.embedding for item in response.data]
    if len(embeddings) != len(texts):
        raise ValueError(f"Embedding count mismatch: got {len(embeddings)}, expected {len(texts)}")
    return embeddings


def encode_sparse(text: str, *, model_name: str) -> tuple[list[int], list[float]]:
    return encode_sparse_texts([text], model_name=model_name)[0]


@telemetry.observed(
    "ingest_worker.embedding.sparse_batch",
    metadata=lambda texts, *, model_name: {"batch_size": len(texts)},
    model=lambda texts, *, model_name: model_name,
    input_payload=lambda texts, *, model_name: {"batch_size": len(texts)},
)
def encode_sparse_texts(texts: list[str], *, model_name: str) -> list[tuple[list[int], list[float]]]:
    try:
        from fastembed import SparseTextEmbedding
    except ImportError as exc:
        raise RuntimeError(
            "fastembed is required for sparse vector upsert. Install ingest-worker dependencies."
        ) from exc

    model = SparseTextEmbedding(model_name=model_name)
    sparse_vectors = []
    for sparse in model.embed(texts):
        sparse_vectors.append(([int(i) for i in sparse.indices], [float(v) for v in sparse.values]))
    if len(sparse_vectors) != len(texts):
        raise ValueError(f"Sparse embedding count mismatch: got {len(sparse_vectors)}, expected {len(texts)}")
    return sparse_vectors
