"""Seed five demonstration employees, leave balances, and support tickets.

The demo database shipped empty, so every MCP evaluation question returned
"employee not found". This script inserts clearly fictional demonstration
records so the employee tools can be evaluated against real database rows.

The script is idempotent: records are matched on employee_number, leave type,
and request_key, so re-running it updates the same rows instead of duplicating
them. It never deletes anything.

Run from backend/:

    .\\.venv312\\Scripts\\python.exe scripts\\seed_demo_employees.py
"""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.db.init_db import create_tables  # noqa: E402
from app.db.session import get_session_factory  # noqa: E402
from app.models.employee import Employee  # noqa: E402
from app.models.leave_balance import LeaveBalance  # noqa: E402
from app.models.support_ticket import SupportTicket  # noqa: E402

DEMO_EMPLOYEES = [
    {
        "employee_number": "E101",
        "full_name": "Aarav Menon",
        "email": "aarav.menon@example.com",
        "department": "People Operations",
        "designation": "HR Generalist",
        "leave": {
            "Annual": Decimal("14.00"),
            "Sick": Decimal("8.00"),
            "Casual": Decimal("4.00"),
        },
    },
    {
        "employee_number": "E102",
        "full_name": "Priya Sharma",
        "email": "priya.sharma@example.com",
        "department": "Engineering",
        "designation": "Software Engineer",
        "leave": {
            "Annual": Decimal("9.50"),
            "Sick": Decimal("6.00"),
            "Casual": Decimal("2.00"),
        },
    },
    {
        "employee_number": "E103",
        "full_name": "Daniel Okafor",
        "email": "daniel.okafor@example.com",
        "department": "IT Support",
        "designation": "Systems Administrator",
        "leave": {
            "Annual": Decimal("18.00"),
            "Sick": Decimal("10.00"),
            "Casual": Decimal("5.00"),
        },
    },
    {
        "employee_number": "E104",
        "full_name": "Mei Lin Chen",
        "email": "mei.chen@example.com",
        "department": "Finance",
        "designation": "Financial Analyst",
        "leave": {
            "Annual": Decimal("5.00"),
            "Sick": Decimal("4.00"),
            "Casual": Decimal("1.00"),
        },
    },
    {
        "employee_number": "E105",
        "full_name": "Sofia Ramirez",
        "email": "sofia.ramirez@example.com",
        "department": "Sales",
        "designation": "Account Executive",
        "leave": {
            "Annual": Decimal("12.50"),
            "Sick": Decimal("7.00"),
            "Casual": Decimal("3.00"),
        },
    },
]

DEMO_TICKETS = [
    {
        "employee_number": "E102",
        "subject": "Cannot sign in to the corporate email account",
        "category": "IT",
        "priority": "High",
        "status": "open",
        "description": (
            "Demo record. Sign-in is rejected after the password reset prompt."
        ),
        "request_key": "seed-demo-ticket-e102-email-001",
    },
    {
        "employee_number": "E102",
        "subject": "Laptop replacement request",
        "category": "IT",
        "priority": "Medium",
        "status": "in_progress",
        "description": (
            "Demo record. The device battery no longer holds a charge."
        ),
        "request_key": "seed-demo-ticket-e102-laptop-002",
    },
    {
        "employee_number": "E103",
        "subject": "Access request for the monitoring dashboard",
        "category": "IT",
        "priority": "Low",
        "status": "open",
        "description": "Demo record. Read-only access is needed for on-call duty.",
        "request_key": "seed-demo-ticket-e103-access-001",
    },
]


def _upsert_employee(session: Session, record: dict) -> Employee:
    employee = session.scalars(
        select(Employee).where(
            Employee.employee_number == record["employee_number"]
        )
    ).first()
    if employee is None:
        employee = Employee(employee_number=record["employee_number"])
        session.add(employee)
    employee.full_name = record["full_name"]
    employee.email = record["email"]
    employee.department = record["department"]
    employee.designation = record["designation"]
    session.flush()

    for leave_type, days in record["leave"].items():
        balance = session.scalars(
            select(LeaveBalance).where(
                LeaveBalance.employee_id == employee.id,
                LeaveBalance.leave_type == leave_type,
            )
        ).first()
        if balance is None:
            balance = LeaveBalance(
                employee_id=employee.id, leave_type=leave_type
            )
            session.add(balance)
        balance.balance_days = days
    session.flush()
    return employee


def _upsert_ticket(session: Session, employee: Employee, record: dict) -> None:
    ticket = session.scalars(
        select(SupportTicket).where(
            SupportTicket.request_key == record["request_key"]
        )
    ).first()
    if ticket is None:
        ticket = SupportTicket(request_key=record["request_key"])
        session.add(ticket)
    ticket.employee_id = employee.id
    ticket.subject = record["subject"]
    ticket.category = record["category"]
    ticket.description = record["description"]
    ticket.priority = record["priority"]
    ticket.status = record["status"]


def seed() -> tuple[int, int, int]:
    create_tables()
    session_factory = get_session_factory()
    with session_factory() as session:
        employees = {
            record["employee_number"]: _upsert_employee(session, record)
            for record in DEMO_EMPLOYEES
        }
        for record in DEMO_TICKETS:
            _upsert_ticket(session, employees[record["employee_number"]], record)
        session.commit()

        employee_count = len(
            session.scalars(select(Employee.employee_number)).all()
        )
        balance_count = len(session.scalars(select(LeaveBalance.id)).all())
        ticket_count = len(session.scalars(select(SupportTicket.id)).all())
    return employee_count, balance_count, ticket_count


if __name__ == "__main__":
    employees, balances, tickets = seed()
    print(
        f"Demo data seeded. employees={employees} "
        f"leave_balances={balances} support_tickets={tickets}"
    )
