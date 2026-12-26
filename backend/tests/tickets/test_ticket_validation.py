from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.mcp.schemas import TicketDraftInput
from app.mcp.tools.ticket_tools import create_ticket


@pytest.mark.parametrize(
    "values",
    [
        {"category": "Finance", "description": "Payroll issue", "priority": "Medium"},
        {"category": "HR", "description": "Leave issue", "priority": "Urgent"},
        {"category": "IT", "description": "   ", "priority": "Low"},
        {"category": "IT", "description": "x" * 1001, "priority": "High"},
        {"category": "HR", "description": "Bad\x00 text", "priority": "Low"},
    ],
)
def test_ticket_draft_rejects_invalid_fields(values):
    with pytest.raises(ValidationError):
        TicketDraftInput.model_validate(values)


@pytest.mark.parametrize(
    "arguments",
    [
        {"category": "Finance", "description": "Issue details", "priority": "Medium"},
        {"category": "HR", "description": "Leave issue", "priority": "Urgent"},
        {"category": "IT", "description": "", "priority": "Low"},
        {"category": "IT", "description": "x" * 1001, "priority": "High"},
    ],
)
def test_mcp_create_tool_returns_safe_validation_error(arguments):
    result = create_ticket(
        employee_id="E100",
        request_key=str(uuid4()),
        **arguments,
    )

    assert result.created is False
    assert result.error == "invalid_input"


def test_invalid_idempotency_key_is_rejected_without_database_access(monkeypatch):
    monkeypatch.setattr(
        "app.mcp.tools.ticket_tools.database_session",
        lambda: pytest.fail("invalid input must stop before database access"),
    )

    result = create_ticket(
        employee_id="E100",
        category="IT",
        description="VPN access is denied.",
        priority="Medium",
        request_key="not-a-uuid",
    )

    assert result.error == "invalid_input"

