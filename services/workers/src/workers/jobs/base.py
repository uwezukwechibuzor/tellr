"""Base class and result type for all post-call jobs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class JobResult:
    """Outcome of a single post-call job."""

    job_name: str
    success: bool
    data: dict[str, Any]
    error: str | None = None


class BaseJob(Protocol):
    """Protocol for post-call jobs — all jobs receive a CallEndedEvent and return a JobResult."""

    name: str

    async def run(self, event: "CallEndedEvent") -> JobResult:  # type: ignore[name-defined]
        ...
