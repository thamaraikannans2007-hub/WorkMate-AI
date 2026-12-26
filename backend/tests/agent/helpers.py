from types import SimpleNamespace

from langchain_core.messages import AIMessage


def mcp_tool(name, required_field):
    return SimpleNamespace(
        name=name,
        description=f"Mock {name} MCP tool.",
        inputSchema={
            "type": "object",
            "properties": {required_field: {"type": "string"}},
            "required": [required_field],
            "additionalProperties": False,
        },
    )


def all_mcp_tools():
    return [
        mcp_tool("get_employee_details", "employee_id"),
        mcp_tool("get_leave_balance", "employee_id"),
        mcp_tool("get_employee_tickets", "employee_id"),
        mcp_tool("get_ticket_details", "ticket_id"),
        mcp_tool("create_ticket", "employee_id"),
        mcp_tool("search_policy_documents", "question"),
    ]


class FakeMCPClient:
    def __init__(self, results=None, error=None):
        self.results = results or {}
        self.error = error
        self.list_calls = 0
        self.tool_calls = []
        self.closed = False

    async def list_tools(self):
        self.list_calls += 1
        if self.error:
            raise self.error
        return all_mcp_tools()

    async def call_tool(self, name, arguments):
        self.tool_calls.append((name, arguments))
        value = self.results.get(name, {})
        if isinstance(value, Exception):
            raise value
        return value

    async def close(self):
        self.closed = True


class FakeChatModel:
    def __init__(self, responses):
        self.responses = list(responses)
        self.bound_schemas = []
        self.invocations = 0
        self.last_messages = []

    def bind_tools(self, tools):
        self.bound_schemas.append(tools)
        return self

    async def ainvoke(self, messages):
        self.invocations += 1
        self.last_messages = list(messages)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def tool_call(name, args, call_id="call-1"):
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": args, "id": call_id}],
    )


def final_message(content):
    return AIMessage(content=content)
