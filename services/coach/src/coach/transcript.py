"""Per-call transcript buffer — thread-safe storage of finalized utterances."""
from __future__ import annotations

import threading
from dataclasses import dataclass, field

from coach.stt import STTResult


@dataclass
class TranscriptBuffer:
    """Stores finalized STTResults for a single call.

    Thread-safe.  get_window() returns recent utterances suitable for
    passing to the coach LLM (default: last 90 s).
    """

    _utterances: list[STTResult] = field(default_factory=list, init=False, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)

    def add(self, result: STTResult) -> None:
        if not result.is_final:
            return
        with self._lock:
            self._utterances.append(result)

    def get_window(self, seconds: float = 90.0) -> list[STTResult]:
        """Return the most recent *seconds* of finalized utterances."""
        with self._lock:
            if not self._utterances:
                return []
            cutoff_ms = self._utterances[-1].end_ms - int(seconds * 1000)
            return [u for u in self._utterances if u.end_ms >= cutoff_ms]

    def all(self) -> list[STTResult]:
        with self._lock:
            return list(self._utterances)

    def clear(self) -> None:
        with self._lock:
            self._utterances.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._utterances)
