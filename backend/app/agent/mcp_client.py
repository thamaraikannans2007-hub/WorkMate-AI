import json
import sys
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

MCP_TOOL_NAMES = frozenset(
    {
        "get_employee_details",
        "get_leave_balance",
        "get_employee_tickets",
        "get_ticket_details",
        "create_ticket",
        "search_policy_documents",
    }
)
BACKEND_DIRECTORY = Path(__file__).resolve().parents[2]


class MCPConnectionError(RuntimeError):
    """Raised when the local WorkMate MCP server cannot be reached."""


class MCPToolError(RuntimeError):
    """Raised when an MCP operation fails without exposing server details."""


class MCPClient:
    """Manage one request-scoped connection to the existing stdio MCP server."""

    def __init__(
        self,
        backend_directory: Path = BACKEND_DIRECTORY,
        server_environment: dict[str, str] | None = None,
    ) -> None:
        self.backend_directory = backend_directory
        self.server_environment = server_environment
        self._stack: AsyncExitStack | None = None
        self._session: ClientSession | None = None

    async def connect(self) -> None:
        if self._session is not None:
            return

        stack = AsyncExitStack()
        await stack.__aenter__()
        self._stack = stack
        try:
            parameters = StdioServerParameters(
                command=sys.executable,
                args=["-m", "app.mcp.server"],
                env=self.server_environment,
                cwd=str(self.backend_directory),
            )
            read_stream, write_stream = await stack.enter_async_context(
                stdio_client(parameters)
            )
            session = await stack.enter_async_context(
                ClientSession(read_stream, write_stream)
            )
            await session.initialize()
            self._session = session
        except Exception:
            await stack.aclose()
            self._stack = None
            raise MCPConnectionError("The helpdesk tools are temporarily unavailable.") from None

    async def list_tools(self) -> list[Any]:
        await self.connect()
        try:
            result = await self._session.list_tools()
            return [tool for tool in result.tools if tool.name in MCP_TOOL_NAMES]
        except Exception:
            raise MCPConnectionError("The helpdesk tools are temporarily unavailable.") from None

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        if name not in MCP_TOOL_NAMES:
            raise MCPToolError("The requested helpdesk tool is not available.")
        await self.connect()
        try:
            result = await self._session.call_tool(name, arguments)
        except Exception:
            raise MCPToolError("The requested helpdesk tool could not be completed.") from None

        if getattr(result, "isError", False):
            raise MCPToolError("The requested helpdesk tool could not be completed.")

        structured = getattr(result, "structuredContent", None)
        if structured is None:
            structured = getattr(result, "structured_content", None)
        if structured is not None:
            return structured

        text_parts = [
            item.text
            for item in getattr(result, "content", [])
            if getattr(item, "type", None) == "text" and getattr(item, "text", None)
        ]
        combined_text = "\n".join(text_parts)
        if not combined_text:
            return {}
        try:
            return json.loads(combined_text)
        except (json.JSONDecodeError, TypeError):
            return {"message": combined_text}

    async def close(self) -> None:
        if self._stack is None:
            return
        stack = self._stack
        self._stack = None
        self._session = None
        try:
            await stack.aclose()
        except Exception:
            pass


def openai_tool_schema(tool: Any) -> dict[str, Any]:
    parameters = getattr(tool, "inputSchema", None)
    if not isinstance(parameters, dict) or parameters.get("type") != "object":
        parameters = {"type": "object", "properties": {}, "additionalProperties": False}
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": getattr(tool, "description", None) or "WorkMate helpdesk tool.",
            "parameters": parameters,
        },
    }
