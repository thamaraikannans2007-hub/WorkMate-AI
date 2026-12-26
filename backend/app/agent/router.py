import logging

from fastapi import APIRouter, HTTPException, Path, Response, status
from fastapi.responses import JSONResponse

from app.agent.graph import run_conversation
from app.agent.mcp_client import MCPClient
from app.agent.nodes import build_agent_graph
from app.agent.schemas import (
    CONVERSATION_ID_PATTERN,
    ChatRequest,
    ChatResponse,
    ConversationCreated,
    ConversationHistory,
)
from app.agent.ticket_responses import ticket_response_fields
from app.guardrails.output_guardrail import process_response
from app.memory.checkpointer import (
    ConversationStoreUnavailable,
    open_conversation_checkpointer,
)
from app.memory.service import (
    conversation_messages,
    has_conversation_state,
    initialize_conversation,
    new_conversation_id,
    thread_config,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["chat"])


def _history_graph(checkpointer):
    return build_agent_graph(lambda: None, MCPClient(), checkpointer)


@router.post(
    "/conversations",
    response_model=ConversationCreated,
    status_code=status.HTTP_201_CREATED,
)
async def create_conversation() -> ConversationCreated | JSONResponse:
    conversation_id = new_conversation_id()
    try:
        async with open_conversation_checkpointer() as checkpointer:
            await initialize_conversation(
                _history_graph(checkpointer), conversation_id
            )
    except ConversationStoreUnavailable as exc:
        logger.error("Conversation creation failed (%s)", type(exc).__name__)
        return JSONResponse(
            status_code=503,
            content={"detail": "Conversation storage is unavailable."},
        )
    return ConversationCreated(conversation_id=conversation_id)


@router.get(
    "/conversations/{conversation_id}", response_model=ConversationHistory
)
async def get_conversation_history(
    conversation_id: str = Path(
        min_length=8, max_length=128, pattern=CONVERSATION_ID_PATTERN
    ),
) -> ConversationHistory | JSONResponse:
    try:
        async with open_conversation_checkpointer() as checkpointer:
            graph = _history_graph(checkpointer)
            snapshot = await graph.aget_state(thread_config(conversation_id))
            if not has_conversation_state(snapshot):
                raise HTTPException(status_code=404, detail="Conversation not found.")
            response = ConversationHistory(
                conversation_id=conversation_id,
                messages=conversation_messages(snapshot.values),
            )
            return process_response(response)
    except HTTPException:
        raise
    except ConversationStoreUnavailable as exc:
        logger.error("Conversation history failed (%s)", type(exc).__name__)
        return JSONResponse(
            status_code=503,
            content={"detail": "Conversation storage is unavailable."},
        )


@router.delete(
    "/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def clear_conversation_history(
    conversation_id: str = Path(
        min_length=8, max_length=128, pattern=CONVERSATION_ID_PATTERN
    ),
) -> Response:
    try:
        async with open_conversation_checkpointer() as checkpointer:
            graph = _history_graph(checkpointer)
            snapshot = await graph.aget_state(thread_config(conversation_id))
            if not has_conversation_state(snapshot):
                raise HTTPException(status_code=404, detail="Conversation not found.")
            await checkpointer.adelete_thread(conversation_id)
    except HTTPException:
        raise
    except ConversationStoreUnavailable as exc:
        logger.error("Conversation clear failed (%s)", type(exc).__name__)
        return JSONResponse(
            status_code=503,
            content={"detail": "Conversation storage is unavailable."},
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse | JSONResponse:
    try:
        state = await run_conversation(request)
    except LookupError:
        raise HTTPException(status_code=404, detail="Conversation not found.") from None
    except Exception as exc:
        logger.error("Chat request failed (%s)", type(exc).__name__)
        response = ChatResponse(
            answer="I can't complete that request right now. Please try again later.",
            sources=[],
            tools_used=[],
            status="error",
            conversation_id=request.conversation_id,
        )
        safe_response = process_response(response)
        return JSONResponse(
            status_code=503,
            content=safe_response.model_dump(mode="json"),
        )

    if not state.get("input_allowed", False):
        response = ChatResponse(
            answer=state.get("final_answer", "Please enter an HR or IT support question."),
            sources=state.get("sources", []),
            tools_used=state.get("tools_used", []),
            status="rejected",
            conversation_id=state.get("conversation_id", request.conversation_id),
            **ticket_response_fields(state),
        )
        safe_response = process_response(response)
        return JSONResponse(
            status_code=422,
            content=safe_response.model_dump(mode="json"),
        )

    error = state.get("error")
    tool_errors = state.get("tool_errors", [])
    status = "error" if error or tool_errors else "success"
    response = ChatResponse(
        answer=state.get("final_answer", "I couldn't safely complete that request."),
        sources=state.get("sources", []),
        tools_used=state.get("tools_used", []),
        status=status,
        conversation_id=state.get("conversation_id", request.conversation_id),
        **ticket_response_fields(state),
    )
    if status == "error":
        response_code = 400 if error == "employee_id_mismatch" else 503
        safe_response = process_response(response)
        return JSONResponse(
            status_code=response_code,
            content=safe_response.model_dump(mode="json"),
        )
    return process_response(response)
