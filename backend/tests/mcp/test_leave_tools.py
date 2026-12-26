from decimal import Decimal
from unittest.mock import Mock

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.mcp.tools import leave_tools
from app.models.employee import Employee
from app.models.leave_balance import LeaveBalance


def test_get_leave_balance_returns_actual_categories(patch_database_session):
    employee = Employee(
        id=9,
        employee_number="E102",
        full_name="Demo Employee",
        email="demo@example.invalid",
    )
    session = Mock()
    session.scalar.return_value = employee
    session.scalars.return_value.all.return_value = [
        LeaveBalance(employee_id=9, leave_type="annual", balance_days=Decimal("12.00")),
        LeaveBalance(employee_id=9, leave_type="sick", balance_days=Decimal("5.00")),
        LeaveBalance(
            employee_id=9,
            leave_type="personal",
            balance_days=Decimal("2.50"),
        ),
    ]
    patch_database_session(leave_tools, session)

    result = leave_tools.get_leave_balance("E102")

    assert result.annual_leave == 12
    assert result.sick_leave == 5
    assert result.other_leave == {"personal": 2.5}
    assert result.found is True


def test_employee_without_leave_rows_gets_zero_balances(patch_database_session):
    employee = Employee(
        id=9,
        employee_number="E102",
        full_name="Demo Employee",
        email="demo@example.invalid",
    )
    session = Mock()
    session.scalar.return_value = employee
    session.scalars.return_value.all.return_value = []
    patch_database_session(leave_tools, session)

    result = leave_tools.get_leave_balance("E102")

    assert result.annual_leave == 0
    assert result.sick_leave == 0
    assert result.other_leave == {}


def test_get_leave_balance_returns_not_found_employee(patch_database_session):
    session = Mock()
    session.scalar.return_value = None
    patch_database_session(leave_tools, session)

    result = leave_tools.get_leave_balance("E404")

    assert result.found is False
    assert result.annual_leave is None
    assert result.message == "Employee not found."
    session.scalars.assert_not_called()


def test_get_leave_balance_rejects_empty_id():
    with pytest.raises(ValueError, match="must not be empty"):
        leave_tools.get_leave_balance("  ")


def test_get_leave_balance_returns_safe_database_error(patch_database_session):
    session = Mock()
    session.scalar.side_effect = SQLAlchemyError("private connection detail")
    patch_database_session(leave_tools, session)

    result = leave_tools.get_leave_balance("E102")

    assert result.error == "database_unavailable"
    assert result.annual_leave is None
    assert "private connection detail" not in result.message
