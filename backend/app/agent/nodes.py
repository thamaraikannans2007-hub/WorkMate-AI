import json
import re
from collections.abc import Callable
from typing import Any, Literal
from uuid import uuid4

from langchain_core.messages import AIMessage, RemoveMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph

from app.config import settings
from app.agent.llm import LLMConfigurationError, LLMInvocationError, invoke_chat_model
from app.agent.mcp_client import (
    MCPConnectionError,
    MCPClient,
    MCPToolError,
    openai_tool_schema,
)
from app.agent.prompts import SYSTEM_PROMPT, build_turn_context
from app.agent.state import AgentState
from app.agent.tools import (
    classify_tools,
    extract_employee_id,
    extract_policy_sources,
    sanitize_tool_result,
    validate_tool_arguments,
)
from app.guardrails.input_guardrail import process_question
from app.guardrails.output_guardrail import process_response
from app.memory.service import is_contextual_followup
from app.agent.ticket_workflow import build_ticket_workflow_node

MAX_TOOL_ROUNDS = 2
LLM_UNAVAILABLE_ANSWER = "I can't complete that request right now. Please try again later."
MCP_UNAVAILABLE_ANSWER = "I couldn't connect to the helpdesk tools, so I couldn't retrieve that information."
TOOL_CONTENT_ERROR = "The requested information could not be retrieved."
_POLICY_REFERENCE = re.compile(
    r"\b(?:(?:that|this|same|previous)\s+(?:policy|procedure|rule)|"
    r"(?:explain|summari[sz]e|clarify)\s+(?:it|that|this))\b",
    re.IGNORECASE,
)
# Some providers emit tool-call markup as plain text when no tool schema is
# bound to the request. That markup is internal and must never reach the user.
_TOOL_CALL_MARKUP = re.compile(r"</?(?:tool_call|function|parameter)\b", re.IGNORECASE)



def _message_text(message: AIMessage) -> str:
    content = message.content
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        return " ".join(
            block["text"]
            for block in content
            if isinstance(block, dict) and isinstance(block.get("text"), str)
        ).strip()
    return ""


def input_guardrail_node(state: AgentState) -> dict[str, Any]:
    question = state.get("user_question", "")
    decision = process_question(question)
    if (
        not decision.allowed
        and decision.reason == "out_of_scope"
        and state.get("context_followup_allowed")
        and is_contextual_followup(question)
    ):
        return {"input_allowed": True, "user_question": question}
    if not decision.allowed or decision.question is None:
        return {
            "input_allowed": False,
            "input_error": decision.reason,
            "final_answer": decision.message or "Please enter an HR or IT support question.",
        }
    return {
        "input_allowed": True,
        "user_question": decision.question,
    }


def question_classification_node(state: AgentState) -> dict[str, Any]:
    question = state["user_question"]
    explicit_employee_id = state.get("employee_id")
    found_employee_id = extract_employee_id(question)
    if (
        explicit_employee_id
        and found_employee_id
        and explicit_employee_id.casefold() != found_employee_id.casefold()
    ):
        return {
            "error": "employee_id_mismatch",
            "allowed_tools": [],
            "final_answer": "The request contains conflicting employee numbers. Please provide one employee number and try again.",
        }

    employee_id = explicit_employee_id or found_employee_id
    allowed_tools = classify_tools(question, employee_id)
    has_policy_result = any(
        isinstance(message, ToolMessage)
        and message.name == "search_policy_documents"
        for message in state.get("messages", [])[:-1]
    )
    if has_policy_result and _POLICY_REFERENCE.search(question):
        allowed_tools = [
            name for name in allowed_tools if name != "search_policy_documents"
        ]

    return {
        "employee_id": employee_id,
        "allowed_tools": allowed_tools,
    }


def _history_removals(messages: list[Any]) -> list[RemoveMessage]:
    """Return removals for the oldest messages beyond the configured limit."""
    excess = len(messages) - settings.memory_max_messages
    if excess <= 0:
        return []
    return [
        RemoveMessage(id=message.id)
        for message in messages[:excess]
        if message.id is not None
    ]


def trim_conversation_node(state: AgentState) -> dict[str, Any]:
    removals = _history_removals(state.get("messages", []))
    return {"messages": removals} if removals else {}


def route_after_ticket_workflow(
    state: AgentState,
) -> Literal["question_classification", "output_guardrail"]:
    return "output_guardrail" if state.get("ticket_workflow_handled") else "question_classification"


def build_agent_graph(
    model_factory: Callable[[], Any],
    mcp_client: MCPClient,
    checkpointer: Any | None = None,
):
    model: Any | None = None
    available_tool_definitions: dict[str, Any] | None = None

    async def agent_response_node(state: AgentState) -> dict[str, Any]:
        nonlocal model, available_tool_definitions
        if state.get("error"):
            return {}

        try:
            if model is None:
                model = model_factory()

            tool_schemas: list[dict[str, Any]] = []
            allowed_tools = state.get("allowed_tools", [])
            if allowed_tools:
                if available_tool_definitions is None:
                    listed_tools = await mcp_client.list_tools()
                    available_tool_definitions = {
                        tool.name: tool for tool in listed_tools
                    }
                missing_tools = set(allowed_tools) - set(available_tool_definitions)
                if missing_tools:
                    return {
                        "error": "mcp_tools_unavailable",
                        "final_answer": MCP_UNAVAILABLE_ANSWER,
                        "pending_tool_calls": [],
                    }
                tool_schemas = [
                    openai_tool_schema(available_tool_definitions[name])
                    for name in allowed_tools
                ]

            messages = [SystemMessage(content=SYSTEM_PROMPT)]
            if allowed_tools:
                messages.append(
                    SystemMessage(
                        content=build_turn_context(
                            allowed_tools, state.get("employee_id")
                        )
                    )
                )
            messages.extend(
                message
                for message in state.get("messages", [])
                if not isinstance(message, SystemMessage)
            )
            model_for_turn = model.bind_tools(tool_schemas) if tool_schemas else model
            response = await invoke_chat_model(model_for_turn, messages)
        except LLMConfigurationError:
            return {
                "error": "llm_configuration",
                "final_answer": LLM_UNAVAILABLE_ANSWER,
                "pending_tool_calls": [],
            }
        except LLMInvocationError:
            return {
                "error": "llm_unavailable",
                "final_answer": LLM_UNAVAILABLE_ANSWER,
                "pending_tool_calls": [],
            }
        except MCPConnectionError:
            return {
                "error": "mcp_unavailable",
                "final_answer": MCP_UNAVAILABLE_ANSWER,
                "pending_tool_calls": [],
            }
        except Exception:
            return {
                "error": "agent_unavailable",
                "final_answer": LLM_UNAVAILABLE_ANSWER,
                "pending_tool_calls": [],
            }

        if not isinstance(response, AIMessage):
            return {
                "error": "agent_invalid_response",
                "final_answer": LLM_UNAVAILABLE_ANSWER,
                "pending_tool_calls": [],
            }
        response = response.model_copy(
            update={
                "content": process_response(response.content),
                "tool_calls": process_response(response.tool_calls),
            }
        )
        if response.id is None:
            response = response.model_copy(update={"id": str(uuid4())})
        if not response.tool_calls and _TOOL_CALL_MARKUP.search(
            _message_text(response)
        ):
            return {
                "error": "agent_tool_markup",
                "final_answer": (
                    "I couldn't complete that request with the available "
                    "helpdesk tools."
                ),
                "pending_tool_calls": [],
            }
        if (
            allowed_tools
            and not response.tool_calls
            and not state.get("tool_results")
        ):
            return {
                "error": "required_tool_not_called",
                "final_answer": (
                    "I couldn't verify the company-specific information through "
                    "the available helpdesk tools, so I can't answer reliably."
                ),
                "pending_tool_calls": [],
            }
        return {
            "messages": [response],
            "pending_tool_calls": response.tool_calls or [],
        }

    def tool_decision_node(state: AgentState) -> dict[str, Any]:
        if state.get("error"):
            return {"pending_tool_calls": [], "selected_tools": []}

        calls = state.get("pending_tool_calls", [])
        if not calls:
            messages = state.get("messages", [])
            answer = _message_text(messages[-1]) if messages and isinstance(messages[-1], AIMessage) else ""
            return {
                "pending_tool_calls": [],
                "selected_tools": [],
                "final_answer": answer or "I couldn't find enough information to answer that request.",
            }

        allowed_tools = set(state.get("allowed_tools", []))
        selected = [call.get("name") for call in calls]
        if any(name not in allowed_tools for name in selected):
            return {
                "error": "tool_not_allowed",
                "pending_tool_calls": [],
                "selected_tools": [],
                "final_answer": "I couldn't safely complete that request.",
            }
        if state.get("tool_rounds", 0) >= MAX_TOOL_ROUNDS:
            return {
                "error": "tool_round_limit",
                "pending_tool_calls": [],
                "selected_tools": [],
                "final_answer": "I couldn't complete the request with the available helpdesk tools.",
            }
        return {"selected_tools": selected}

    async def mcp_tool_execution_node(state: AgentState) -> dict[str, Any]:
        second_check = process_question(state.get("user_question", ""))
        if not second_check.allowed or second_check.question is None:
            return {
                "error": "input_rejected_before_tool",
                "final_answer": second_check.message or "This request was rejected.",
                "pending_tool_calls": [],
            }

        tool_messages: list[ToolMessage] = []
        results = list(state.get("tool_results", []))
        sources = list(state.get("sources", []))
        tools_used = list(state.get("tools_used", []))
        tool_errors = list(state.get("tool_errors", []))

        for call in state.get("pending_tool_calls", []):
            name = call["name"]
            call_id = call.get("id") or f"workmate-{len(results)}"
            try:
                arguments = validate_tool_arguments(
                    name,
                    call.get("args", {}),
                    requested_employee_id=state.get("employee_id"),
                    user_question=second_check.question,
                )
            except (TypeError, ValueError):
                tool_messages.append(
                    ToolMessage(
                        content=TOOL_CONTENT_ERROR,
                        tool_call_id=call_id,
                        name=name,
                    )
                )
                tool_errors.append(name)
                continue

            tools_used.append(name)
            try:
                raw_result = await mcp_client.call_tool(name, arguments)
                safe_result = sanitize_tool_result(raw_result)
            except MCPToolError:
                safe_result = {"available": False, "message": TOOL_CONTENT_ERROR}
                tool_errors.append(name)
            except Exception:
                safe_result = {"available": False, "message": TOOL_CONTENT_ERROR}
                tool_errors.append(name)

            results.append({"tool": name, "result": safe_result})
            sources.extend(extract_policy_sources(name, safe_result))
            tool_messages.append(
                ToolMessage(
                    content=json.dumps(safe_result, ensure_ascii=False, default=str),
                    tool_call_id=call_id,
                    name=name,
                )
            )

        return {
            "messages": tool_messages,
            "pending_tool_calls": [],
            "tool_rounds": state.get("tool_rounds", 0) + 1,
            "tools_used": list(dict.fromkeys(tools_used)),
            "tool_results": results,
            "sources": sources,
            "tool_errors": tool_errors,
        }

    ticket_workflow_node = build_ticket_workflow_node(mcp_client)

    def output_guardrail_node(state: AgentState) -> dict[str, Any]:
        safe_response = {
            "answer": state.get("final_answer") or "I couldn't safely complete that request.",
            "sources": state.get("sources", []),
        }
        safe_response = process_response(safe_response)
        messages = state.get("messages", [])
        sanitized_messages = []
        for message in messages:
            safe_content = process_response(message.content)
            if safe_content != message.content:
                sanitized_messages.append(
                    message.model_copy(update={"content": safe_content})
                )
        removals = _history_removals(messages)
        result: dict[str, Any] = {
            "final_answer": safe_response["answer"],
            "sources": safe_response["sources"],
        }
        if sanitized_messages or removals:
            result["messages"] = [*sanitized_messages, *removals]
        return result

    def route_after_input(
        state: AgentState,
    ) -> Literal["trim_history", "output_guardrail"]:
        return "trim_history" if state.get("input_allowed") else "output_guardrail"

    def route_after_classification(state: AgentState) -> Literal["agent", "output_guardrail"]:
        return "output_guardrail" if state.get("error") else "agent"

    def route_after_tool_decision(state: AgentState) -> Literal["tools", "output_guardrail"]:
        return "tools" if state.get("selected_tools") else "output_guardrail"

    workflow = StateGraph(AgentState)
    workflow.add_node("input_guardrail", input_guardrail_node)
    workflow.add_node("trim_history", trim_conversation_node)
    workflow.add_node("ticket_workflow", ticket_workflow_node)
    workflow.add_node("question_classification", question_classification_node)
    workflow.add_node("agent_response", agent_response_node)
    workflow.add_node("tool_decision", tool_decision_node)
    workflow.add_node("mcp_tool_execution", mcp_tool_execution_node)
    workflow.add_node("output_guardrail", output_guardrail_node)
    workflow.add_edge(START, "input_guardrail")
    workflow.add_conditional_edges(
        "input_guardrail",
        route_after_input,
        {
            "trim_history": "trim_history",
            "output_guardrail": "output_guardrail",
        },
    )
    workflow.add_edge("trim_history", "ticket_workflow")
    workflow.add_conditional_edges(
        "ticket_workflow",
        route_after_ticket_workflow,
        {
            "question_classification": "question_classification",
            "output_guardrail": "output_guardrail",
        },
    )
    workflow.add_conditional_edges(
        "question_classification",
        route_after_classification,
        {"agent": "agent_response", "output_guardrail": "output_guardrail"},
    )
    workflow.add_edge("agent_response", "tool_decision")
    workflow.add_conditional_edges(
        "tool_decision",
        route_after_tool_decision,
        {"tools": "mcp_tool_execution", "output_guardrail": "output_guardrail"},
    )
    workflow.add_edge("mcp_tool_execution", "agent_response")
    workflow.add_edge("output_guardrail", END)
    return workflow.compile(checkpointer=checkpointer)
