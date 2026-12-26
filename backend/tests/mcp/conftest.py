from contextlib import contextmanager

import pytest


@pytest.fixture
def patch_database_session(monkeypatch):
    def patch(module, session):
        @contextmanager
        def session_scope():
            yield session

        monkeypatch.setattr(module, "database_session", session_scope)

    return patch
