"""Gate M4: Coach — filtering, dedup, cooldown, stale check."""
from __future__ import annotations

import pytest

from coach.clock import FakeClock
from coach.coach import Coach
from coach.llm import ScriptedLLM, TipResponse
from coach.playbook import Playbook
from coach.publisher import NullPublisher
from coach.stt import STTResult
from coach.transcript import TranscriptBuffer
from coach.trigger import SpeakerRole, TriggerEngine


def _result(text: str, speaker: int = 1) -> STTResult:
    return STTResult(text=text, words=[], speaker=speaker,
                     start_ms=0, end_ms=2000, is_final=True, speech_final=True)


def _build_coach(
    tips: list[TipResponse],
    playbook: Playbook | None = None,
    clock: FakeClock | None = None,
) -> tuple[Coach, FakeClock]:
    pb = playbook or Playbook.default("test")
    clk = clock or FakeClock(start=0.0)
    buf = TranscriptBuffer()
    engine = TriggerEngine(pb)
    llm = ScriptedLLM(tips)
    coach = Coach(
        playbook=pb, trigger_engine=engine, llm=llm,
        buffer=buf, publisher=NullPublisher(), clock=clk,
    )
    return coach, clk


@pytest.mark.asyncio
async def test_coach_returns_tip_on_trigger() -> None:
    tip = TipResponse(show=True, tip="Highlight the ROI.", label="objection_price",
                      confidence=0.9, playbook_ref="price-objection")
    coach, clk = _build_coach([tip])
    result = await coach.on_utterance(
        _result("That seems really expensive."),
        SpeakerRole.CUSTOMER,
        call_id="c1",
        utterance_end_wall_ms=int(clk.now() * 1000),
    )
    assert result is not None
    assert result.show
    assert result.label == "objection_price"


@pytest.mark.asyncio
async def test_coach_suppresses_rep_utterance() -> None:
    tip = TipResponse(show=True, tip="Highlight the ROI.", label="objection_price",
                      confidence=0.9, playbook_ref=None)
    coach, clk = _build_coach([tip])
    result = await coach.on_utterance(
        _result("Our pricing is $500 per month.", speaker=0),
        SpeakerRole.REP,
        call_id="c1",
        utterance_end_wall_ms=int(clk.now() * 1000),
    )
    assert result is None


@pytest.mark.asyncio
async def test_coach_suppresses_low_confidence() -> None:
    tip = TipResponse(show=True, tip="Some tip.", label="objection_price",
                      confidence=0.3, playbook_ref=None)  # below threshold 0.7
    coach, clk = _build_coach([tip])
    result = await coach.on_utterance(
        _result("That seems expensive."),
        SpeakerRole.CUSTOMER,
        call_id="c1",
        utterance_end_wall_ms=int(clk.now() * 1000),
    )
    assert result is None


@pytest.mark.asyncio
async def test_coach_cooldown_suppresses_second_tip() -> None:
    tips = [
        TipResponse(show=True, tip="Tip one.", label="objection_price",
                    confidence=0.9, playbook_ref=None),
        TipResponse(show=True, tip="Tip two.", label="objection_price",
                    confidence=0.9, playbook_ref=None),
    ]
    coach, clk = _build_coach(tips)
    # First tip — should show
    r1 = await coach.on_utterance(
        _result("That seems expensive."), SpeakerRole.CUSTOMER,
        call_id="c1", utterance_end_wall_ms=0,
    )
    assert r1 is not None
    # Advance only 5 s (< cooldown_s=20)
    clk.advance(5)
    r2 = await coach.on_utterance(
        _result("I still think it's too expensive."), SpeakerRole.CUSTOMER,
        call_id="c1", utterance_end_wall_ms=5000,
    )
    assert r2 is None  # cooldown active


@pytest.mark.asyncio
async def test_coach_cooldown_allows_tip_after_wait() -> None:
    tips = [
        TipResponse(show=True, tip="Tip one.", label="objection_price",
                    confidence=0.9, playbook_ref=None),
        TipResponse(show=True, tip="Tip two, different.", label="objection_price",
                    confidence=0.9, playbook_ref=None),
    ]
    coach, clk = _build_coach(tips)
    await coach.on_utterance(
        _result("That seems expensive."), SpeakerRole.CUSTOMER,
        call_id="c1", utterance_end_wall_ms=0,
    )
    clk.advance(25)  # > cooldown_s=20
    r2 = await coach.on_utterance(
        _result("I still think it's too expensive."), SpeakerRole.CUSTOMER,
        call_id="c1", utterance_end_wall_ms=25_000,
    )
    assert r2 is not None


@pytest.mark.asyncio
async def test_coach_dedup_suppresses_identical_tip() -> None:
    same_text = "Highlight the ROI."
    tips = [
        TipResponse(show=True, tip=same_text, label="objection_price",
                    confidence=0.9, playbook_ref=None),
        TipResponse(show=True, tip=same_text, label="objection_price",
                    confidence=0.9, playbook_ref=None),
    ]
    coach, clk = _build_coach(tips)
    await coach.on_utterance(
        _result("That seems expensive."), SpeakerRole.CUSTOMER,
        call_id="c1", utterance_end_wall_ms=0,
    )
    clk.advance(25)  # pass cooldown
    r2 = await coach.on_utterance(
        _result("I still think it's too expensive."), SpeakerRole.CUSTOMER,
        call_id="c1", utterance_end_wall_ms=25_000,
    )
    assert r2 is None  # dedup: same tip text within 120 s


@pytest.mark.asyncio
async def test_coach_suppresses_stale_tip() -> None:
    tip = TipResponse(show=True, tip="Tip text.", label="objection_price",
                      confidence=0.9, playbook_ref=None)
    # clock.now() is 10.0 s = 10_000 ms; utterance_end is 0 ms → 10 000 ms delta > 4 000 ms
    clk = FakeClock(start=10.0)
    coach, _ = _build_coach([tip], clock=clk)
    result = await coach.on_utterance(
        _result("That seems expensive."), SpeakerRole.CUSTOMER,
        call_id="c1", utterance_end_wall_ms=0,
    )
    assert result is None  # stale


@pytest.mark.asyncio
async def test_coach_suppresses_show_false() -> None:
    tip = TipResponse(show=False, tip="", label="none", confidence=0.0, playbook_ref=None)
    coach, clk = _build_coach([tip])
    result = await coach.on_utterance(
        _result("That seems expensive."), SpeakerRole.CUSTOMER,
        call_id="c1", utterance_end_wall_ms=int(clk.now() * 1000),
    )
    assert result is None


@pytest.mark.asyncio
async def test_coach_no_trigger_returns_none() -> None:
    tip = TipResponse(show=True, tip="Tip.", label="objection_price",
                      confidence=0.9, playbook_ref=None)
    coach, clk = _build_coach([tip])
    result = await coach.on_utterance(
        _result("Could you tell me more about the integrations?"),
        SpeakerRole.CUSTOMER,
        call_id="c1",
        utterance_end_wall_ms=int(clk.now() * 1000),
    )
    assert result is None  # no trigger fired
