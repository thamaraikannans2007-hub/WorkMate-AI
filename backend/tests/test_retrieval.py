from unittest.mock import Mock

import pytest
from sqlalchemy.dialects import postgresql

from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.rag import retrieval
from app.rag.repository import search_policy_chunks


def make_match(index: int, similarity: float = 0.85):
    document = Document(
        id=index,
        filename=f"hr_policy_{index}.txt",
        category="HR",
        file_hash=f"{index:064x}",
        title=f"hr_policy_{index}.txt",
        source=f"hr_policy_{index}.txt",
    )
    chunk = DocumentChunk(
        id=index,
        document_id=index,
        chunk_text=f"Policy chunk {index}.",
        embedding=[0.0] * 384,
        chunk_index=0,
        chunk_metadata={"page_number": index, "filename": document.filename},
    )
    return chunk, document, similarity


def test_semantic_search_returns_top_three_and_source_metadata(monkeypatch):
    session = Mock()
    matches = [make_match(index) for index in range(1, 4)]
    embed = Mock(return_value=[0.0] * 384)
    search = Mock(return_value=matches)
    monkeypatch.setattr(retrieval, "generate_embedding", embed)
    monkeypatch.setattr(retrieval, "search_policy_chunks", search)
    monkeypatch.setattr(retrieval.settings, "rag_top_k", 3)
    monkeypatch.setattr(retrieval.settings, "rag_similarity_threshold", 0.62)

    result = retrieval.search_policies(session, "  How much leave?  ")

    assert result["question"] == "How much leave?"
    assert len(result["results"]) == 3
    assert result["results"][0] == {
        "filename": "hr_policy_1.txt",
        "category": "HR",
        "page_number": 1,
        "chunk_text": "Policy chunk 1.",
        "similarity_score": 0.85,
    }
    search.assert_called_once_with(
        session,
        [0.0] * 384,
        limit=3,
        similarity_threshold=0.62,
    )


def test_search_with_no_relevant_chunks_returns_clear_message(monkeypatch):
    monkeypatch.setattr(retrieval, "generate_embedding", lambda _: [0.0] * 384)
    monkeypatch.setattr(retrieval, "search_policy_chunks", lambda *args, **kwargs: [])

    result = retrieval.search_policies(Mock(), "equipment policy")

    assert result["results"] == []
    assert result["message"] == "No relevant policy information was found."


@pytest.mark.parametrize("question", ["", "   ", "\n"])
def test_blank_search_question_is_rejected(question):
    with pytest.raises(ValueError, match="must not be empty"):
        retrieval.search_policies(Mock(), question)


def test_search_question_length_is_limited():
    with pytest.raises(ValueError, match="2000 characters"):
        retrieval.search_policies(Mock(), "x" * 2001)


def test_repository_uses_cosine_similarity_and_requested_limit():
    chunk, document, score = make_match(1)
    session = Mock()
    session.execute.return_value.all.return_value = [(chunk, document, score)]

    matches = search_policy_chunks(
        session, [0.0] * 384, limit=3, similarity_threshold=0.7
    )

    statement = session.execute.call_args.args[0]
    compiled = str(statement.compile(dialect=postgresql.dialect()))
    assert "<=>" in compiled
    assert "LIMIT" in compiled
    assert matches == [(chunk, document, score)]
    assert 0.7 in statement.compile(dialect=postgresql.dialect()).params.values()


def test_repository_rejects_invalid_similarity_threshold():
    with pytest.raises(ValueError, match="between -1 and 1"):
        search_policy_chunks(Mock(), [0.0] * 384, similarity_threshold=1.1)
