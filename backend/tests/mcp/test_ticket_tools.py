from datetime import datetime, timezone
from unittest.mock import Mock

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import SQLAlchemyError

from app.mcp.tools import ticket_tools
from app.models.employee import Employee
from app.models.support_ticket import SupportTicket


def demo_employee() -> Employee:
    return Employee(
        id=7,
        employee_number="E102",
        full_name="Demo Employee",
        email="demo@example.invalid",
    )


def demo_ticket(ticket_id: int, employee_id: int = 7) -> SupportTicket:
    return SupportTicket(
        id=ticket_id,
        employee_id=employee_id,
        subject="Laptop access",
        category="IT",
        description="VPN access is unavailable.",
        priority="high",
        status="open",
        created_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
    )


def test_get_employee_tickets_returns_multiple_owned_tickets(patch_database_session):
    session = Mock()
    session.scalar.return_value = demo_employee()
    session.scalars.return_value.all.return_value = [demo_ticket(31), demo_ticket(30)]
    patch_database_session(ticket_tools, session)

    result = ticket_tools.get_employee_tickets("E102")

    assert [ticket.ticket_id for ticket in result.tickets] == [31, 30]
    assert result.tickets[0].category == "IT"
    assert result.tickets[0].created_at == "2026-01-02T00:00:00+00:00"

    statement = session.scalars.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    assert "employee_id" in str(compiled)
    assert 7 in compiled.params.values()


def test_get_employee_tickets_returns_empty_list_for_employee_without_tickets(
    patch_database_session,
):
    session = Mock()
    session.scalar.return_value = demo_employee()
    session.scalars.return_value.all.return_value = []
    patch_database_session(ticket_tools, session)

    result = ticket_tools.get_employee_tickets("E102")

    assert result.found is True
    assert result.tickets == []
    assert result.message == "No tickets found."


def test_get_employee_tickets_returns_not_found_for_unknown_employee(
    patch_database_session,
):
    session = Mock()
    session.scalar.return_value = None
    patch_database_session(ticket_tools, session)

    result = ticket_tools.get_employee_tickets("E404")

    assert result.found is False
    assert result.tickets == []
    session.scalars.assert_not_called()


def test_employee_ticket_tool_rejects_empty_employee_id():
    with pytest.raises(ValueError, match="must not be empty"):
        ticket_tools.get_employee_tickets(" ")


def test_get_ticket_details_returns_requested_fields(patch_database_session):
    session = Mock()
    session.execute.return_value.first.return_value = (demo_ticket(31), demo_employee())
    patch_database_session(ticket_tools, session)

    result = ticket_tools.get_ticket_details("31")

    assert result.model_dump() == {
        "found": True,
        "ticket_id": 31,
        "employee_id": "E102",
        "category": "IT",
        "description": "VPN access is unavailable.",
        "priority": "high",
        "status": "open",
        "created_at": "2026-01-02T00:00:00+00:00",
        "error": None,
        "message": "Ticket details retrieved.",
    }


def test_ticket_tool_redacts_pii_from_ticket_description(patch_database_session):
    ticket = demo_ticket(31)
    ticket.description = "Contact rahul@example.com or call 98765 43210."
    session = Mock()
    session.execute.return_value.first.return_value = (ticket, demo_employee())
    patch_database_session(ticket_tools, session)

    result = ticket_tools.get_ticket_details("31")

    assert "rahul@example.com" not in result.description
    assert "98765 43210" not in result.description
    assert "[EMAIL REDACTED]" in result.description
    assert "[PHONE REDACTED]" in result.description


def test_get_ticket_details_returns_not_found(patch_database_session):
    session = Mock()
    session.execute.return_value.first.return_value = None
    patch_database_session(ticket_tools, session)

    result = ticket_tools.get_ticket_details("999")

    assert result.found is False
    assert result.message == "Ticket not found."


@pytest.mark.parametrize("ticket_id", ["", "abc", "0", "-5", "2147483648"])
def test_get_ticket_details_rejects_invalid_ids(ticket_id):
    with pytest.raises(ValueError):
        ticket_tools.get_ticket_details(ticket_id)


def test_get_ticket_details_returns_safe_database_error(patch_database_session):
    session = Mock()
    session.execute.side_effect = SQLAlchemyError("private connection detail")
    patch_database_session(ticket_tools, session)

    result = ticket_tools.get_ticket_details("31")

    assert result.error == "database_unavailable"
    assert "private connection detail" not in result.message
