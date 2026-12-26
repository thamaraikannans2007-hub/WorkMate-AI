from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from app.agent import mcp_client
from app.agent.mcp_client import MCPClient, MCPConnectionError, MCPToolError


@pytest.fixture
def anyio_backend():
    return "asyncio"


class FakeSession:
    def __init__(self):
        self.initialized = False
        self.closed = False
        self.calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        self.closed = True

    async def initialize(self):
        self.initialized = True

    async def list_tools(self):
        return SimpleNamespace(tools=[SimpleNamespace(name=name) for name in mcp_client.MCP_TOOL_NAMES])

    async def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        return SimpleNamespace(
            isError=False,
            structuredContent={"found": True, "name": "Demo Employee"},
            content=[],
        )


@pytest.mark.anyio
async def test_mcp_client_connects_lists_calls_and_closes(monkeypatch, tmp_path):
    session = FakeSession()
    transport_closed = []

    @asynccontextmanager
    async def fake_stdio(parameters):
        yield "read", "write"
        transport_closed.append(True)

    monkeypatch.setattr(mcp_client, "stdio_client", fake_stdio)
    monkeypatch.setattr(mcp_client, "ClientSession", lambda read, write: session)
    client = MCPClient(tmp_path)

    discovered = await client.list_tools()
    result = await client.call_tool("get_employee_details", {"employee_id": "E102"})
    await client.close()

    assert {tool.name for tool in discovered} == mcp_client.MCP_TOOL_NAMES
    assert session.initialized is True
    assert result["found"] is True
    assert session.calls == [("get_employee_details", {"employee_id": "E102"})]
    assert session.closed is True
    assert transport_closed == [True]


@pytest.mark.anyio
async def test_mcp_connection_failure_is_safe(monkeypatch, tmp_path):
    @asynccontextmanager
    async def broken_stdio(parameters):
        raise RuntimeError("private subprocess failure")
        yield

    monkeypatch.setattr(mcp_client, "stdio_client", broken_stdio)
    client = MCPClient(tmp_path)

    with pytest.raises(MCPConnectionError) as error:
        await client.list_tools()

    assert "private subprocess failure" not in str(error.value)
    await client.close()


@pytest.mark.anyio
async def test_mcp_client_passes_explicit_nonsecret_server_environment(monkeypatch, tmp_path):
    session = FakeSession()
    parameters_seen = []

    @asynccontextmanager
    async def fake_stdio(parameters):
        parameters_seen.append(parameters)
        yield "read", "write"

    monkeypatch.setattr(mcp_client, "stdio_client", fake_stdio)
    monkeypatch.setattr(mcp_client, "ClientSession", lambda read, write: session)
    client = MCPClient(
        tmp_path,
        server_environment={"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"},
    )

    await client.list_tools()
    await client.close()

    assert parameters_seen[0].env == {
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
    }


@pytest.mark.anyio
async def test_mcp_client_rejects_unknown_tool_without_calling_server(monkeypatch, tmp_path):
    session = FakeSession()

    @asynccontextmanager
    async def fake_stdio(parameters):
        yield "read", "write"

    monkeypatch.setattr(mcp_client, "stdio_client", fake_stdio)
    monkeypatch.setattr(mcp_client, "ClientSession", lambda read, write: session)
    client = MCPClient(tmp_path)

    with pytest.raises(MCPToolError):
        await client.call_tool("run_sql", {"query": "SELECT 1"})

    assert session.calls == []
    await client.close()


@pytest.mark.anyio
async def test_mcp_tool_error_does_not_leak_server_details(monkeypatch, tmp_path):
    class FailingSession(FakeSession):
        async def call_tool(self, name, arguments):
            raise RuntimeError("database password is private")

    session = FailingSession()

    @asynccontextmanager
    async def fake_stdio(parameters):
        yield "read", "write"

    monkeypatch.setattr(mcp_client, "stdio_client", fake_stdio)
    monkeypatch.setattr(mcp_client, "ClientSession", lambda read, write: session)
    client = MCPClient(tmp_path)

    with pytest.raises(MCPToolError) as error:
        await client.call_tool("get_employee_details", {"employee_id": "E102"})

    assert "database password" not in str(error.value)
    await client.close()
