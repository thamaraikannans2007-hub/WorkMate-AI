from typing import Any

from pydantic import ValidationError

from app.agent.state import AgentState
from app.guardrails.output_guardrail import process_response
from app.mcp.schemas import TicketCreationResult, TicketDraftInput


def ticket_response_fields(state: AgentState) -> dict[str, Any]:
    pending = state.get("pending_ticket")
    preview = None
    if isinstance(pending, dict) and pending.get("status") == "preview":
        try:
            preview = TicketDraftInput.model_validate(
                {
                    "category": pending.get("category"),
                    "description": process_response(pending.get("description")),
                    "priority": pending.get("priority"),
                }
            )
        except (TypeError, ValidationError):
            preview = None

    ticket = None
    for item in reversed(state.get("tool_results", [])):
        if not isinstance(item, dict) or item.get("tool") != "create_ticket":
            continue
        result = item.get("result")
        if hasattr(result, "model_dump"):
            result = result.model_dump(mode="json")
        if isinstance(result, dict):
            try:
                ticket = TicketCreationResult.model_validate(process_response(result))
            except (TypeError, ValidationError):
                ticket = None
        break
    return {"ticket_preview": preview, "ticket": ticket}
