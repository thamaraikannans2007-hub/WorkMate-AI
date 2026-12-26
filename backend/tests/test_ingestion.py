from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock

import pytest

from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.rag import ingestion


def make_session() -> Mock:
    session = Mock()
    session.begin.return_value = nullcontext()
    return session


def prepared_chunk(text: str = "Sample policy text.") -> dict:
    return {
        "chunk_text": text,
        "embedding": [0.0] * 384,
        "chunk_index": 0,
        "metadata": {
            "filename": "hr_leave_policy.txt",
            "category": "HR",
            "page_number": None,
            "chunk_index": 0,
        },
    }


def test_new_document_and_chunks_are_inserted(monkeypatch, tmp_path: Path):
    path = tmp_path / "hr_leave_policy.txt"
    path.write_text("Annual leave is requested online.", encoding="utf-8")
    session = make_session()
    added_documents: list[Document] = []
    added_chunks: list[DocumentChunk] = []

    def add(entity):
        if isinstance(entity, Document):
            entity.id = 27
            added_documents.append(entity)

    session.add.side_effect = add
    session.add_all.side_effect = lambda entities: added_chunks.extend(entities)
    monkeypatch.setattr(ingestion, "_find_document_by_hash", lambda *_: None)
    monkeypatch.setattr(ingestion, "_find_document_by_source", lambda *_: None)
    monkeypatch.setattr(
        ingestion, "_prepare_chunks", lambda *_: [prepared_chunk()]
    )

    stats = ingestion.ingest_policy_documents(session, tmp_path)

    assert stats == {
        "documents_processed": 1,
        "documents_skipped": 0,
        "chunks_created": 1,
    }
    assert added_documents[0].category == "HR"
    assert added_documents[0].filename == "hr_leave_policy.txt"
    assert added_chunks[0].document_id == 27
    assert added_chunks[0].chunk_metadata["page_number"] is None
    session.begin.assert_called_once()


def test_unchanged_document_is_skipped_without_embedding(monkeypatch, tmp_path):
    path = tmp_path / "it_security_policy.txt"
    path.write_text("Use multifactor authentication.", encoding="utf-8")
    existing = Document(
        id=4,
        filename=path.name,
        category="IT",
        file_hash="unchanged",
        title=path.name,
        source=path.name,
    )
    session = make_session()
    monkeypatch.setattr(ingestion, "_find_document_by_hash", lambda *_: existing)
    monkeypatch.setattr(ingestion, "_find_document_by_source", lambda *_: existing)
    prepare = Mock(side_effect=AssertionError("unchanged file should not be embedded"))
    monkeypatch.setattr(ingestion, "_prepare_chunks", prepare)

    stats = ingestion.ingest_policy_documents(session, tmp_path)

    assert stats["documents_skipped"] == 1
    assert stats["documents_processed"] == 0
    prepare.assert_not_called()
    session.add.assert_not_called()


def test_changed_document_replaces_its_chunks(monkeypatch, tmp_path):
    path = tmp_path / "hr_leave_policy.txt"
    path.write_text("Updated leave instructions.", encoding="utf-8")
    existing = Document(
        id=8,
        filename=path.name,
        category="HR",
        file_hash="old-hash",
        title=path.name,
        source=path.name,
    )
    session = make_session()
    chunks = [prepared_chunk("Updated leave instructions.")]
    monkeypatch.setattr(ingestion, "_find_document_by_hash", lambda *_: None)
    monkeypatch.setattr(ingestion, "_find_document_by_source", lambda *_: existing)
    monkeypatch.setattr(ingestion, "_prepare_chunks", lambda *_: chunks)

    stats = ingestion.ingest_policy_documents(session, tmp_path)

    assert stats["documents_processed"] == 1
    assert existing.file_hash != "old-hash"
    session.execute.assert_called_once()
    assert session.add_all.call_args.args[0][0].chunk_text == "Updated leave instructions."


def test_failure_inside_transaction_is_rolled_back(monkeypatch, tmp_path):
    path = tmp_path / "hr_leave_policy.txt"
    path.write_text("Broken policy document", encoding="utf-8")

    class Transaction:
        rolled_back = False

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            self.rolled_back = exc_type is not None
            return False

    transaction = Transaction()
    session = make_session()
    session.begin.return_value = transaction
    monkeypatch.setattr(ingestion, "_find_document_by_hash", lambda *_: None)
    monkeypatch.setattr(ingestion, "_find_document_by_source", lambda *_: None)
    monkeypatch.setattr(
        ingestion,
        "_prepare_chunks",
        Mock(side_effect=RuntimeError("embedding failure")),
    )

    with pytest.raises(RuntimeError, match="embedding failure"):
        ingestion.ingest_policy_documents(session, tmp_path)

    assert transaction.rolled_back
    session.add.assert_not_called()


def test_unsupported_files_are_not_ingested(tmp_path):
    (tmp_path / "notes.docx").write_text("ignored", encoding="utf-8")
    session = make_session()

    stats = ingestion.ingest_policy_documents(session, tmp_path)

    assert stats == {
        "documents_processed": 0,
        "documents_skipped": 0,
        "chunks_created": 0,
    }


def test_policy_category_must_be_in_filename_or_folder(tmp_path):
    path = tmp_path / "company_guide.txt"

    with pytest.raises(ValueError, match="identify exactly one HR or IT category"):
        ingestion._document_category(path, tmp_path)
