from unittest.mock import Mock

import pytest

from app.mcp import database


def test_database_session_closes_session(monkeypatch):
    session = Mock()
    monkeypatch.setattr(database, "get_session_factory", lambda: lambda: session)

    with database.database_session() as yielded_session:
        assert yielded_session is session

    session.close.assert_called_once()
    session.rollback.assert_not_called()


def test_database_session_rolls_back_and_closes_on_error(monkeypatch):
    session = Mock()
    monkeypatch.setattr(database, "get_session_factory", lambda: lambda: session)

    with pytest.raises(RuntimeError, match="tool failure"):
        with database.database_session():
            raise RuntimeError("tool failure")

    session.rollback.assert_called_once()
    session.close.assert_called_once()


def test_database_session_propagates_connection_setup_error(monkeypatch):
    def unavailable_factory():
        raise RuntimeError("database is not configured")

    monkeypatch.setattr(database, "get_session_factory", unavailable_factory)

    with pytest.raises(RuntimeError, match="database is not configured"):
        with database.database_session():
            pass
