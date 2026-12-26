import pytest

from app.rag.text_chunker import chunk_text


def test_chunker_keeps_sentences_together_when_possible():
    chunks = chunk_text(
        "Employees request leave online. Managers approve requests before travel.",
        chunk_size=100,
        overlap=20,
    )

    assert chunks == [
        "Employees request leave online. Managers approve requests before travel."
    ]


def test_chunker_respects_size_and_overlaps_adjacent_chunks():
    text = (
        "First policy sentence explains how employees submit annual leave requests. "
        "Second policy sentence explains how a manager approves the request. "
        "Third policy sentence explains where the employee can check the balance."
    )

    chunks = chunk_text(text, chunk_size=85, overlap=22)

    assert len(chunks) > 1
    assert all(len(chunk) <= 85 for chunk in chunks)
    assert set(chunks[0].split()[-2:]).issubset(set(chunks[1].split()))


def test_chunker_handles_long_sentence_without_losing_words():
    words = [f"policyword{index}" for index in range(30)]
    chunks = chunk_text(" ".join(words), chunk_size=40, overlap=5)

    assert all(len(chunk) <= 40 for chunk in chunks)
    for word in words:
        assert any(word in chunk for chunk in chunks)


def test_chunker_validates_arguments():
    with pytest.raises(TypeError, match="must be a string"):
        chunk_text(None)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="greater than zero"):
        chunk_text("policy", chunk_size=0)
    with pytest.raises(ValueError, match="smaller than chunk size"):
        chunk_text("policy", chunk_size=10, overlap=10)


def test_blank_text_returns_no_chunks():
    assert chunk_text("   \n ") == []
