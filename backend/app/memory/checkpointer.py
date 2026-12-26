import asyncio
import logging
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.engine import make_url

from app.config import settings

logger = logging.getLogger(__name__)


class ConversationStoreUnavailable(RuntimeError):
    """Raised when PostgreSQL-backed conversation memory is unavailable."""


def _uses_unsupported_event_loop() -> bool:
    """Report whether the running loop cannot support psycopg async."""
    if sys.platform != "win32":
        return False
    proactor_loop = getattr(asyncio, "ProactorEventLoop", None)
    if proactor_loop is None:
        return False
    try:
        return isinstance(asyncio.get_running_loop(), proactor_loop)
    except RuntimeError:
        return False


@asynccontextmanager
async def open_conversation_checkpointer() -> AsyncIterator[object]:
    if settings.database_url is None:
        raise ConversationStoreUnavailable(
            "Persistent conversation storage is not configured."
        )

    if _uses_unsupported_event_loop():
        logger.error(
            "Conversation storage needs a selector event loop on Windows; "
            "start the API with 'python -m app.run' instead of a bare uvicorn run."
        )
        raise ConversationStoreUnavailable(
            "Persistent conversation storage is unavailable."
        )

    try:
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        url = make_url(settings.database_url.get_secret_value())
        if url.drivername == "postgresql+psycopg":
            url = url.set(drivername="postgresql")
        connection_string = url.render_as_string(hide_password=False)
        manager = AsyncPostgresSaver.from_conn_string(connection_string)
        saver = await manager.__aenter__()
    except Exception as exc:
        logger.error(
            "Conversation store connection failed (%s)", type(exc).__name__
        )
        raise ConversationStoreUnavailable(
            "Persistent conversation storage is unavailable."
        ) from None

    try:
        try:
            await saver.setup()
        except Exception as exc:
            logger.error(
                "Conversation store setup failed (%s)", type(exc).__name__
            )
            raise ConversationStoreUnavailable(
                "Persistent conversation storage is unavailable."
            ) from None
        yield saver
    finally:
        await manager.__aexit__(None, None, None)
