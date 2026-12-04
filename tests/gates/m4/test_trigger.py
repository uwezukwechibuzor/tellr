"""Gate M4: TriggerEngine — rule matching and speaker filtering."""
from __future__ import annotations

import pytest

from coach.playbook import Playbook, PlaybookRule
from coach.stt import STTResult
from coach.trigger import SpeakerRole, TriggerEngine


def _result(text: str, speaker: int = 1) -> STTResult:
    return STTResult(text=text, words=[], speaker=speaker,
                     start_ms=0, end_ms=1000, is_final=True, speech_final=True)


def test_trigger_fires_on_price_objection(trigger_engine: TriggerEngine) -> None:
    result = _result("That seems really expensive for our budget.")
    tr = trigger_engine.evaluate(result, SpeakerRole.CUSTOMER)
    assert tr.fired
    assert tr.label == "objection_price"


def test_trigger_does_not_fire_on_rep_utterance(trigger_engine: TriggerEngine) -> None:
    """Trigger engine must ONLY fire on customer utterances."""
    result = _result("Our pricing is $500 per month.", speaker=0)
    tr = trigger_engine.evaluate(result, SpeakerRole.REP)
    assert not tr.fired


def test_trigger_does_not_fire_on_unknown_speaker(trigger_engine: TriggerEngine) -> None:
    result = _result("That seems expensive.", speaker=0)
    tr = trigger_engine.evaluate(result, SpeakerRole.UNKNOWN)
    assert not tr.fired


def test_trigger_fires_on_timing_objection(trigger_engine: TriggerEngine) -> None:
    result = _result("It's not the right time for us to invest right now.")
    tr = trigger_engine.evaluate(result, SpeakerRole.CUSTOMER)
    assert tr.fired
    assert tr.label == "objection_timing"


def test_trigger_fires_on_pricing_question(trigger_engine: TriggerEngine) -> None:
    result = _result("How much does it cost per user per month?")
    tr = trigger_engine.evaluate(result, SpeakerRole.CUSTOMER)
    assert tr.fired
    assert tr.label == "pricing_question"


def test_trigger_fires_on_buying_signal(trigger_engine: TriggerEngine) -> None:
    result = _result("This sounds good, when can we start?")
    tr = trigger_engine.evaluate(result, SpeakerRole.CUSTOMER)
    assert tr.fired
    assert tr.label == "buying_signal"


def test_trigger_no_match_returns_not_fired(trigger_engine: TriggerEngine) -> None:
    result = _result("Could you tell me more about the integrations?")
    tr = trigger_engine.evaluate(result, SpeakerRole.CUSTOMER)
    assert not tr.fired
    assert tr.label == "none"


def test_trigger_matched_text_set(trigger_engine: TriggerEngine) -> None:
    result = _result("That is way too expensive for our company.")
    tr = trigger_engine.evaluate(result, SpeakerRole.CUSTOMER)
    assert tr.fired
    assert tr.matched_text is not None


def test_trigger_rule_id_set(trigger_engine: TriggerEngine) -> None:
    result = _result("We were thinking more like $200, it seems expensive.")
    tr = trigger_engine.evaluate(result, SpeakerRole.CUSTOMER)
    assert tr.fired
    assert tr.rule_id is not None


def test_trigger_custom_rule() -> None:
    playbook = Playbook(
        tenant_id="custom",
        rules=[
            PlaybookRule(
                rule_id="acme-competitor",
                label="competitor",
                competitors=["Acme Corp", "acme"],
            )
        ],
    )
    engine = TriggerEngine(playbook)
    result = _result("We're currently using Acme Corp for this.")
    tr = engine.evaluate(result, SpeakerRole.CUSTOMER)
    assert tr.fired
    assert tr.label == "competitor"


def test_trigger_confidence_propagated(trigger_engine: TriggerEngine) -> None:
    result = _result("I am confused about your pricing structure.")
    tr = trigger_engine.evaluate(result, SpeakerRole.CUSTOMER)
    assert tr.fired
    assert 0.0 < tr.confidence <= 1.0


def test_playbook_rule_invalid_label_raises() -> None:
    with pytest.raises(ValueError, match="Unknown label"):
        PlaybookRule(rule_id="bad", label="nonexistent_label", keywords=["x"])
