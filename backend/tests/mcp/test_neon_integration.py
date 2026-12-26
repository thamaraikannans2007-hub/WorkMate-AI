import os
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.db.init_db import create_tables
from app.db.session import create_database_engine
from app.mcp import database
from app.mcp.tools.employee_tools import get_employee_details
from app.models.employee import Employee

TEST_DATABASE_URL = os.getenv("WORKMATE_MCP_TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="Set WORKMATE_MCP_TEST_DATABASE_URL to an isolated test database.",
)


def test_employee_tool_with_dedicated_neon_test_database(monkeypatch):
    engine = create_database_engine(TEST_DATABASE_URL)
    create_tables(engine)
    employee_number = f"MCP-{uuid4().hex[:20]}"
    email = f"{uuid4().hex}@example.invalid"

    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            seed_session = Session(
                bind=connection,
                join_transaction_mode="create_savepoint",
                expire_on_commit=False,
            )
            seed_session.add(
                Employee(
                    employee_number=employee_number,
                    full_name="MCP Integration Test",
                    email=email,
                    department="IT",
                    designation="Test Engineer",
                )
            )
            seed_session.commit()
            seed_session.close()

            monkeypatch.setattr(
                database,
                "get_session_factory",
                lambda: sessionmaker(
                    bind=connection,
                    join_transaction_mode="create_savepoint",
                    expire_on_commit=False,
                ),
            )
            result = get_employee_details(employee_number)
            assert result.found is True
            assert result.employee_id == employee_number
            assert result.designation == "Test Engineer"
        finally:
            transaction.rollback()
            engine.dispose()
