"""Windows-safe API entry point.

`uvicorn app.main:app` runs on `asyncio.ProactorEventLoop` on Windows, and
psycopg 3 refuses to open an async connection on that loop. The LangGraph
PostgreSQL checkpointer needs a psycopg async connection, so a plain uvicorn run
makes every conversation endpoint fail with "conversation storage is
unavailable" even though the database itself is reachable.

This module starts uvicorn on a selector event loop, which psycopg supports.
Run it from the `backend` directory:

    python -m app.run

Override the bind address with WORKMATE_API_HOST and WORKMATE_API_PORT.
"""

import asyncio
import os
import selectors
import sys

import uvicorn

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8001


def _serve() -> None:
    config = uvicorn.Config(
        "app.main:app",
        host=os.environ.get("WORKMATE_API_HOST", DEFAULT_HOST),
        port=int(os.environ.get("WORKMATE_API_PORT", DEFAULT_PORT)),
        log_level="info",
    )
    server = uvicorn.Server(config)
    if sys.platform == "win32":
        # SelectorSelector matches the loop psycopg requires on Windows.
        loop = asyncio.SelectorEventLoop(selectors.SelectSelector())
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(server.serve())
        finally:
            loop.close()
        return
    asyncio.run(server.serve())


def main() -> None:
    _serve()


if __name__ == "__main__":
    main()
