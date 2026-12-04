"""Gate M4: LLM provider — ScriptedLLM, TipResponse validation."""
from __future__ import annotations

import pytest

from coach.llm import LABELS, ScriptedLLM, TipResponse
from coach.stt import STTResult
from coach.trigger import TriggerResult


def _trigger(label: str = "objection_price") -> TriggerResult:
    return TriggerResult(fired=True, label=label, confidence=0.9,
                         matched_text="expensive", rule_id="price-objection")


def _window() -> list[STTResult]:
    return [
        STTResult(text="Hello", words=[], speaker=0,
                  start_ms=0, end_ms=500, is_final=True, speech_final=True)
    ]


@pytest.mark.asyncio
async def test_scripted_llm_returns_first_response(scripted_tip: TipResponse) -> None:
    llm = ScriptedLLM([scripted_tip])
    resp = await llm.generate_tip(_window(), _trigger(), "")
    assert resp.show
    assert resp.label == "objection_price"


@pytest.mark.asyncio
async def test_scripted_llm_sequence() -> None:
    tips = [
        TipResponse(show=True, tip="Tip one", label="objection_price", confidence=0.9, playbook_ref=None),
        TipResponse(show=False, tip="", label="none", confidence=0.1, playbook_ref=None),
    ]
    llm = ScriptedLLM(tips)
    r1 = await llm.generate_tip(_window(), _trigger(), "")
    r2 = await llm.generate_tip(_window(), _trigger(), "")
    assert r1.show is True
    assert r2.show is False


@pytest.mark.asyncio
async def test_scripted_llm_exhausted_returns_no_show() -> None:
    llm = ScriptedLLM([])
    resp = await llm.generate_tip(_window(), _trigger(), "")
    assert not resp.show


def test_tip_response_word_count() -> None:
    tip = TipResponse(show=True, tip="One two three four five", label="none",
                      confidence=0.8, playbook_ref=None)
    assert tip.word_count() == 5


def test_tip_response_valid_within_25_words(scripted_tip: TipResponse) -> None:
    assert scripted_tip.is_valid(max_words=25)


def test_tip_response_invalid_over_25_words() -> None:
    long_tip = " ".join(["word"] * 26)
    tip = TipResponse(show=True, tip=long_tip, label="objection_price",
                      confidence=0.9, playbook_ref=None)
    assert not tip.is_valid(max_words=25)


def test_tip_response_invalid_bad_label() -> None:
    tip = TipResponse(show=True, tip="Short tip here", label="not_a_label",
                      confidence=0.9, playbook_ref=None)
    assert not tip.is_valid()


def test_tip_response_invalid_confidence_out_of_range() -> None:
    tip = TipResponse(show=True, tip="Short tip", label="objection_price",
                      confidence=1.5, playbook_ref=None)
    assert not tip.is_valid()


def test_all_labels_are_valid() -> None:
    for label in LABELS:
        tip = TipResponse(show=True, tip="Short tip", label=label,
                          confidence=0.8, playbook_ref=None)
        assert tip.is_valid(), f"Label '{label}' should be valid"


def test_tip_response_show_false_skips_word_count() -> None:
    """show=False tips are valid regardless of word count."""
    tip = TipResponse(show=False, tip=" ".join(["x"] * 100), label="none",
                      confidence=0.0, playbook_ref=None)
    assert tip.is_valid()
