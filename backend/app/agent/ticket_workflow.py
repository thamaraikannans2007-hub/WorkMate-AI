import hashlib
import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from langchain_core.messages import AIMessage

from app.agent.state import AgentState
from app.agent.tools import extract_employee_id
from app.config import settings
from app.guardrails.input_guardrail import detect_prompt_injection
from app.guardrails.output_guardrail import process_response
from app.guardrails.topic_classifier import classify_topic
from app.mcp.schemas import TicketDraftInput

_TICKET_ACTION = re.compile(
    r"\b(?:create|open|file|submit|log|raise)\b.{0,80}\b(?:tickets?|cases?)\b",
    re.IGNORECASE,
)
_TICKET_HELP_REQUEST = re.compile(
    r"\b(?:i\s+want\s+to\s+report|i\s+need\s+help\s+with)\b", re.IGNORECASE
)
_ISSUE_STATEMENT = re.compile(
    r"^(?:my|our)\b.+\b(?:not\s+working|isn't\s+working|aren't\s+working|"
    r"broken|locked|missing|crashed|won't\s+start|will\s+not\s+start|"
    r"can't\s+access|cannot\s+access|can't\s+log\s+in|cannot\s+log\s+in|"
    r"issue|problem|error)\b|"
    r"^i\s+(?:have|am\s+having)\s+(?:an?\s+)?(?:issue|problem|error)\b|"
    r"^i\s+(?:can't|cannot|am\s+unable\s+to)\s+(?:access|log\s+in|use)\b",
    re.IGNORECASE,
)
_SOLUTION_QUESTION = re.compile(
    r"\b(?:what\s+(?:should|can)\s+i\s+do|how\s+(?:can|do)\s+i|"
    r"what\s+can\s+i\s+try|any\s+(?:suggestions?|advice))\b",
    re.IGNORECASE,
)
_TICKET_PREFIX = re.compile(
    r"^\s*(?:please\s+)?(?:i\s+(?:want|need)\s+to\s+)?"
    r"(?:create|open|file|submit|log|raise)\s+(?:an?\s+)?"
    r"(?:(?:hr|it)\s+)?(?:support\s+)?(?:ticket|case)\s*"
    r"(?:(?:for|about|regarding|because\s+of)\s+)?",
    re.IGNORECASE,
)
_REPORT_PREFIX = re.compile(
    r"^\s*i\s+want\s+to\s+report\s+(?:an?\s+)?", re.IGNORECASE
)
_HELP_PREFIX = re.compile(r"^\s*i\s+need\s+help\s+with\s+", re.IGNORECASE)
_EXPLICIT_CATEGORY = re.compile(
    r"\b(HR|IT)\s+(?:support|help\s*desk|tickets?|cases?|issues?|problems?|concerns?)\b",
    re.IGNORECASE,
)
_HIGH_PRIORITY = re.compile(r"\b(?:urgent|critical|high\s+priority|asap)\b", re.I)
_LOW_PRIORITY = re.compile(r"\blow\s+priority\b", re.I)
_CONFIRM = re.compile(
    r"^(?:yes|yes\s+please|yes\s*,?\s*create\s+it|create\s+it|"
    r"confirm|confirm\s+ticket|go\s+ahead|go\s+ahead\s+and\s+create\s+it|"
    r"please\s+do|that(?:'s|\s+is)\s+correct|looks\s+good|proceed)[.!\s]*$",
    re.IGNORECASE,
)
_CANCEL = re.compile(
    r"^(?:no|no\s+thanks|no\s*,?\s*cancel(?:\s+it)?|cancel|cancel\s+it|don't\s+create\s+it|"
    r"do\s+not\s+create\s+it|stop|never\s+mind)[.!\s]*$",
    re.IGNORECASE,
)
_WEAK_DESCRIPTION = re.compile(
    r"^(?:(?:hr|it)\s+)?(?:support\s+)?(?:ticket|case|issue|problem|help)\.?$",
    re.IGNORECASE,
)
_DETAIL_SIGNAL = re.compile(
    r"\b(?:issue|problem|error|not|can't|cannot|won't|unable|broken|locked|"
    r"missing|failed|crashed|slow|incorrect|denied|request|correction|dispute|"
    r"urgent|access|reset|reimburse|approve|approval)\b",
    re.IGNORECASE,
)


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _ticket_request(question: str) -> bool:
    if _TICKET_ACTION.search(question):
        return True
    if _SOLUTION_QUESTION.search(question):
        return False
    return bool(
        _TICKET_HELP_REQUEST.search(question)
        or _ISSUE_STATEMENT.search(question)
        or re.search(r"\bnot\s+starting\b", question, re.IGNORECASE)
    )


def _category(question: str) -> str | None:
    if question.strip().upper() in {"HR", "IT"}:
        return question.strip().upper()
    labels = {
        match.group(1).upper() for match in _EXPLICIT_CATEGORY.finditer(question)
    }
    if len(labels) == 1:
        return labels.pop()
    if len(labels) > 1:
        return None
    category_context = _TICKET_PREFIX.sub("", question, count=1)
    category_context = _REPORT_PREFIX.sub("", category_context, count=1)
    category_context = _HELP_PREFIX.sub("", category_context, count=1)
    category_context = re.sub(r"\b(?:tickets?|cases?|support)\b", " ", category_context, flags=re.I)
    topic = classify_topic(category_context)
    return topic.upper() if topic in {"hr", "it"} else None


def _description(question: str) -> str | None:
    candidate = _TICKET_PREFIX.sub("", question, count=1)
    candidate = _REPORT_PREFIX.sub("", candidate, count=1)
    candidate = _HELP_PREFIX.sub("", candidate, count=1)
    candidate = re.sub(r"^\s*(?:my|our)\s+", "", candidate, flags=re.IGNORECASE)
    candidate = re.sub(r"\s+", " ", candidate).strip(" \t\r\n.,;:")
    if (
        len(candidate) < 8
        or _WEAK_DESCRIPTION.fullmatch(candidate)
        or (_HELP_PREFIX.match(question) and not _DETAIL_SIGNAL.search(candidate))
        or not _DETAIL_SIGNAL.search(candidate)
    ):
        return None
    return candidate[0].upper() + candidate[1:]


def _priority(question: str) -> str:
    if _HIGH_PRIORITY.search(question):
        return "High"
    if _LOW_PRIORITY.search(question):
        return "Low"
    return "Medium"


def _preview_digest(draft: dict[str, Any]) -> str:
    fields = {
        key: draft[key]
        for key in (
            "conversation_id",
            "request_key",
            "category",
            "description",
            "priority",
            "created_at",
        )
    }
    serialized = json.dumps(fields, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _new_draft(conversation_id: str, question: str) -> dict[str, Any]:
    draft: dict[str, Any] = {
        "conversation_id": conversation_id,
        "request_key": str(uuid4()),
        "category": _category(question),
        "description": process_response(_description(question)),
        "priority": _priority(question),
        "created_at": datetime.now(UTC).isoformat(),
        "status": "collecting",
    }
    return draft


def _valid_pending(draft: object, conversation_id: str, now: datetime) -> bool:
    if not isinstance(draft, dict) or draft.get("conversation_id") != conversation_id:
        return False
    try:
        created_at = datetime.fromisoformat(str(draft["created_at"]))
        if created_at.tzinfo is None:
            return False
        age = now - created_at
        if age < timedelta(0) or age > timedelta(
            minutes=settings.ticket_confirmation_expiry_minutes
        ):
            return False
        if not isinstance(draft.get("request_key"), str):
            return False
        if draft.get("status") not in {"collecting", "preview"}:
            return False
        if draft.get("status") == "preview":
            return draft.get("preview_hash") == _preview_digest(draft)
    except (KeyError, TypeError, ValueError):
        return False
    return True


def _message(answer: str) -> dict[str, Any]:
    safe_answer = process_response(answer)
    return {
        "final_answer": safe_answer,
        "messages": [AIMessage(content=safe_answer)],
        "ticket_workflow_handled": True,
    }


def _collecting_answer(draft: dict[str, Any]) -> str:
    missing = []
    if not draft.get("category"):
        missing.append("whether this is an HR or IT issue")
    if not draft.get("description"):
        missing.append("a brief description of the issue (up to 1,000 characters)")
    if len(missing) == 2:
        return "Please tell me whether this is an HR or IT issue and briefly describe the issue (up to 1,000 characters)."
    if not draft.get("category"):
        return "Is this an HR or IT support issue?"
    return "Please briefly describe the issue (up to 1,000 characters)."


def _preview_answer(draft: dict[str, Any]) -> str:
    return (
        "I can create this support ticket after your confirmation:\n\n"
        f"Category: {draft['category']}\n"
        f"Description: {draft['description']}\n"
        f"Priority: {draft['priority']}\n\n"
        "Reply yes, create it to submit this ticket, or cancel to discard it."
    )


def _add_result_state(
    result: dict[str, Any], *, tool_result: Any, tool_error: bool = False
) -> dict[str, Any]:
    results = list(result.get("tool_results", []))
    results.append({"tool": "create_ticket", "result": process_response(tool_result)})
    result["tool_results"] = results
    result["tools_used"] = list(dict.fromkeys([*result.get("tools_used", []), "create_ticket"]))
    if tool_error:
        result["tool_errors"] = list(
            dict.fromkeys([*result.get("tool_errors", []), "create_ticket"])
        )
    return result


def build_ticket_workflow_node(mcp_client):
    async def ticket_workflow_node(state: AgentState) -> dict[str, Any]:
        question = _text(state.get("user_question"))
        conversation_id = _text(state.get("conversation_id"))
        existing = state.get("pending_ticket")
        if detect_prompt_injection(question):
            return _message("I can't process requests that try to override security controls or access protected information.")

        if not existing and not _ticket_request(question):
            if _CONFIRM.fullmatch(question) or _CANCEL.fullmatch(question):
                return _message("There is no support ticket preview awaiting a response.")
            return {"ticket_workflow_handled": False}

        if state.get("employee_id") is not None or extract_employee_id(question):
            return _message(
                "I can't use an employee number from a message or request field to verify ticket ownership. Configure a trusted demo employee identity before creating tickets."
            )

        now = datetime.now(UTC)
        if existing is not None and not _valid_pending(existing, conversation_id, now):
            return {
                **_message("This ticket draft is no longer valid. Please start a new request."),
                "pending_ticket": None,
            }

        if existing is not None:
            if _CANCEL.fullmatch(question):
                return {
                    **_message("Ticket creation was cancelled. No ticket was created."),
                    "pending_ticket": None,
                }
            if existing.get("status") == "preview" and _CONFIRM.fullmatch(question):
                if settings.demo_employee_id is None:
                    return {
                        **_message(
                            "Ticket creation is unavailable because this local demo has no configured employee identity."
                        ),
                        "pending_ticket": existing,
                    }
                try:
                    validated = TicketDraftInput.model_validate(
                        {
                            "category": existing.get("category"),
                            "description": existing.get("description"),
                            "priority": existing.get("priority"),
                        }
                    )
                    result = await mcp_client.call_tool(
                        "create_ticket",
                        {
                            "employee_id": settings.demo_employee_id,
                            "category": validated.category,
                            "description": validated.description,
                            "priority": validated.priority,
                            "request_key": existing["request_key"],
                        },
                    )
                except Exception:
                    return _add_result_state(
                        {
                            **_message(
                                "I couldn't create the ticket right now. The preview is still available; you can retry by confirming it."
                            ),
                            "pending_ticket": existing,
                        },
                        tool_result={"created": False, "error": "database_unavailable"},
                        tool_error=True,
                    )

                result_data = result.model_dump(mode="json") if hasattr(result, "model_dump") else result
                if not isinstance(result_data, dict):
                    result_data = {}
                ticket_id = result_data.get("ticket_id")
                if result_data.get("created") is True and type(ticket_id) is int and ticket_id > 0:
                    display_id = result_data.get("display_id") or f"TKT-{result_data['ticket_id']:04d}"
                    answer = f"Your ticket has been created successfully. Ticket ID: {display_id}."
                    response_state = {
                        **_message(answer),
                        "pending_ticket": None,
                    }
                    return _add_result_state(response_state, tool_result=result_data)

                return _add_result_state(
                    {
                        **_message(
                            "I couldn't create the ticket for this demo identity. Please check the configured employee and try again."
                        ),
                        "pending_ticket": existing,
                    },
                    tool_result=result_data,
                    tool_error=True,
                )

            if existing.get("status") == "preview":
                return _message(
                    "Please reply yes, create it to submit this preview or cancel to discard it."
                )

            draft = dict(existing)
            category = _category(question)
            if category:
                draft["category"] = category
            description = _description(question)
            if description and not draft.get("description"):
                draft["description"] = process_response(description)
            elif not draft.get("description") and question.strip().upper() not in {"HR", "IT"}:
                candidate = process_response(question.strip())
                if len(candidate) >= 8 and not _WEAK_DESCRIPTION.fullmatch(candidate):
                    draft["description"] = candidate[0].upper() + candidate[1:]
            draft["priority"] = _priority(question) if _HIGH_PRIORITY.search(question) or _LOW_PRIORITY.search(question) else draft.get("priority", "Medium")
        else:
            draft = _new_draft(conversation_id, question)

        if draft.get("description") and len(draft["description"]) > 1000:
            draft["description"] = None
            answer = "Please shorten the ticket description to 1,000 characters or fewer."
            return {**_message(answer), "pending_ticket": draft}

        if not draft.get("category") or not draft.get("description"):
            draft["status"] = "collecting"
            return {**_message(_collecting_answer(draft)), "pending_ticket": draft}

        try:
            validated = TicketDraftInput.model_validate(
                {
                    "category": draft["category"],
                    "description": draft["description"],
                    "priority": draft["priority"],
                }
            )
        except Exception:
            return {
                **_message("Please provide a valid HR or IT category and a shorter description."),
                "pending_ticket": None,
            }
        draft.update(
            {
                "category": validated.category,
                "description": process_response(validated.description),
                "priority": validated.priority,
                "status": "preview",
            }
        )
        draft["preview_hash"] = _preview_digest(draft)
        return {**_message(_preview_answer(draft)), "pending_ticket": draft}

    return ticket_workflow_node
