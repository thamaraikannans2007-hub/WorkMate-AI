from mcp.server.fastmcp import FastMCP

from app.mcp.tools.employee_tools import get_employee_details
from app.mcp.tools.leave_tools import get_leave_balance
from app.mcp.tools.policy_tools import search_policy_documents
from app.mcp.tools.ticket_tools import (
    create_ticket,
    get_employee_tickets,
    get_ticket_details,
)

mcp = FastMCP("WorkMate AI Helpdesk")

mcp.tool(
    name="get_employee_details",
    description=(
        "Look up a demonstration employee by employee number and return their "
        "name, department, and designation. Do not treat the supplied ID as proof "
        "of the caller's identity."
    ),
)(get_employee_details)
mcp.tool(
    name="get_leave_balance",
    description=(
        "Return the actual annual, sick, and other leave balances stored for a "
        "demonstration employee number."
    ),
)(get_leave_balance)
mcp.tool(
    name="get_employee_tickets",
    description="List support tickets belonging to one employee number only.",
)(get_employee_tickets)
mcp.tool(
    name="get_ticket_details",
    description="Look up one support ticket by its numeric ticket ID.",
)(get_ticket_details)
mcp.tool(
    name="create_ticket",
    description=(
        "Create one support ticket in the existing database. The caller must use "
        "the backend-configured demonstration employee identity and a server "
        "generated idempotency key. The agent only calls this after the user "
        "explicitly confirms the exact preview in the same conversation."
    ),
)(create_ticket)
mcp.tool(
    name="search_policy_documents",
    description=(
        "Search HR and IT policies using WorkMate AI's existing MiniLM and "
        "pgvector retrieval pipeline. Returns source chunks, not an LLM answer."
    ),
)(search_policy_documents)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
