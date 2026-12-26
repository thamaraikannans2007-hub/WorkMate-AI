import re
from typing import Any

from app.guardrails.input_guardrail import detect_prompt_injection, process_question
from app.guardrails.output_guardrail import process_response
from app.mcp.tools.validation import validate_employee_id, validate_ticket_id

_EMPLOYEE_ID = re.compile(r"\b[A-Z]{1,6}[-_]?[0-9]{2,12}\b", re.IGNORECASE)
_TICKET_ID = re.compile(
    r"\b(?:ticket|case)\s*(?:id|number|#)?\s*#?\s*([0-9]{1,10})\b",
    re.IGNORECASE,
)
_BALANCE_REQUEST = re.compile(
    r"\b(?:balance|remaining|left|available|entitlement)\b|"
    r"\bhow\s+many\s+(?:leave|sick|annual|vacation|days?\s+off)",
    re.IGNORECASE,
)
_TICKET_REQUEST = re.compile(r"\b(?:tickets?|cases?)\b", re.IGNORECASE)
_EMPLOYEE_DETAILS_REQUEST = re.compile(
    r"\b(?:details?|information|name|department|designation|manager|"
    r"who\s+is|employee\s+id|employee\s+number)\b",
    re.IGNORECASE,
)
_POLICY_REQUEST = re.compile(
    r"\b(?:polic(?:y|ies)|procedure|rules?|guidelines?|entitlement|"
    r"how\s+should\s+i|how\s+do\s+i\s+request|"
    r"account|password|log\s*in|login|access\s+my|cannot\s+access|"
    r"can't\s+access|it\s+support|help\s*desk|vpn|wi-?fi|printer|laptop|"
    r"software|hardware|phishing|security)\b",
    re.IGNORECASE,
)


def extract_employee_id(question: str) -> str | None:
    match = _EMPLOYEE_ID.search(question)
    return validate_employee_id(match.group()) if match else None


def classify_tools(question: str, requested_employee_id: str | None = None) -> list[str]:
    """Choose a small set of existing MCP tools from clear question intent."""
    employee_id_in_question = extract_employee_id(question)
    if (
        requested_employee_id
        and employee_id_in_question
        and requested_employee_id.casefold() != employee_id_in_question.casefold()
    ):
        return []

    employee_id = requested_employee_id or employee_id_in_question
    allowed: list[str] = []
    has_ticket_request = bool(_TICKET_REQUEST.search(question))

    if has_ticket_request:
        if _TICKET_ID.search(question):
            allowed.append("get_ticket_details")
        elif employee_id:
            allowed.append("get_employee_tickets")
        return allowed

    is_balance_request = bool(_BALANCE_REQUEST.search(question)) and bool(
        re.search(r"\b(?:leave|sick|annual|vacation|days?\s+off)\b", question, re.I)
    )
    if is_balance_request and employee_id:
        allowed.append("get_leave_balance")

    if employee_id and _EMPLOYEE_DETAILS_REQUEST.search(question) and not is_balance_request:
        allowed.append("get_employee_details")

    if _POLICY_REQUEST.search(question):
        allowed.append("search_policy_documents")

    return list(dict.fromkeys(allowed))


def validate_tool_arguments(
    tool_name: str,
    arguments: dict[str, Any],
    *,
    requested_employee_id: str | None,
    user_question: str,
) -> dict[str, Any]:
    """Validate and normalize a model-produced argument map before MCP calls."""
    if not isinstance(arguments, dict):
        raise ValueError("Tool arguments must be an object.")

    employee_tools = {
        "get_employee_details",
        "get_leave_balance",
        "get_employee_tickets",
    }
    if tool_name in employee_tools:
        if set(arguments) - {"employee_id"}:
            raise ValueError("Employee tool arguments are invalid.")
        if requested_employee_id is None:
            raise ValueError("An employee number is required for this tool.")
        supplied_id = arguments.get("employee_id") or requested_employee_id
        normalized_id = validate_employee_id(supplied_id)
        if (
            requested_employee_id
            and normalized_id.casefold() != requested_employee_id.casefold()
        ):
            raise ValueError("The requested employee number does not match the question.")
        return {"employee_id": normalized_id}

    if tool_name == "get_ticket_details":
        if set(arguments) != {"ticket_id"}:
            raise ValueError("Ticket tool arguments are invalid.")
        requested_ticket = _TICKET_ID.search(user_question)
        if requested_ticket is None:
            raise ValueError("A ticket number is required for this tool.")
        if validate_ticket_id(str(arguments["ticket_id"])) != validate_ticket_id(
            requested_ticket.group(1)
        ):
            raise ValueError("The ticket number does not match the question.")
        return {"ticket_id": str(validate_ticket_id(str(arguments["ticket_id"])))}

    if tool_name == "search_policy_documents":
        if set(arguments) - {"question"}:
            raise ValueError("Policy tool arguments are invalid.")
        candidate = arguments.get("question") or user_question
        decision = process_question(candidate)
        if not decision.allowed or decision.question is None:
            raise ValueError("Policy tool question was rejected by input guardrails.")
        return {"question": decision.question}

    raise ValueError("The requested helpdesk tool is not allowed.")


def sanitize_tool_result(value: Any) -> Any:
    safe_value = process_response(value)
    if _contains_injection_text(safe_value):
        return {
            "available": False,
            "message": "Tool content was withheld because it contained unsafe instructions.",
        }
    return safe_value


def _contains_injection_text(value: Any) -> bool:
    if isinstance(value, str):
        return detect_prompt_injection(value)
    if isinstance(value, dict):
        return any(_contains_injection_text(item) for item in value.values())
    if isinstance(value, (list, tuple)):
        return any(_contains_injection_text(item) for item in value)
    return False


def extract_policy_sources(tool_name: str, value: Any) -> list[dict[str, Any]]:
    if tool_name != "search_policy_documents" or not isinstance(value, dict):
        return []

    sources: list[dict[str, Any]] = []
    for item in value.get("results", []):
        if not isinstance(item, dict):
            continue
        filename = item.get("filename")
        category = item.get("category")
        if not filename or category not in {"HR", "IT"}:
            continue
        metadata = {
            key: item[key]
            for key in ("filename", "category", "page_number")
            if key in item
        }
        sources.append(
            {
                "filename": filename,
                "category": category,
                "page_number": item.get("page_number"),
                "similarity_score": item.get("similarity_score"),
                "metadata": metadata,
                "excerpt": item.get("chunk_text", ""),
            }
        )
    return sources
