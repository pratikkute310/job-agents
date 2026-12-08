"""Text embeddings for matching jobs to resumes, computed locally: no API calls, no cost."""

from typing import Protocol

import numpy as np
from numpy.typing import NDArray

MODEL_NAME = "BAAI/bge-small-en-v1.5"


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> NDArray[np.float32]:
        """One L2-normalised row per text, so a dot product is the cosine similarity."""
        ...


class FastEmbedder:
    """bge-small (384 dims) through fastembed/ONNX; the model files live in `model_dir`."""

    def __init__(self, model_dir: str) -> None:
        from fastembed import TextEmbedding  # heavy import: only when a real model is wanted

        self._model = TextEmbedding(MODEL_NAME, cache_dir=model_dir)

    def embed(self, texts: list[str]) -> NDArray[np.float32]:
        vectors = np.array(list(self._model.embed(texts)), dtype=np.float32)
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        return (vectors / np.maximum(norms, 1e-12)).astype(np.float32)
