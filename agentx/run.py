"""Run the AgentX API with a Windows-compatible event loop.

psycopg's async driver does not support Windows' ProactorEventLoop. Uvicorn's
default asyncio loop factory selects Proactor on Windows, so we run the server
on a SelectorEventLoop instead while keeping the normal uvicorn app lifecycle.
"""

from __future__ import annotations

import asyncio
import os
import sys

import uvicorn


async def _serve() -> None:
    config = uvicorn.Config(
        "app.main:app",
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8000")),
        reload=os.getenv("RELOAD", "").lower() in {"1", "true", "yes"},
        log_level=os.getenv("LOG_LEVEL", "info").lower(),
    )
    server = uvicorn.Server(config)
    await server.serve()


def main() -> None:
    if sys.platform == "win32":
        # Required for psycopg async on Windows.
        asyncio.run(_serve(), loop_factory=asyncio.SelectorEventLoop)
    else:
        uvicorn.run(
            "app.main:app",
            host=os.getenv("HOST", "127.0.0.1"),
            port=int(os.getenv("PORT", "8000")),
            reload=os.getenv("RELOAD", "").lower() in {"1", "true", "yes"},
        )


if __name__ == "__main__":
    main()
