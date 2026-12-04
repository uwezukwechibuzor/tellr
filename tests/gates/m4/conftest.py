"""Gate M4 shared fixtures."""
from __future__ import annotations

from pathlib import Path

import pytest

from coach.clock import FakeClock
from coach.llm import TipResponse
from coach.playbook import Playbook
from coach.stt import STTResult, STTWord
from coach.trigger import SpeakerRole, TriggerEngine

REPO_ROOT = Path(__file__).parents[3]
GOLDEN_001 = REPO_ROOT / "evals" / "datasets" / "calls" / "golden_001"


def _make_result(
    text: str,
    speaker: int = 1,
    start_ms: int = 0,
    end_ms: int = 2000,
    is_final: bool = True,
) -> STTResult:
    return STTResult(
        text=text,
        words=[],
        speaker=speaker,
        start_ms=start_ms,
        end_ms=end_ms,
        is_final=is_final,
        speech_final=is_final,
    )


@pytest.fixture()
def default_playbook() -> Playbook:
    return Playbook.default(tenant_id="test-tenant")


@pytest.fixture()
def trigger_engine(default_playbook: Playbook) -> TriggerEngine:
    return TriggerEngine(default_playbook)


@pytest.fixture()
def fake_clock() -> FakeClock:
    return FakeClock(start=0.0)


@pytest.fixture()
def price_objection_result() -> STTResult:
    return _make_result("That seems really expensive. We were thinking more like $200.")


@pytest.fixture()
def scripted_tip() -> TipResponse:
    return TipResponse(
        show=True,
        tip="Acknowledge the concern and highlight the ROI they'll see in month one.",
        label="objection_price",
        confidence=0.92,
        playbook_ref="price-objection",
    )
