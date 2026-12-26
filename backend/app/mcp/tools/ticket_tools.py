import logging
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.config import settings
from app.guardrails.input_guardrail import detect_prompt_injection
from app.guardrails.output_guardrail import process_response
from app.mcp.database import database_session
from app.mcp.schemas import (
    EmployeeTicketsResult,
    TicketCreationResult,
    TicketDetailsResult,
    TicketDraftInput,
    TicketSummary,
)
from app.mcp.tools.validation import validate_employee_id, validate_ticket_id
from app.models.employee import Employee
from app.models.support_ticket import SupportTicket
from app.repositories.employees import get_employee_by_number

logger = logging.getLogger(__name__)
_REQUEST_KEY_PATTERN = (
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


def _format_timestamp(value: object) -> str | None:
    return value.isoformat() if value is not None else None


def _created_result(ticket: SupportTicket, *, replay: bool = False) -> TicketCreationResult:
    safe_description = process_response(ticket.description)
    return TicketCreationResult(
        created=True,
        ticket_id=ticket.id,
        display_id=f"TKT-{ticket.id:04d}",
        category=ticket.category,
        description=safe_description,
        priority=ticket.priority,
        status=ticket.status.title(),
        created_at=_format_timestamp(ticket.created_at),
        message=(
            "The confirmed ticket was already created." if replay else "Ticket created."
        ),
    )


def _matches_request(
    ticket: SupportTicket,
    *,
    employee: Employee,
    category: str,
    description: str,
    priority: str,
) -> bool:
    return (
        ticket.employee_id == employee.id
        and ticket.category == category
        and ticket.description == description
        and ticket.priority == priority
    )


def create_ticket(
    employee_id: Annotated[
        str,
        Field(
            description="Backend-configured demonstration employee number; not caller authentication.",
            min_length=1,
            max_length=32,
        ),
    ],
    category: Annotated[
        Literal["HR", "IT"], Field(description="Ticket category: HR or IT.")
    ],
    description: Annotated[
        str,
        Field(
            description="Concise issue description. PII is redacted before storage.",
            min_length=1,
            max_length=1000,
        ),
    ],
    priority: Annotated[
        Literal["Low", "Medium", "High"],
        Field(description="Ticket priority: Low, Medium, or High."),
    ],
    request_key: Annotated[
        str,
        Field(
            description="Server-generated idempotency key bound to the confirmed preview.",
            pattern=_REQUEST_KEY_PATTERN,
        ),
    ],
) -> TicketCreationResult:
    """Create one confirmed support ticket for the configured demo employee."""
    try:
        normalized_employee_id = validate_employee_id(employee_id)
        validated = TicketDraftInput.model_validate(
            {
                "category": category,
                "description": description,
                "priority": priority,
            }
        )
        normalized_request_key = str(UUID(request_key))
    except (TypeError, ValueError):
        return TicketCreationResult(
            created=False,
            error="invalid_input",
            message="Ticket details are invalid.",
        )

    if detect_prompt_injection(validated.description):
        return TicketCreationResult(
            created=False,
            error="invalid_input",
            message="The ticket description was rejected by the input guardrail.",
        )

    if settings.demo_employee_id is None:
        return TicketCreationResult(
            created=False,
            error="identity_unavailable",
            message="Ticket creation requires a configured demonstration employee identity.",
        )
    if normalized_employee_id.casefold() != settings.demo_employee_id.casefold():
        return TicketCreationResult(
            created=False,
            error="unauthorized_employee",
            message="Ticket creation is not available for that employee identity.",
        )

    safe_description = process_response(validated.description)
    try:
        validated = TicketDraftInput.model_validate(
            {
                "category": validated.category,
                "description": safe_description,
                "priority": validated.priority,
            }
        )
    except ValueError:
        return TicketCreationResult(
            created=False,
            error="invalid_input",
            message="The redacted ticket description is invalid.",
        )

    try:
        with database_session() as session:
            employee = get_employee_by_number(session, normalized_employee_id)
            if employee is None:
                return TicketCreationResult(
                    created=False,
                    error="employee_not_found",
                    message="The configured demonstration employee was not found.",
                )

            existing = session.scalar(
                select(SupportTicket).where(
                    SupportTicket.request_key == normalized_request_key
                )
            )
            if existing is not None:
                if _matches_request(
                    existing,
                    employee=employee,
                    category=validated.category,
                    description=validated.description,
                    priority=validated.priority,
                ):
                    return _created_result(existing, replay=True)
                return TicketCreationResult(
                    created=False,
                    error="idempotency_conflict",
                    message="That ticket request key is already associated with another ticket.",
                )

            ticket = SupportTicket(
                employee_id=employee.id,
                subject=validated.description[:200],
                category=validated.category,
                description=validated.description,
                priority=validated.priority,
                request_key=normalized_request_key,
                status="open",
            )
            session.add(ticket)
            session.flush()
            session.commit()
            session.refresh(ticket)
            return _created_result(ticket)
    except IntegrityError:
        try:
            with database_session() as session:
                existing = session.scalar(
                    select(SupportTicket).where(
                        SupportTicket.request_key == normalized_request_key
                    )
                )
                employee = get_employee_by_number(session, normalized_employee_id)
                if existing is not None and employee is not None and _matches_request(
                    existing,
                    employee=employee,
                    category=validated.category,
                    description=validated.description,
                    priority=validated.priority,
                ):
                    return _created_result(existing, replay=True)
        except (SQLAlchemyError, RuntimeError):
            logger.warning("Ticket idempotency check failed after a database conflict.")
        return TicketCreationResult(
            created=False,
            error="idempotency_conflict",
            message="The ticket request could not be uniquely completed.",
        )
    except (SQLAlchemyError, RuntimeError) as exc:
        logger.error("Ticket creation failed (%s)", type(exc).__name__)
        return TicketCreationResult(
            created=False,
            error="database_unavailable",
            message="Ticket data is temporarily unavailable.",
        )


def get_employee_tickets(
    employee_id: Annotated[
        str,
        Field(
            description="Employee number whose own tickets should be listed.",
            min_length=1,
            max_length=32,
        ),
    ],
) -> EmployeeTicketsResult:
    """List support tickets owned by the requested employee number only."""
    normalized_id = validate_employee_id(employee_id)
    try:
        with database_session() as session:
            employee = session.scalar(
                select(Employee).where(Employee.employee_number == normalized_id)
            )
            if employee is None:
                tickets = None
            else:
                tickets = session.scalars(
                    select(SupportTicket)
                    .where(SupportTicket.employee_id == employee.id)
                    .order_by(SupportTicket.created_at.desc(), SupportTicket.id.desc())
                ).all()
    except (SQLAlchemyError, RuntimeError):
        return EmployeeTicketsResult(
            found=False,
            employee_id=normalized_id,
            error="database_unavailable",
            message="Ticket data is temporarily unavailable.",
        )

    if tickets is None:
        return EmployeeTicketsResult(
            found=False,
            employee_id=normalized_id,
            message="Employee not found.",
        )

    return process_response(
        EmployeeTicketsResult(
            found=True,
            employee_id=normalized_id,
            tickets=[
                TicketSummary(
                    ticket_id=ticket.id,
                    category=ticket.category,
                    description=ticket.description,
                    status=ticket.status,
                    created_at=_format_timestamp(ticket.created_at),
                )
                for ticket in tickets
            ],
            message="Tickets retrieved." if tickets else "No tickets found.",
        )
    )


def get_ticket_details(
    ticket_id: Annotated[
        str,
        Field(
            description="Positive numeric support ticket ID.",
            min_length=1,
            max_length=10,
            pattern="^[0-9]+$",
        ),
    ],
) -> TicketDetailsResult:
    """Return one support ticket and its owning employee number."""
    normalized_id = validate_ticket_id(ticket_id)
    try:
        with database_session() as session:
            row = session.execute(
                select(SupportTicket, Employee)
                .join(Employee, Employee.id == SupportTicket.employee_id)
                .where(SupportTicket.id == normalized_id)
            ).first()
    except (SQLAlchemyError, RuntimeError):
        return TicketDetailsResult(
            found=False,
            ticket_id=normalized_id,
            error="database_unavailable",
            message="Ticket data is temporarily unavailable.",
        )

    if row is None:
        return TicketDetailsResult(
            found=False,
            ticket_id=normalized_id,
            message="Ticket not found.",
        )

    ticket, employee = row
    return process_response(
        TicketDetailsResult(
            found=True,
            ticket_id=ticket.id,
            employee_id=employee.employee_number,
            category=ticket.category,
            description=ticket.description,
            priority=ticket.priority,
            status=ticket.status,
            created_at=_format_timestamp(ticket.created_at),
            message="Ticket details retrieved.",
        )
    )
