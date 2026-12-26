import pytest
from langgraph.checkpoint.memory import MemorySaver

from app.agent.graph import run_conversation
from app.agent.nodes import build_agent_graph
from app.agent.schemas import ChatRequest
from app.config import settings
from app.memory.service import initialize_conversation
from tests.agent.helpers import FakeChatModel, FakeMCPClient, final_message


@pytest.fixture
def anyio_backend():
    return "asyncio"


def test_ticket_workflow_is_part_of_existing_langgraph():
    graph = build_agent_graph(lambda: FakeChatModel([]), FakeMCPClient())

    assert "ticket_workflow" in graph.get_graph().nodes
    assert "agent_response" in graph.get_graph().nodes
    assert "mcp_tool_execution" in graph.get_graph().nodes


@pytest.mark.anyio
async def test_regular_hr_policy_conversation_still_uses_existing_agent():
    model = FakeChatModel([final_message("Submit annual leave through the HR portal.")])
    state = await run_conversation(
        ChatRequest(message="Can you help me contact HR about leave?"),
        model_factory=lambda: model,
        mcp_client=FakeMCPClient(),
    )

    assert state["final_answer"] == "Submit annual leave through the HR portal."
    assert model.invocations == 1


@pytest.mark.anyio
async def test_mcp_failure_keeps_exact_preview_for_safe_retry(monkeypatch):
    monkeypatch.setattr(settings, "demo_employee_id", "E100")
    saver = MemorySaver()
    mcp = FakeMCPClient({"create_ticket": RuntimeError("private database error")})
    conversation_id = "ticket-error-session-01"
    no_model = lambda: FakeChatModel([])
    await initialize_conversation(
        build_agent_graph(no_model, mcp, saver), conversation_id
    )

    preview = await run_conversation(
        ChatRequest(message="My company laptop is not starting.", conversation_id=conversation_id),
        model_factory=no_model,
        mcp_client=mcp,
        checkpointer=saver,
    )
    failed = await run_conversation(
        ChatRequest(message="Yes, create it.", conversation_id=conversation_id),
        model_factory=no_model,
        mcp_client=mcp,
        checkpointer=saver,
    )

    assert failed["tool_errors"] == ["create_ticket"]
    assert failed["pending_ticket"]["request_key"] == preview["pending_ticket"]["request_key"]
    assert "database error" not in failed["final_answer"].lower()

    mcp.results["create_ticket"] = {
        "created": True,
        "ticket_id": 1005,
        "display_id": "TKT-1005",
    }
    retried = await run_conversation(
        ChatRequest(message="Yes, create it.", conversation_id=conversation_id),
        model_factory=no_model,
        mcp_client=mcp,
        checkpointer=saver,
    )

    assert retried["final_answer"].endswith("TKT-1005.")
    assert mcp.tool_calls[0][1]["request_key"] == mcp.tool_calls[1][1]["request_key"]

