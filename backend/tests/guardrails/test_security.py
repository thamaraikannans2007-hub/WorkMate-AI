import logging
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.db.session import get_database_session
from app.guardrails.security import EmployeeAccessDenied, authorize_employee_access
from app.main import app


@pytest.fixture
def client():
    def override_database_session():
        yield Mock()

    app.dependency_overrides[get_database_session] = override_database_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_employee_access_requires_matching_authenticated_identity():
    authorize_employee_access("E102", "e102")

    with pytest.raises(EmployeeAccessDenied):
        authorize_employee_access("E102", "E999")
    with pytest.raises(EmployeeAccessDenied):
        authorize_employee_access("E102", None)


def test_invalid_request_does_not_echo_sensitive_input(client, caplog):
    caplog.set_level(logging.WARNING)
    response = client.post(
        "/api/rag/search",
        json={"question": {"password": "SecretValue123", "email": "rahul@example.com"}},
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "The request is invalid."}
    assert "SecretValue123" not in response.text
    assert "rahul@example.com" not in response.text
    assert "SecretValue123" not in caplog.text
    assert "rahul@example.com" not in caplog.text


def test_search_errors_do_not_expose_database_details(client, monkeypatch, caplog):
    secret = "postgresql://user:private-password@db.invalid/workmate"
    monkeypatch.setattr(
        "app.rag.router.search_policies",
        Mock(side_effect=RuntimeError(secret)),
    )
    caplog.set_level(logging.ERROR)

    response = client.post(
        "/api/rag/search", json={"question": "What is the company leave policy?"}
    )

    assert response.status_code == 503
    assert secret not in response.text
    assert secret not in caplog.text
