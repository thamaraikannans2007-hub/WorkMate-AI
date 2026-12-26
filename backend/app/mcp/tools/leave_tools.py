from decimal import Decimal
from typing import Annotated

from pydantic import Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.guardrails.output_guardrail import process_response
from app.mcp.database import database_session
from app.mcp.schemas import LeaveBalanceResult
from app.mcp.tools.validation import format_balance, validate_employee_id
from app.models.leave_balance import LeaveBalance
from app.repositories.employees import get_employee_by_number


def get_leave_balance(
    employee_id: Annotated[
        str,
        Field(
            description="Employee number, for example E102.",
            min_length=1,
            max_length=32,
        ),
    ],
) -> LeaveBalanceResult:
    """Return actual annual, sick, and other leave balances for an employee number."""
    normalized_id = validate_employee_id(employee_id)
    try:
        with database_session() as session:
            employee = get_employee_by_number(session, normalized_id)
            if employee is None:
                balances = None
            else:
                balances = session.scalars(
                    select(LeaveBalance).where(LeaveBalance.employee_id == employee.id)
                ).all()
    except (SQLAlchemyError, RuntimeError):
        return LeaveBalanceResult(
            found=False,
            employee_id=normalized_id,
            annual_leave=None,
            sick_leave=None,
            error="database_unavailable",
            message="Leave data is temporarily unavailable.",
        )

    if balances is None:
        return LeaveBalanceResult(
            found=False,
            employee_id=normalized_id,
            annual_leave=None,
            sick_leave=None,
            message="Employee not found.",
        )

    annual_leave: Decimal | int | float = 0
    sick_leave: Decimal | int | float = 0
    other_leave: dict[str, int | float] = {}
    for balance in balances:
        leave_type = " ".join(balance.leave_type.lower().replace("_", " ").split())
        if leave_type in {"annual", "annual leave"}:
            annual_leave += balance.balance_days
        elif leave_type in {"sick", "sick leave"}:
            sick_leave += balance.balance_days
        else:
            other_leave[balance.leave_type] = format_balance(balance.balance_days)

    return process_response(
        LeaveBalanceResult(
            found=True,
            employee_id=normalized_id,
            annual_leave=format_balance(annual_leave),
            sick_leave=format_balance(sick_leave),
            other_leave=other_leave,
            message="Leave balances retrieved.",
        )
    )
