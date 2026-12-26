import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.rag.document_loader import load_document
from app.rag.embeddings import generate_embeddings
from app.rag.text_chunker import chunk_text


def _document_category(path: Path, policy_directory: Path) -> str:
    relative_name = path.relative_to(policy_directory).as_posix().lower()
    has_hr = bool(
        re.search(
            r"(^|[^a-z])(hr|human[_ -]?resources?|leave|attendance)([^a-z]|$)",
            relative_name,
        )
    )
    has_it = bool(
        re.search(
            r"(^|[^a-z])(it|information[_ -]?technology|security|password|equipment|account)([^a-z]|$)",
            relative_name,
        )
    )
    if has_hr == has_it:
        raise ValueError(
            f"Cannot identify exactly one HR or IT category for {path.name!r}. "
            "Use an HR/IT filename or place it in an HR/IT directory."
        )
    return "HR" if has_hr else "IT"


def _find_document_by_hash(session: Session, file_hash: str) -> Document | None:
    return session.scalar(select(Document).where(Document.file_hash == file_hash))


def _find_document_by_source(session: Session, source: str) -> Document | None:
    return session.scalar(select(Document).where(Document.source == source))


def _prepare_chunks(path: Path, category: str) -> list[dict[str, Any]]:
    pages = load_document(path)
    if not pages:
        raise ValueError(f"No readable text was found in {path.name!r}.")

    chunk_parts: list[tuple[str, int | None]] = []
    for page in pages:
        for text in chunk_text(page.text):
            chunk_parts.append((text, page.page_number))
    if not chunk_parts:
        raise ValueError(f"No readable text was found in {path.name!r}.")

    embeddings = generate_embeddings([text for text, _ in chunk_parts])
    return [
        {
            "chunk_text": text,
            "embedding": embedding,
            "chunk_index": index,
            "metadata": {
                "filename": path.name,
                "category": category,
                "page_number": page_number,
                "chunk_index": index,
            },
        }
        for index, ((text, page_number), embedding) in enumerate(
            zip(chunk_parts, embeddings, strict=True)
        )
    ]


def ingest_policy_documents(
    session: Session,
    policy_directory: Path | None = None,
) -> dict[str, int]:
    directory = policy_directory or settings.policy_documents_dir
    if not directory.exists():
        raise FileNotFoundError(f"Policy directory does not exist: {directory}")
    if not directory.is_dir():
        raise NotADirectoryError(f"Policy path is not a directory: {directory}")

    files = sorted(
        path
        for path in directory.rglob("*")
        if path.is_file() and path.suffix.lower() in {".pdf", ".txt"}
    )
    stats = {"documents_processed": 0, "documents_skipped": 0, "chunks_created": 0}

    with session.begin():
        for path in files:
            content = path.read_bytes()
            file_hash = hashlib.sha256(content).hexdigest()
            source = path.relative_to(directory).as_posix()
            existing_hash = _find_document_by_hash(session, file_hash)
            existing_source = _find_document_by_source(session, source)

            if existing_hash is not None:
                if existing_source is not None and existing_source.id != existing_hash.id:
                    session.delete(existing_source)
                stats["documents_skipped"] += 1
                continue

            category = _document_category(path, directory)
            chunks = _prepare_chunks(path, category)
            if existing_source is None:
                document = Document(
                    filename=path.name,
                    category=category,
                    file_hash=file_hash,
                    title=path.name[:300],
                    source=source,
                )
                session.add(document)
                session.flush()
            else:
                document = existing_source
                document.filename = path.name
                document.category = category
                document.file_hash = file_hash
                document.title = path.name[:300]
                document.uploaded_at = datetime.now(timezone.utc)
                session.execute(
                    delete(DocumentChunk).where(
                        DocumentChunk.document_id == document.id
                    )
                )
                session.flush()

            session.add_all(
                [
                    DocumentChunk(
                        document_id=document.id,
                        chunk_text=chunk["chunk_text"],
                        embedding=chunk["embedding"],
                        chunk_index=chunk["chunk_index"],
                        chunk_metadata=chunk["metadata"],
                    )
                    for chunk in chunks
                ]
            )
            stats["documents_processed"] += 1
            stats["chunks_created"] += len(chunks)

    return stats
