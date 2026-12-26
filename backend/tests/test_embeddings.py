from unittest.mock import Mock

import pytest

from app.rag.embeddings import (
    EMBEDDING_DIMENSIONS,
    generate_embedding,
    generate_embeddings,
    get_embedding_model,
)


@pytest.fixture(autouse=True)
def clear_model_cache():
    get_embedding_model.cache_clear()
    yield
    get_embedding_model.cache_clear()


def vector_row(first_value: float = 3.0) -> list[float]:
    return [first_value, 4.0] + [0.0] * (EMBEDDING_DIMENSIONS - 2)


def test_model_is_loaded_once_and_reused(monkeypatch):
    model = Mock()
    constructor = Mock(return_value=model)
    monkeypatch.setattr("app.rag.embeddings.SentenceTransformer", constructor)

    assert get_embedding_model() is model
    assert get_embedding_model() is model

    constructor.assert_called_once_with(
        "sentence-transformers/all-MiniLM-L6-v2", device="cpu"
    )


def test_generate_single_normalized_embedding(monkeypatch):
    model = Mock()
    model.encode.return_value = [vector_row()]
    monkeypatch.setattr("app.rag.embeddings.get_embedding_model", lambda: model)

    embedding = generate_embedding("leave request")

    assert len(embedding) == 384
    assert embedding[:2] == [0.6, 0.8]
    assert sum(value * value for value in embedding) == pytest.approx(1.0)
    model.encode.assert_called_once_with(
        ["leave request"],
        batch_size=1,
        normalize_embeddings=True,
        show_progress_bar=False,
    )


def test_generate_embeddings_batches_texts(monkeypatch):
    model = Mock()
    model.encode.return_value = [vector_row(), vector_row(5.0)]
    monkeypatch.setattr("app.rag.embeddings.get_embedding_model", lambda: model)

    embeddings = generate_embeddings(["leave", "attendance"])

    assert len(embeddings) == 2
    assert all(len(embedding) == 384 for embedding in embeddings)
    assert all(
        sum(value * value for value in embedding) == pytest.approx(1.0)
        for embedding in embeddings
    )
    model.encode.assert_called_once()


def test_empty_batch_returns_without_loading_model(monkeypatch):
    constructor = Mock(side_effect=AssertionError("model should not load"))
    monkeypatch.setattr("app.rag.embeddings.SentenceTransformer", constructor)

    assert generate_embeddings([]) == []
    constructor.assert_not_called()


@pytest.mark.parametrize("value", ["", "   ", "\n\t"])
def test_blank_text_is_rejected(value):
    with pytest.raises(ValueError, match="must not be empty"):
        generate_embedding(value)


def test_invalid_embedding_input_is_rejected():
    with pytest.raises(TypeError, match="list of strings"):
        generate_embeddings(("leave",))  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="index 1"):
        generate_embeddings(["leave", 3])  # type: ignore[list-item]


def test_embedding_dimension_is_validated(monkeypatch):
    model = Mock()
    model.encode.return_value = [[1.0, 2.0]]
    monkeypatch.setattr("app.rag.embeddings.get_embedding_model", lambda: model)

    with pytest.raises(ValueError, match="Expected 384 dimensions"):
        generate_embedding("leave")
