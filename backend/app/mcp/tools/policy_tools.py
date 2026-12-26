from typing import Annotated

from pydantic import Field
from sqlalchemy.exc import SQLAlchemyError

from app.guardrails.input_guardrail import process_question
from app.guardrails.output_guardrail import process_response
from app.mcp.database import database_session
from app.rag.schemas import SearchResponse
from app.rag.retrieval import search_policies


def search_policy_documents(
    question: Annotated[
        str,
        Field(
            description="A natural-language question about HR or IT policy.",
            min_length=1,
            max_length=2000,
        ),
    ],
) -> SearchResponse:
    """Search policy documents using the existing Phase 3 RAG retrieval pipeline."""
    decision = process_question(question)
    if not decision.allowed or decision.question is None:
        raise ValueError(decision.message or "The policy search request is invalid.")

    try:
        with database_session() as session:
            result = search_policies(session, decision.question)
            return SearchResponse(**process_response(result))
    except (SQLAlchemyError, RuntimeError):
        return SearchResponse(
            question=decision.question,
            results=[],
            message="Policy search is temporarily unavailable.",
        )
