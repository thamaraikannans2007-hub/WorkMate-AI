import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import get_database_session
from app.guardrails.input_guardrail import process_question
from app.guardrails.output_guardrail import process_response
from app.rag.ingestion import ingest_policy_documents
from app.rag.retrieval import search_policies
from app.rag.schemas import IngestionResponse, SearchRequest, SearchResponse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/rag", tags=["policy search"])


@router.post("/ingest", response_model=IngestionResponse)
def ingest_documents(
    session: Session = Depends(get_database_session),
) -> IngestionResponse:
    try:
        stats = ingest_policy_documents(session)
    except (OSError, ValueError) as exc:
        logger.error("Policy ingestion rejected (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=422,
            detail="Policy documents could not be processed.",
        ) from exc
    except (SQLAlchemyError, RuntimeError) as exc:
        logger.error("Policy ingestion failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="Policy ingestion is unavailable.",
        ) from exc
    except Exception as exc:
        logger.error("Unexpected policy ingestion failure (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=500,
            detail="Policy ingestion failed.",
        ) from exc

    return IngestionResponse(status="success", **stats)


@router.post("/search", response_model=SearchResponse)
def search_documents(
    request: SearchRequest,
    session: Session = Depends(get_database_session),
) -> SearchResponse:
    decision = process_question(request.question)
    if not decision.allowed or decision.question is None:
        raise HTTPException(status_code=422, detail=decision.message)

    try:
        result = search_policies(session, decision.question)
    except ValueError as exc:
        logger.warning("Policy search rejected (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=422,
            detail="The policy search request is invalid.",
        ) from exc
    except (SQLAlchemyError, RuntimeError) as exc:
        logger.error("Policy search failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="Policy search is unavailable.",
        ) from exc
    except Exception as exc:
        logger.error("Unexpected policy search failure (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=500,
            detail="Policy search failed.",
        ) from exc

    return SearchResponse(**process_response(result))
