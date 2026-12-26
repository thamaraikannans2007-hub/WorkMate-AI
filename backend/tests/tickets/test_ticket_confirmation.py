from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from langgraph.checkpoint.memory import MemorySaver

from app.agent.graph import run_conversation
from app.agent.nodes import build_agent_graph
from app.agent.schemas import ChatRequest
from app.config import settings
from app.memory.service import initialize_conversation, thread_config
from tests.agent.helpers import FakeChatModel, FakeMCPClient


@pytest.fixture
def anyio_backend():
    return "asyncio"


def ticket_result(ticket_id=1005):
    return {
        "created": True,
        "ticket_id": ticket_id,
        "display_id": f"TKT-{ticket_id:04d}",
        "category": "IT",
        "description": "Company laptop is not starting.",
        "priority": "Medium",
        "status": "Open",
        "created_at": "2026-12-25T10:00:00+00:00",
        "message": "Ticket created.",
    }


async def initialize_thread(saver, mcp, conversation_id):
    await initialize_conversation(
        build_agent_graph(lambda: FakeChatModel([]), mcp, saver), conversation_id
    )


@pytest.mark.anyio
async def test_ticket_preview_waits_for_explicit_confirmation(monkeypatch):
    model = FakeChatModel([])
    mcp = FakeMCPClient()

    state = await run_conversation(
        ChatRequest(message="My company laptop is not starting."),
        model_factory=lambda: model,
        mcp_client=mcp,
    )

    assert "Category: IT" in state["final_answer"]
    assert "Priority: Medium" in state["final_answer"]
    assert state["pending_ticket"]["status"] == "preview"
    assert state["tools_used"] == []
    assert mcp.tool_calls == []
    assert model.invocations == 0


@pytest.mark.anyio
async def test_confirm_creates_exact_preview_once_in_same_conversation(monkeypatch):
    monkeypatch.setattr(settings, "demo_employee_id", "E100")
    saver = MemorySaver()
    mcp = FakeMCPClient({"create_ticket": ticket_result()})
    conversation_id = str(uuid4())
    no_model = lambda: FakeChatModel([])
    await initialize_thread(saver, mcp, conversation_id)

    preview = await run_conversation(
        ChatRequest(
            message="My company laptop is not starting.",
            conversation_id=conversation_id,
        ),
        model_factory=no_model,
        mcp_client=mcp,
        checkpointer=saver,
    )
    created = await run_conversation(
        ChatRequest(message="Yes, create it.", conversation_id=conversation_id),
        model_factory=no_model,
        mcp_client=mcp,
        checkpointer=saver,
    )

    assert created["final_answer"].endswith("TKT-1005.")
    assert created["pending_ticket"] is None
    assert created["tools_used"] == ["create_ticket"]
    assert len(mcp.tool_calls) == 1
    name, args = mcp.tool_calls[0]
    assert name == "create_ticket"
    assert args["employee_id"] == "E100"
    assert args["request_key"] == preview["pending_ticket"]["request_key"]
    assert args["category"] == preview["pending_ticket"]["category"]
    assert args["description"] == preview["pending_ticket"]["description"]

    replay = await run_conversation(
        ChatRequest(message="Yes, create it.", conversation_id=conversation_id),
        model_factory=no_model,
        mcp_client=mcp,
        checkpointer=saver,
    )
    assert "no support ticket preview" in replay["final_answer"].lower()
    assert len(mcp.tool_calls) == 1


@pytest.mark.anyio
async def test_unrelated_message_does_not_confirm_preview():
    saver = MemorySaver()
    mcp = FakeMCPClient({"create_ticket": ticket_result()})
    conversation_id = str(uuid4())
    no_model = lambda: FakeChatModel([])
    await initialize_thread(saver, mcp, conversation_id)
    await run_conversation(
        ChatRequest(message="Create a ticket for my attendance problem.", conversation_id=conversation_id),
        model_factory=no_model,
        mcp_client=mcp,
        checkpointer=saver,
    )

    state = await run_conversation(
        ChatRequest(message="What is the sick leave policy?", conversation_id=conversation_id),
        model_factory=no_model,
        mcp_client=mcp,
        checkpointer=saver,
    )

    assert "reply yes, create it" in state["final_answer"].lower()
    assert state["pending_ticket"]["status"] == "preview"
    assert mcp.tool_calls == []


@pytest.mark.anyio
async def test_cancel_clears_preview_and_does_not_call_tool():
    saver = MemorySaver()
    mcp = FakeMCPClient({"create_ticket": ticket_result()})
    conversation_id = str(uuid4())
    no_model = lambda: FakeChatModel([])
    await initialize_thread(saver, mcp, conversation_id)
    await run_conversation(
        ChatRequest(message="Create an IT ticket for my laptop problem.", conversation_id=conversation_id),
        model_factory=no_model,
        mcp_client=mcp,
        checkpointer=saver,
    )

    state = await run_conversation(
        ChatRequest(message="No, cancel it.", conversation_id=conversation_id),
        model_factory=no_model,
        mcp_client=mcp,
        checkpointer=saver,
    )

    assert "cancelled" in state["final_answer"].lower()
    assert state["pending_ticket"] is None
    assert mcp.tool_calls == []


@pytest.mark.anyio
async def test_missing_details_are_collected_before_preview():
    saver = MemorySaver()
    mcp = FakeMCPClient()
    conversation_id = str(uuid4())
    no_model = lambda: FakeChatModel([])
    await initialize_thread(saver, mcp, conversation_id)
    first = await run_conversation(
        ChatRequest(message="Create a ticket.", conversation_id=conversation_id),
        model_factory=no_model,
        mcp_client=mcp,
        checkpointer=saver,
    )
    second = await run_conversation(
        ChatRequest(message="My company laptop is not starting.", conversation_id=conversation_id),
        model_factory=no_model,
        mcp_client=mcp,
        checkpointer=saver,
    )

    assert "hr or it issue" in first["final_answer"].lower()
    assert second["pending_ticket"]["status"] == "preview"
    assert "Category: IT" in second["final_answer"]
    assert mcp.tool_calls == []


@pytest.mark.anyio
async def test_hr_issue_is_classified_and_previewed():
    state = await run_conversation(
        ChatRequest(message="Create a ticket for my attendance problem."),
        model_factory=lambda: FakeChatModel([]),
        mcp_client=FakeMCPClient(),
    )

    assert "Category: HR" in state["final_answer"]
    assert "Attendance problem" in state["final_answer"]


@pytest.mark.anyio
async def test_confirmation_cannot_be_transferred_to_another_conversation():
    saver = MemorySaver()
    mcp = FakeMCPClient({"create_ticket": ticket_result()})
    no_model = lambda: FakeChatModel([])
    owner = str(uuid4())
    other = str(uuid4())
    await initialize_thread(saver, mcp, owner)
    await initialize_thread(saver, mcp, other)
    await run_conversation(
        ChatRequest(message="My company laptop is not starting.", conversation_id=owner),
        model_factory=no_model,
        mcp_client=mcp,
        checkpointer=saver,
    )
    await run_conversation(
        ChatRequest(message="How do I contact HR about leave?", conversation_id=other),
        model_factory=lambda: FakeChatModel([]),
        mcp_client=FakeMCPClient(),
        checkpointer=saver,
    )

    state = await run_conversation(
        ChatRequest(message="Yes, create it.", conversation_id=other),
        model_factory=no_model,
        mcp_client=mcp,
        checkpointer=saver,
    )

    assert "no support ticket preview" in state["final_answer"].lower()
    assert mcp.tool_calls == []


@pytest.mark.anyio
async def test_expired_preview_is_not_confirmed():
    saver = MemorySaver()
    mcp = FakeMCPClient({"create_ticket": ticket_result()})
    no_model = lambda: FakeChatModel([])
    conversation_id = str(uuid4())
    await initialize_thread(saver, mcp, conversation_id)
    await run_conversation(
        ChatRequest(message="My company laptop is not starting.", conversation_id=conversation_id),
        model_factory=no_model,
        mcp_client=mcp,
        checkpointer=saver,
    )
    config = thread_config(conversation_id)
    graph = build_agent_graph(no_model, mcp, saver)
    snapshot = await graph.aget_state(config)
    expired = dict(snapshot.values["pending_ticket"])
    expired["created_at"] = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    await graph.aupdate_state(config, {"pending_ticket": expired})

    state = await run_conversation(
        ChatRequest(message="Yes, create it.", conversation_id=conversation_id),
        model_factory=no_model,
        mcp_client=mcp,
        checkpointer=saver,
    )

    assert "no longer valid" in state["final_answer"].lower()
    assert state["pending_ticket"] is None
    assert mcp.tool_calls == []


@pytest.mark.anyio
async def test_confirmation_fails_if_preview_data_changes():
    saver = MemorySaver()
    mcp = FakeMCPClient({"create_ticket": ticket_result()})
    no_model = lambda: FakeChatModel([])
    conversation_id = str(uuid4())
    await initialize_thread(saver, mcp, conversation_id)
    await run_conversation(
        ChatRequest(message="My company laptop is not starting.", conversation_id=conversation_id),
        model_factory=no_model,
        mcp_client=mcp,
        checkpointer=saver,
    )
    graph = build_agent_graph(no_model, mcp, saver)
    config = thread_config(conversation_id)
    snapshot = await graph.aget_state(config)
    changed = dict(snapshot.values["pending_ticket"])
    changed["description"] = "A different issue than the preview."
    await graph.aupdate_state(config, {"pending_ticket": changed})

    state = await run_conversation(
        ChatRequest(message="Yes, create it.", conversation_id=conversation_id),
        model_factory=no_model,
        mcp_client=mcp,
        checkpointer=saver,
    )

    assert "no longer valid" in state["final_answer"].lower()
    assert state["pending_ticket"] is None
    assert mcp.tool_calls == []

