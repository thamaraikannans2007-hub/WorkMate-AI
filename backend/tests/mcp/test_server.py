import sys
from pathlib import Path

import pytest
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from app.mcp.server import mcp


EXPECTED_TOOLS = {
    "get_employee_details",
    "get_leave_balance",
    "get_employee_tickets",
    "get_ticket_details",
    "create_ticket",
    "search_policy_documents",
}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_server_registers_six_tools_with_descriptive_schemas():
    tools = await mcp.list_tools()
    by_name = {tool.name: tool for tool in tools}

    assert set(by_name) == EXPECTED_TOOLS
    for employee_tool in (
        "get_employee_details",
        "get_leave_balance",
        "get_employee_tickets",
    ):
        schema = by_name[employee_tool].inputSchema
        assert schema["properties"]["employee_id"]["type"] == "string"
        assert schema["properties"]["employee_id"]["minLength"] == 1
        assert schema["properties"]["employee_id"]["description"]
        assert by_name[employee_tool].outputSchema["type"] == "object"

    assert by_name["get_ticket_details"].inputSchema["properties"]["ticket_id"][
        "pattern"
    ] == "^[0-9]+$"
    assert by_name["search_policy_documents"].inputSchema["properties"]["question"][
        "maxLength"
    ] == 2000
    assert "results" in by_name["search_policy_documents"].outputSchema["properties"]
    create_schema = by_name["create_ticket"].inputSchema
    assert set(create_schema["required"]) == {
        "employee_id", "category", "description", "priority", "request_key"
    }
    assert create_schema["properties"]["description"]["maxLength"] == 1000
    assert create_schema["properties"]["category"]["enum"] == ["HR", "IT"]
    assert create_schema["properties"]["priority"]["enum"] == [
        "Low", "Medium", "High"
    ]


@pytest.mark.anyio
async def test_stdio_protocol_lists_tools_and_rejects_invalid_input():
    server_parameters = StdioServerParameters(
        command=sys.executable,
        args=["-m", "app.mcp.server"],
        cwd=str(Path(__file__).resolve().parents[2]),
    )
    async with stdio_client(server_parameters) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as client:
            await client.initialize()
            listed_tools = await client.list_tools()
            assert {tool.name for tool in listed_tools.tools} == EXPECTED_TOOLS

            invalid_result = await client.call_tool(
                "get_employee_details", {"employee_id": ""}
            )
            assert invalid_result.isError is True

