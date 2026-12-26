from typing import Annotated, Any, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict, total=False):
    messages: Annotated[list[BaseMessage], add_messages]
    user_question: str
    employee_id: str | None
    conversation_id: str | None
    conversation_created_at: str | None
    context_followup_allowed: bool
    pending_ticket: dict[str, Any] | None
    ticket_workflow_handled: bool
    input_allowed: bool
    input_error: str | None
    allowed_tools: list[str]
    selected_tools: list[str]
    pending_tool_calls: list[dict[str, Any]]
    tool_rounds: int
    tools_used: list[str]
    tool_results: list[dict[str, Any]]
    sources: list[dict[str, Any]]
    final_answer: str
    error: str | None
    tool_errors: list[str]
