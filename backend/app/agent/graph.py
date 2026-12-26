from collections.abc import Callable
from typing import Any
from uuid import uuid4

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.base import BaseCheckpointSaver

from app.agent.llm import create_chat_model
from app.agent.mcp_client import MCPClient
from app.agent.nodes import build_agent_graph
from app.agent.schemas import ChatRequest
from app.agent.state import AgentState
from app.guardrails.input_guardrail import process_question
from app.guardrails.output_guardrail import process_response
from app.memory.checkpointer import open_conversation_checkpointer
from app.memory.service import (
    has_conversation_state,
    initialize_conversation,
    is_contextual_followup,
    is_employee_specific_turn,
    thread_config,
)


class ConversationNotFoundError(LookupError):
    """Raised when a requested conversation has no saved state."""


async def run_conversation(
    request: ChatRequest,
    *,
    model_factory: Callable[[], Any] | None = None,
    mcp_client: MCPClient | None = None,
    checkpointer: Any | None = None,
) -> AgentState:
    decision = process_question(request.message)
    contextual_candidate = bool(
        not decision.allowed
        and decision.reason == "out_of_scope"
        and request.conversation_id
        and is_contextual_followup(request.message)
    )
    if not decision.allowed and not contextual_candidate:
        return _rejected_state(
            request.conversation_id, decision.reason, decision.message
        )
    conversation_id = request.conversation_id or str(uuid4())

    client = mcp_client or MCPClient()
    selected_model_factory = model_factory or create_chat_model
    injected_for_test = model_factory is not None or mcp_client is not None
    try:
        if checkpointer is not None:
            return await _run_with_checkpointer(
                request,
                conversation_id,
                checkpointer,
                selected_model_factory,
                client,
                contextual_candidate,
            )
        if injected_for_test:
            if contextual_candidate:
                return _rejected_state(
                    conversation_id,
                    "out_of_scope",
                    "Please continue with an HR or IT support question.",
                )
            return await _run_without_database_checkpoint(
                request,
                conversation_id,
                selected_model_factory,
                client,
            )

        async with open_conversation_checkpointer() as saver:
            return await _run_with_checkpointer(
                request,
                conversation_id,
                saver,
                selected_model_factory,
                client,
                contextual_candidate,
            )
    finally:
        await client.close()


async def _run_without_database_checkpoint(
    request: ChatRequest,
    conversation_id: str,
    model_factory: Callable[[], Any],
    client: MCPClient,
) -> AgentState:
    return await _invoke_graph(
        request,
        conversation_id,
        model_factory,
        client,
        checkpointer=None,
        persist_safe_turn=False,
    )


async def _run_with_checkpointer(
    request: ChatRequest,
    conversation_id: str,
    checkpointer: Any,
    model_factory: Callable[[], Any],
    client: MCPClient,
    contextual_candidate: bool,
) -> AgentState:
    persistent_graph = build_agent_graph(model_factory, client, checkpointer)
    config = thread_config(conversation_id)
    snapshot = await persistent_graph.aget_state(config)
    exists = has_conversation_state(snapshot)
    if request.conversation_id is not None and not exists:
        raise ConversationNotFoundError("The conversation does not exist.")
    has_history = bool((snapshot.values or {}).get("messages"))
    if contextual_candidate and not has_history:
        return _rejected_state(
            conversation_id,
            "out_of_scope",
            "Please continue with an HR or IT support question.",
        )
    if not exists:
        await initialize_conversation(persistent_graph, conversation_id)

    employee_specific = is_employee_specific_turn(
        request.message, request.employee_id
    )
    if employee_specific:
        return await _invoke_graph(
            request,
            conversation_id,
            model_factory,
            client,
            checkpointer=None,
            persist_safe_turn=False,
            context_followup_allowed=False,
        )

    return await _invoke_graph(
        request,
        conversation_id,
        model_factory,
        client,
        checkpointer=checkpointer,
        persist_safe_turn=True,
        context_followup_allowed=contextual_candidate,
    )


async def _invoke_graph(
    request: ChatRequest,
    conversation_id: str,
    model_factory: Callable[[], Any],
    client: MCPClient,
    *,
    checkpointer: Any | None,
    persist_safe_turn: bool,
    context_followup_allowed: bool = False,
) -> AgentState:
    graph = build_agent_graph(model_factory, client, checkpointer)
    safe_message = process_response(request.message)
    stored_question = safe_message if persist_safe_turn else request.message
    initial_state: AgentState = {
        "messages": [HumanMessage(content=safe_message, id=str(uuid4()))],
        "user_question": stored_question,
        "employee_id": request.employee_id,
        "conversation_id": conversation_id,
        "context_followup_allowed": context_followup_allowed,
        "input_allowed": False,
        "allowed_tools": [],
        "pending_tool_calls": [],
        "tool_rounds": 0,
        "tools_used": [],
        "tool_results": [],
        "sources": [],
        "tool_errors": [],
    }
    result = await graph.ainvoke(initial_state, thread_config(conversation_id))
    if persist_safe_turn and checkpointer is not None:
        prune = getattr(checkpointer, "aprune", None)
        saver_prune = getattr(type(checkpointer), "aprune", None)
        if callable(prune) and saver_prune is not BaseCheckpointSaver.aprune:
            await prune([conversation_id], strategy="keep_latest")
    result["conversation_id"] = conversation_id
    return result


def _rejected_state(
    conversation_id: str | None, reason: str, message: str | None
) -> AgentState:
    return {
        "conversation_id": conversation_id,
        "input_allowed": False,
        "input_error": reason,
        "final_answer": process_response(
            message or "Please enter a valid HR or IT support question."
        ),
        "sources": [],
        "tools_used": [],
        "tool_errors": [],
    }
