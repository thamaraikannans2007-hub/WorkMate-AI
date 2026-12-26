import re
from datetime import UTC, datetime
from uuid import uuid4

from langchain_core.messages import AIMessage, HumanMessage

from app.agent.schemas import ConversationMessage
from app.agent.state import AgentState

_CONTEXT_REFERENCE = re.compile(
    r"\b(?:it|that|this|those|them|same|previous|before|above|yes|no|"
    r"confirm(?:ed)?|cancel(?:led|ing)?|hr|it|"
    r"go\s+ahead|please\s+do|proceed|never\s+mind)\b",
    re.IGNORECASE,
)


def new_conversation_id() -> str:
    return str(uuid4())


def thread_config(conversation_id: str) -> dict[str, dict[str, str]]:
    return {"configurable": {"thread_id": conversation_id}}


async def initialize_conversation(graph, conversation_id: str) -> None:
    await graph.aupdate_state(
        thread_config(conversation_id),
        {"conversation_created_at": datetime.now(UTC).isoformat()},
    )


def conversation_messages(state: AgentState) -> list[ConversationMessage]:
    messages: list[ConversationMessage] = []
    for message in state.get("messages", []):
        if isinstance(message, HumanMessage):
            messages.append(
                ConversationMessage(role="user", content=str(message.content))
            )
        elif isinstance(message, AIMessage) and not message.tool_calls:
            content = message.content
            if isinstance(content, str) and content.strip():
                messages.append(ConversationMessage(role="assistant", content=content))
    return messages


def has_conversation_state(snapshot) -> bool:
    values = snapshot.values or {}
    return bool(values.get("conversation_created_at") or values.get("messages"))


def is_employee_specific_turn(question: str, employee_id: str | None) -> bool:
    if employee_id is not None:
        return True
    from app.agent.tools import classify_tools, extract_employee_id

    current_employee_id = extract_employee_id(question)
    selected = classify_tools(question, current_employee_id)
    return bool(
        current_employee_id
        or set(selected)
        & {
            "get_employee_details",
            "get_leave_balance",
            "get_employee_tickets",
            "get_ticket_details",
        }
    )


def is_contextual_followup(question: str) -> bool:
    return bool(_CONTEXT_REFERENCE.search(question))
