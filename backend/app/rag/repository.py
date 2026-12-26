from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.rag.embeddings import EMBEDDING_DIMENSIONS


def find_similar_document_chunks(
    session: Session,
    embedding: list[float],
    limit: int = 5,
) -> list[DocumentChunk]:
    if len(embedding) != EMBEDDING_DIMENSIONS:
        raise ValueError(
            f"Embedding must contain {EMBEDDING_DIMENSIONS} dimensions."
        )
    if not 1 <= limit <= 100:
        raise ValueError("Limit must be between 1 and 100.")

    statement = (
        select(DocumentChunk)
        .order_by(DocumentChunk.embedding.cosine_distance(embedding))
        .limit(limit)
    )
    return list(session.scalars(statement).all())


def search_policy_chunks(
    session: Session,
    embedding: list[float],
    limit: int = 3,
    similarity_threshold: float = 0.35,
) -> list[tuple[DocumentChunk, Document, float]]:
    if len(embedding) != EMBEDDING_DIMENSIONS:
        raise ValueError(
            f"Embedding must contain {EMBEDDING_DIMENSIONS} dimensions."
        )
    if not 1 <= limit <= 20:
        raise ValueError("Limit must be between 1 and 20.")
    if not -1.0 <= similarity_threshold <= 1.0:
        raise ValueError("Similarity threshold must be between -1 and 1.")

    distance = DocumentChunk.embedding.cosine_distance(embedding)
    similarity = (1.0 - distance).label("similarity_score")
    statement = (
        select(DocumentChunk, Document, similarity)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(similarity >= similarity_threshold)
        .order_by(distance, DocumentChunk.id)
        .limit(limit)
    )
    return [
        (chunk, document, float(score))
        for chunk, document, score in session.execute(statement).all()
    ]
