from unittest.mock import Mock

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.mcp.tools import employee_tools
from app.models.employee import Employee


def test_get_employee_details_returns_requested_fields(patch_database_session):
    employee = Employee(
        employee_number="E102",
        full_name="Demo Employee",
        email="demo@example.invalid",
        department="HR",
        designation="HR Executive",
    )
    session = Mock()
    session.scalar.return_value = employee
    patch_database_session(employee_tools, session)

    result = employee_tools.get_employee_details(" E102 ")

    assert result.model_dump() == {
        "found": True,
        "employee_id": "E102",
        "name": "Demo Employee",
        "department": "HR",
        "designation": "HR Executive",
        "error": None,
        "message": "Employee details retrieved.",
    }
    assert "email" not in result.model_dump()


@pytest.mark.parametrize("employee_id", ["", "   "])
def test_get_employee_details_rejects_empty_id(employee_id):
    with pytest.raises(ValueError, match="must not be empty"):
        employee_tools.get_employee_details(employee_id)


def test_get_employee_details_rejects_too_long_id():
    with pytest.raises(ValueError, match="32 characters"):
        employee_tools.get_employee_details("E" * 33)


def test_get_employee_details_returns_not_found(patch_database_session):
    session = Mock()
    session.scalar.return_value = None
    patch_database_session(employee_tools, session)

    result = employee_tools.get_employee_details("E404")

    assert result.found is False
    assert result.message == "Employee not found."


def test_get_employee_details_returns_safe_database_error(patch_database_session):
    session = Mock()
    session.scalar.side_effect = SQLAlchemyError("private connection detail")
    patch_database_session(employee_tools, session)

    result = employee_tools.get_employee_details("E102")

    assert result.error == "database_unavailable"
    assert "private connection detail" not in result.message
