from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.employee import Employee
from app.models.leave_balance import LeaveBalance


def get_employee_by_id(session: Session, employee_id: int) -> Employee | None:
    if employee_id < 1:
        return None
    return session.get(Employee, employee_id)


def get_employee_by_number(session: Session, employee_number: str) -> Employee | None:
    """Return the employee whose stored employee number matches exactly."""
    return session.scalar(
        select(Employee).where(Employee.employee_number == employee_number)
    )


def get_leave_balances_for_employee(
    session: Session, employee_id: int
) -> list[LeaveBalance] | None:
    if get_employee_by_id(session, employee_id) is None:
        return None

    statement = select(LeaveBalance).where(LeaveBalance.employee_id == employee_id)
    return list(session.scalars(statement).all())
