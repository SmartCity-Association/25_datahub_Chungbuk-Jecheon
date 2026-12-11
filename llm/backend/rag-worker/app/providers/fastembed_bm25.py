"""fastembed-backed BM25 sparse encoder (Plan 014 D-1).

``fastembed.SparseTextEmbedding("Qdrant/bm25")`` ships a CPU-only,
ONNX-based BM25 implementation whose token IDs are pre-stemmed
word-hashes, so we do not need to maintain a vocabulary or corpus
statistics ourselves — the IDF piece lives server-side in Qdrant
thanks to ``SparseVectorParams(modifier=Modifier.IDF)``.

The model is loaded lazily on first ``encode`` call. This matters for
two reasons:

1. Workers that only use the dense path (``RETRIEVAL_MODE=dense``)
   never pay the model-load cost.
2. Unit tests can monkey-patch ``_load_model`` (or the whole
   ``_model`` attribute) without triggering a network fetch.
"""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING

from app.providers.sparse_base import SparseVectorTuple

if TYPE_CHECKING:  # pragma: no cover - import only for type checkers
    from fastembed import SparseTextEmbedding


class FastEmbedBM25:
    """Lazy wrapper around :class:`fastembed.SparseTextEmbedding`."""

    def __init__(self, model_name: str = "Qdrant/bm25") -> None:
        self._model_name = model_name
        self._model: SparseTextEmbedding | None = None
        self._lock = threading.Lock()

    @property
    def model_name(self) -> str:
        return self._model_name

    def _load_model(self) -> SparseTextEmbedding:
        # Imported here so merely importing this module stays free of
        # fastembed's heavy ONNX runtime initialisation — critical for
        # tests and for the dense-only code path.
        from fastembed import SparseTextEmbedding

        return SparseTextEmbedding(model_name=self._model_name)

    def _get_model(self) -> SparseTextEmbedding:
        if self._model is None:
            with self._lock:
                if self._model is None:
                    self._model = self._load_model()
        return self._model

    def encode(self, text: str) -> SparseVectorTuple:
        """Return ``(indices, values)`` for ``text``.

        Both lists are guaranteed to have identical length; an empty
        input yields two empty lists (no tokens → no sparse vector).
        """
        model = self._get_model()
        embeddings = list(model.embed([text]))
        if not embeddings:
            return [], []
        vec = embeddings[0]
        # fastembed returns a ``SparseEmbedding`` with numpy arrays.
        indices = [int(i) for i in vec.indices]
        values = [float(v) for v in vec.values]
        return indices, values
