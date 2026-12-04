"""Trigger engine — stage-1 deterministic rule evaluation.

Stage 1: keyword / regex rules from the tenant playbook.
Stage 2 (future M4+): ML intent classifier.

The trigger engine ONLY fires on customer utterances.
Rep utterances are skipped (except for talk-ratio / monologue rules, M5+).
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from coach.playbook import Playbook
from coach.stt import STTResult


class SpeakerRole(str, Enum):
    REP = "rep"
    CUSTOMER = "customer"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class TriggerResult:
    fired: bool
    label: str                  # trigger label or "none"
    confidence: float
    matched_text: str | None
    rule_id: str | None
    utterance_id: str = ""      # filled in by Coach


class TriggerEngine:
    """Evaluates utterances against playbook rules.

    Only customer utterances are eligible for coaching triggers.
    """

    def __init__(self, playbook: Playbook) -> None:
        self._playbook = playbook

    def evaluate(self, result: STTResult, role: SpeakerRole) -> TriggerResult:
        """Return a TriggerResult.  fired=False when role != CUSTOMER or no rule matches."""
        if role != SpeakerRole.CUSTOMER:
            return TriggerResult(
                fired=False, label="none", confidence=0.0,
                matched_text=None, rule_id=None,
            )

        for rule in self._playbook.rules:
            matched, excerpt = rule.matches(result.text)
            if matched:
                return TriggerResult(
                    fired=True,
                    label=rule.label,
                    confidence=rule.confidence,
                    matched_text=excerpt,
                    rule_id=rule.rule_id,
                )

        return TriggerResult(
            fired=False, label="none", confidence=0.0,
            matched_text=None, rule_id=None,
        )
