from contextlib import contextmanager
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.config import settings
from app.mcp.tools import ticket_tools
from app.models.employee import Employee
from app.models.support_ticket import SupportTicket


@pytest.fixture
def ticket_database(monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Employee.__table__.create(engine)
    SupportTicket.__table__.create(engine)
    with Session(engine) as session:
        session.add(
            Employee(
                employee_number="E100",
                full_name="Demo Employee",
                email="demo@example.test",
            )
        )
        session.commit()

    @contextmanager
    def database_session():
        with Session(engine, expire_on_commit=False) as session:
            yield session

    monkeypatch.setattr(ticket_tools, "database_session", database_session)
    monkeypatch.setattr(settings, "demo_employee_id", "E100")
    yield engine
    engine.dispose()


def create_request(*, category="IT", description="Laptop will not start.", priority="Medium", key=None, employee="E100"):
    return ticket_tools.create_ticket(
        employee_id=employee,
        category=category,
        description=description,
        priority=priority,
        request_key=key or str(uuid4()),
    )


@pytest.mark.parametrize(
    ("category", "description", "priority"),
    [
        ("HR", "My annual leave request is missing.", "Low"),
        ("IT", "My company laptop will not start.", "High"),
    ],
)
def test_create_ticket_writes_valid_hr_and_it_tickets(ticket_database, category, description, priority):
    result = create_request(category=category, description=description, priority=priority)

    assert result.created is True
    assert result.ticket_id > 0
    assert result.display_id == f"TKT-{result.ticket_id:04d}"
    assert result.status == "Open"
    assert result.category == category
    assert result.priority == priority
    with Session(ticket_database) as session:
        ticket = session.get(SupportTicket, result.ticket_id)
    assert ticket.employee_id == 1
    assert ticket.created_at is not None
    assert ticket.description == description


def test_ticket_ids_are_unique_for_distinct_requests(ticket_database):
    first = create_request()
    second = create_request(description="VPN access is denied.")

    assert first.ticket_id != second.ticket_id


def test_repeated_request_key_returns_existing_ticket_without_duplicate(ticket_database):
    request_key = str(uuid4())
    first = create_request(key=request_key)
    retry = create_request(key=request_key)

    assert retry.created is True
    assert retry.ticket_id == first.ticket_id
    assert "already created" in retry.message
    with Session(ticket_database) as session:
        assert len(session.scalars(select(SupportTicket)).all()) == 1


def test_same_request_key_with_different_details_is_rejected(ticket_database):
    request_key = str(uuid4())
    create_request(key=request_key)
    result = create_request(key=request_key, description="My account is locked.")

    assert result.created is False
    assert result.error == "idempotency_conflict"


def test_pii_is_redacted_before_ticket_is_saved(ticket_database):
    result = create_request(description="Laptop is broken; contact person@example.com.")

    assert "person@example.com" not in result.description
    with Session(ticket_database) as session:
        ticket = session.get(SupportTicket, result.ticket_id)
    assert "person@example.com" not in ticket.description
    assert "[EMAIL REDACTED]" in ticket.description


def test_database_failure_returns_safe_result_and_does_not_log_exception_details(monkeypatch, caplog):
    @contextmanager
    def unavailable():
        raise RuntimeError("private database details")
        yield

    monkeypatch.setattr(ticket_tools, "database_session", unavailable)
    monkeypatch.setattr(settings, "demo_employee_id", "E100")

    result = create_request()

    assert result.created is False
    assert result.error == "database_unavailable"
    assert "private database details" not in caplog.text

