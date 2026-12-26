from sqlalchemy.orm import Session

from app.config import settings
from app.rag.embeddings import generate_embedding
from app.rag.repository import search_policy_chunks


def search_policies(session: Session, question: str) -> dict[str, object]:
    if not isinstance(question, str):
        raise TypeError("Question must be a string.")
    normalized_question = question.strip()
    if not normalized_question:
        raise ValueError("Question must not be empty.")
    if len(normalized_question) > 2000:
        raise ValueError("Question must be 2000 characters or fewer.")

    embedding = generate_embedding(normalized_question)
    matches = search_policy_chunks(
        session,
        embedding,
        limit=settings.rag_top_k,
        similarity_threshold=settings.rag_similarity_threshold,
    )

    results = []
    for chunk, document, similarity_score in matches:
        metadata = chunk.chunk_metadata or {}
        category = document.category or metadata.get("category")
        if category not in {"HR", "IT"}:
            continue
        results.append(
            {
                "filename": document.filename or metadata.get("filename", ""),
                "category": category,
                "page_number": metadata.get("page_number"),
                "chunk_text": chunk.chunk_text,
                "similarity_score": round(similarity_score, 4),
            }
        )

    message = (
        "Relevant policy information retrieved."
        if results
        else "No relevant policy information was found."
    )
    return {"question": normalized_question, "results": results, "message": message}
