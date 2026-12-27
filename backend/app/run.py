"""Windows-safe API entry point.

`uvicorn app.main:app` runs on `asyncio.ProactorEventLoop` on Windows, and
psycopg 3 refuses to open an async connection on that loop. The LangGraph
PostgreSQL checkpointer needs a psycopg async connection, so a plain uvicorn run
makes every conversation endpoint fail with "conversation storage is
unavailable" even though the database itself is reachable.

This module starts uvicorn on a selector event loop, which psycopg supports.
Run it from the `backend` directory:

    python -m app.run

Override the bind address with WORKMATE_API_HOST and WORKMATE_API_PORT, either
exported in the shell or set in `backend/.env`.
"""

import asyncio
import errno
import os
import selectors
import socket
import sys
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8002
ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
_PORT_IN_USE_ERRNOS = {
    errno.EADDRINUSE,
    getattr(errno, "WSAEADDRINUSE", errno.EADDRINUSE),
}


def _bind_address() -> tuple[str, int]:
    """Resolve the host and port, honouring `backend/.env`.

    pydantic-settings reads that file into `Settings` without touching
    `os.environ`, so an override written there would otherwise be ignored.
    """
    load_dotenv(ENV_FILE, override=False)
    return (
        os.environ.get("WORKMATE_API_HOST", DEFAULT_HOST),
        int(os.environ.get("WORKMATE_API_PORT", DEFAULT_PORT)),
    )


def _ensure_port_is_free(host: str, port: int) -> None:
    """Fail with a readable message instead of a raw bind traceback.

    A backend left running from an earlier session is the usual reason this
    happens, and uvicorn's own error does not say that.
    """
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        probe.bind((host, port))
    except OSError as error:
        if error.errno not in _PORT_IN_USE_ERRNOS:
            raise
        raise SystemExit(
            f"Port {port} on {host} is already in use, so this backend cannot "
            "start.\n"
            "Another WorkMate AI backend is probably still running. Either:\n"
            f"  - stop it:  netstat -ano | findstr :{port}   then   "
            "taskkill /PID <pid> /F\n"
            f"  - or use a free port: set WORKMATE_API_PORT=8002 in backend/.env"
        ) from None
    finally:
        probe.close()


def _serve() -> None:
    host, port = _bind_address()
    _ensure_port_is_free(host, port)
    config = uvicorn.Config(
        "app.main:app",
        host=host,
        port=port,
        log_level="info",
    )
    server = uvicorn.Server(config)
    if sys.platform == "win32":
        # SelectorSelector matches the loop psycopg requires on Windows.
        loop = asyncio.SelectorEventLoop(selectors.SelectSelector())
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(server.serve())
        except KeyboardInterrupt:
            # uvicorn re-raises the signal it caught once shutdown completes, so
            # Ctrl+C reaches this point as a bare traceback. Stopping is not an
            # error: the shutdown has already finished cleanly by then.
            pass
        finally:
            loop.close()
        return
    try:
        asyncio.run(server.serve())
    except KeyboardInterrupt:
        pass


def main() -> None:
    _serve()


if __name__ == "__main__":
    main()
