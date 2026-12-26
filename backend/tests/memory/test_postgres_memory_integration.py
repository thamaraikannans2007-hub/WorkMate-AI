import os
from uuid import uuid4

import pytest
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from sqlalchemy.engine import make_url

from app.agent.graph import run_conversation
from app.agent.schemas import ChatRequest
from tests.agent.helpers import FakeChatModel, FakeMCPClient, final_message

TEST_DATABASE_URL = os.getenv("WORKMATE_MCP_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="Set WORKMATE_MCP_TEST_DATABASE_URL to an isolated test database.",
)


def _psycopg_url(value: str) -> str:
    url = make_url(value)
    if url.drivername == "postgresql+psycopg":
        url = url.set(drivername="postgresql")
    return url.render_as_string(hide_password=False)


@pytest.mark.anyio
async def test_postgres_memory_survives_saver_recreation():
    conversation_id = str(uuid4())
    database_url = _psycopg_url(TEST_DATABASE_URL)
    try:
        async with AsyncPostgresSaver.from_conn_string(database_url) as saver:
            await saver.setup()
            first = await run_conversation(
                ChatRequest(message="How do I contact HR about leave?"),
                model_factory=lambda: FakeChatModel(
                    [final_message("Use the HR portal.")]
                ),
                mcp_client=FakeMCPClient(),
                checkpointer=saver,
            )
            conversation_id = first["conversation_id"]

        async with AsyncPostgresSaver.from_conn_string(database_url) as saver:
            await saver.setup()
            follow_up_model = FakeChatModel(
                [final_message("The previous answer mentioned the HR portal.")]
            )
            await run_conversation(
                ChatRequest(
                    message="What did you say before?",
                    conversation_id=conversation_id,
                ),
                model_factory=lambda: follow_up_model,
                mcp_client=FakeMCPClient(),
                checkpointer=saver,
            )
            assert any(
                "Use the HR portal" in str(message.content)
                for message in follow_up_model.last_messages
            )
    finally:
        async with AsyncPostgresSaver.from_conn_string(database_url) as saver:
            await saver.setup()
            await saver.adelete_thread(conversation_id)
