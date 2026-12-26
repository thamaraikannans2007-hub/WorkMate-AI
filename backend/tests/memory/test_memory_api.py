from contextlib import asynccontextmanager

from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import MemorySaver

import app.agent.router as agent_router
from app.agent.graph import ConversationNotFoundError
from app.main import app


def test_create_retrieve_and_clear_conversation_history(monkeypatch):
    saver = MemorySaver()

    @asynccontextmanager
    async def fake_checkpointer():
        yield saver

    monkeypatch.setattr(agent_router, "open_conversation_checkpointer", fake_checkpointer)

    with TestClient(app) as client:
        created = client.post("/api/conversations")
        assert created.status_code == 201
        conversation_id = created.json()["conversation_id"]

        history = client.get(f"/api/conversations/{conversation_id}")
        assert history.status_code == 200
        assert history.json() == {"conversation_id": conversation_id, "messages": []}

        cleared = client.delete(f"/api/conversations/{conversation_id}")
        assert cleared.status_code == 204
        missing = client.get(f"/api/conversations/{conversation_id}")

    assert missing.status_code == 404


def test_history_endpoint_rejects_invalid_conversation_ids():
    with TestClient(app) as client:
        response = client.get("/api/conversations/bad")

    assert response.status_code == 422


def test_empty_message_is_rejected():
    with TestClient(app) as client:
        response = client.post("/api/chat", json={"message": "   "})

    assert response.status_code == 422
    assert response.json() == {"detail": "The request is invalid."}


def test_chat_request_for_unknown_conversation_returns_404(monkeypatch):
    async def missing_conversation(request):
        raise ConversationNotFoundError("safe message")

    monkeypatch.setattr(agent_router, "run_conversation", missing_conversation)
    with TestClient(app) as client:
        response = client.post(
            "/api/chat",
            json={
                "message": "How do I contact HR about leave?",
                "conversation_id": "missing-thread-001",
            },
        )

    assert response.status_code == 404
    assert response.json() == {"detail": "Conversation not found."}
