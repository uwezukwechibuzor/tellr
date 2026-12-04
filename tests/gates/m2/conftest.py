"""Gate M2 shared fixtures."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from coach.clock import FakeClock
from coach.stt import STTResult, STTWord

REPO_ROOT = Path(__file__).parents[3]
GOLDEN_001 = REPO_ROOT / "evals" / "datasets" / "calls" / "golden_001"


def _load_script(path: Path) -> list[STTResult]:
    data = json.loads(path.read_text())
    results = []
    for u in data["utterances"]:
        words = [
            STTWord(
                word=w["word"],
                start_ms=w["start_ms"],
                end_ms=w["end_ms"],
                confidence=w["confidence"],
                speaker=w["speaker"],
            )
            for w in u["words"]
        ]
        results.append(
            STTResult(
                text=u["text"],
                words=words,
                speaker=u["speaker"],
                start_ms=u["start_ms"],
                end_ms=u["end_ms"],
                is_final=u["is_final"],
                speech_final=u["speech_final"],
                confidence=u["confidence"],
            )
        )
    return results


@pytest.fixture()
def golden_script() -> list[STTResult]:
    return _load_script(GOLDEN_001 / "script.json")


@pytest.fixture()
def fake_clock() -> FakeClock:
    return FakeClock(start=0.0)
