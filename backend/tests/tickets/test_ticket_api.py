import pytest
from fastapi.testclient import TestClient

from app.agent import router as chat_router
from app.db.session import get_database_session
from app.main import app


@pytest.fixture
def client():
    def override_database_session():
        yield object()

    app.dependency_overrides[get_database_session] = override_database_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_chat_endpoint_returns_ticket_creation_information(client, monkeypatch):
    async def fake_run(request):
        assert request.message == "Yes, create it."
        return {
            "input_allowed": True,
            "final_answer": "Your ticket has been created successfully. Ticket ID: TKT-1005.",
            "sources": [],
            "tools_used": ["create_ticket"],
            "tool_errors": [],
            "tool_results": [
                {
                    "tool": "create_ticket",
                    "result": {
                        "created": True,
                        "ticket_id": 1005,
                        "display_id": "TKT-1005",
                        "category": "IT",
                        "description": "Company laptop is not starting.",
                        "priority": "Medium",
                        "status": "Open",
                        "created_at": "2026-12-25T10:00:00+00:00",
                        "error": None,
                        "message": "Ticket created.",
                    },
                }
            ],
        }

    monkeypatch.setattr(chat_router, "run_conversation", fake_run)
    response = client.post(
        "/api/chat",
        json={
            "message": "Yes, create it.",
            "conversation_id": "ticket-demo-001",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "success"
    assert response.json()["tools_used"] == ["create_ticket"]
    assert response.json()["answer"].endswith("TKT-1005.")
    assert response.json()["ticket"]["display_id"] == "TKT-1005"
    assert response.json()["ticket_preview"] is None


def test_chat_endpoint_rejects_client_supplied_confirmation_flag(client, monkeypatch):
    async def should_not_run(_request):
        raise AssertionError("No client-supplied confirmation flag is trusted.")

    monkeypatch.setattr(chat_router, "run_conversation", should_not_run)
    response = client.post(
        "/api/chat",
        json={
            "message": "Create an IT support ticket.",
            "confirmed": True,
            "confirmation_id": "client-value",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "The request is invalid."


def test_ticket_api_keeps_creation_on_existing_chat_route(client, monkeypatch):
    async def fake_run(request):
        return {
            "input_allowed": True,
            "final_answer": "Please confirm this ticket preview.",
            "sources": [],
            "tools_used": [],
            "tool_errors": [],
            "pending_ticket": {
                "status": "preview",
                "category": "IT",
                "description": "Company laptop is not starting.",
                "priority": "Medium",
                "request_key": "internal-only",
                "preview_hash": "internal-only",
            },
        }

    monkeypatch.setattr(chat_router, "run_conversation", fake_run)
    response = client.post("/api/chat", json={"message": "My company laptop is broken."})

    assert response.status_code == 200
    assert response.json()["answer"] == "Please confirm this ticket preview."
    assert response.json()["conversation_id"] is None
    assert response.json()["ticket_preview"] == {
        "category": "IT",
        "description": "Company laptop is not starting.",
        "priority": "Medium",
    }

