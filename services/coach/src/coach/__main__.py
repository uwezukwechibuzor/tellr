"""Coach service entry point.

Usage:
    uv run python -m coach
    # or via uvicorn directly:
    uv run uvicorn coach.server:app --host 0.0.0.0 --port 8000 --ws websockets
"""
from __future__ import annotations

import logging
import os

import uvicorn

from coach.server import app  # noqa: F401 — imported for side effects (routes registered)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
log = logging.getLogger(__name__)


def main() -> None:
    host = os.environ.get("COACH_HOST", "0.0.0.0")
    port = int(os.environ.get("COACH_PORT", "8000"))
    reload = os.environ.get("COACH_RELOAD", "false").lower() == "true"
    log.info("starting coach service", extra={"host": host, "port": port})
    uvicorn.run(
        "coach.server:app",
        host=host,
        port=port,
        reload=reload,
        log_level="info",
        ws="websockets",
    )


if __name__ == "__main__":
    main()
