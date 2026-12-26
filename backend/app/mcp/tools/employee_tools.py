from typing import Annotated

from pydantic import Field
from sqlalchemy.exc import SQLAlchemyError

from app.guardrails.output_guardrail import process_response
from app.mcp.database import database_session
from app.mcp.schemas import EmployeeDetailsResult
from app.mcp.tools.validation import validate_employee_id
from app.repositories.employees import get_employee_by_number
from app.models.employee import Employee


def get_employee_details(
    employee_id: Annotated[
        str,
        Field(
            description="Employee number, for example E102.",
            min_length=1,
            max_length=32,
        ),
    ],
) -> EmployeeDetailsResult:
    """Return the employee name, department, and designation for an employee number."""
    normalized_id = validate_employee_id(employee_id)
    try:
        with database_session() as session:
            employee = get_employee_by_number(session, normalized_id)
    except (SQLAlchemyError, RuntimeError):
        return EmployeeDetailsResult(
            found=False,
            employee_id=normalized_id,
            error="database_unavailable",
            message="Employee data is temporarily unavailable.",
        )

    if employee is None:
        return EmployeeDetailsResult(
            found=False,
            employee_id=normalized_id,
            message="Employee not found.",
        )

    return process_response(
        EmployeeDetailsResult(
            found=True,
            employee_id=employee.employee_number,
            name=employee.full_name,
            department=employee.department,
            designation=employee.designation,
            message="Employee details retrieved.",
        )
    )
