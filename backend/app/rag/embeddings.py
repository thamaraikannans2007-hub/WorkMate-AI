from __future__ import annotations

from functools import lru_cache
from math import isfinite, sqrt

from sentence_transformers import SentenceTransformer

from app.config import DEFAULT_EMBEDDING_MODEL_NAME, settings

EMBEDDING_MODEL_NAME = DEFAULT_EMBEDDING_MODEL_NAME
EMBEDDING_DIMENSIONS = 384


@lru_cache(maxsize=1)
def get_embedding_model() -> SentenceTransformer:
    return SentenceTransformer(settings.embedding_model_name, device="cpu")


def generate_embedding(text: str) -> list[float]:
    return generate_embeddings([text])[0]


def generate_embeddings(texts: list[str]) -> list[list[float]]:
    if not isinstance(texts, list):
        raise TypeError("Texts must be provided as a list of strings.")
    if not texts:
        return []

    for index, text in enumerate(texts):
        if not isinstance(text, str):
            raise TypeError(f"Text at index {index} must be a string.")
        if not text.strip():
            raise ValueError(f"Text at index {index} must not be empty.")

    encoded = get_embedding_model().encode(
        texts,
        batch_size=min(32, len(texts)),
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    rows = encoded.tolist() if hasattr(encoded, "tolist") else list(encoded)
    if len(rows) != len(texts):
        raise ValueError("The embedding model returned an unexpected batch size.")

    embeddings: list[list[float]] = []
    for index, row in enumerate(rows):
        values = row.tolist() if hasattr(row, "tolist") else list(row)
        if len(values) != EMBEDDING_DIMENSIONS:
            raise ValueError(
                f"Expected {EMBEDDING_DIMENSIONS} dimensions at index {index}, "
                f"received {len(values)}."
            )

        vector = [float(value) for value in values]
        if not all(isfinite(value) for value in vector):
            raise ValueError(f"Embedding at index {index} contains a non-finite value.")
        norm = sqrt(sum(value * value for value in vector))
        if norm == 0:
            raise ValueError(f"Embedding at index {index} has zero length.")
        embeddings.append([value / norm for value in vector])

    return embeddings
