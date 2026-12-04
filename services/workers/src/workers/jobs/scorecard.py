"""Scorecard calculation for completed calls.

Metrics (all computed from final utterances only):
- talk_ratio_rep: rep's share of total talk time (ms), 0-1
- word_count_rep / word_count_customer
- question_count_rep: rep utterances ending with "?"
- filler_word_count_rep: count of filler tokens in rep speech
- filler_rate_rep: filler_word_count_rep / word_count_rep * 100

No LLM required — pure deterministic calculation.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Any

from workers.jobs.base import JobResult


class SpeakerRole(str, Enum):
    REP = "rep"
    CUSTOMER = "customer"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class UtteranceForScore:
    text: str
    speaker_role: SpeakerRole
    start_ms: int
    end_ms: int

    @property
    def duration_ms(self) -> int:
        return max(0, self.end_ms - self.start_ms)

    @property
    def word_count(self) -> int:
        return len(self.text.strip().split()) if self.text.strip() else 0

    @property
    def is_question(self) -> bool:
        return self.text.strip().endswith("?")


_FILLER_WORDS = frozenset(
    ["um", "uh", "like", "you know", "basically", "literally", "actually",
     "right", "i mean", "kind of", "sort of", "just", "so"]
)

_FILLER_PATTERN = re.compile(
    r"\b(?:" + "|".join(re.escape(f) for f in sorted(_FILLER_WORDS, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)


def _count_fillers(text: str) -> int:
    return len(_FILLER_PATTERN.findall(text))


@dataclass(frozen=True)
class CallScore:
    talk_time_rep_ms: int
    talk_time_customer_ms: int
    talk_ratio_rep: float
    word_count_rep: int
    word_count_customer: int
    question_count_rep: int
    filler_word_count_rep: int
    filler_rate_rep: float  # fillers per 100 words
    duration_ms: int        # total wall time (last end_ms - first start_ms)

    def to_dict(self) -> dict[str, Any]:
        return {
            "talk_time_rep_ms": self.talk_time_rep_ms,
            "talk_time_customer_ms": self.talk_time_customer_ms,
            "talk_ratio_rep": round(self.talk_ratio_rep, 4),
            "word_count_rep": self.word_count_rep,
            "word_count_customer": self.word_count_customer,
            "question_count_rep": self.question_count_rep,
            "filler_word_count_rep": self.filler_word_count_rep,
            "filler_rate_rep": round(self.filler_rate_rep, 2),
            "duration_ms": self.duration_ms,
        }


def calculate_score(utterances: list[UtteranceForScore]) -> CallScore:
    """Compute a CallScore from a list of scored utterances."""
    rep_uttrs = [u for u in utterances if u.speaker_role == SpeakerRole.REP]
    cust_uttrs = [u for u in utterances if u.speaker_role == SpeakerRole.CUSTOMER]

    talk_time_rep = sum(u.duration_ms for u in rep_uttrs)
    talk_time_cust = sum(u.duration_ms for u in cust_uttrs)
    total_talk = talk_time_rep + talk_time_cust
    talk_ratio_rep = talk_time_rep / total_talk if total_talk > 0 else 0.0

    word_count_rep = sum(u.word_count for u in rep_uttrs)
    word_count_cust = sum(u.word_count for u in cust_uttrs)

    question_count_rep = sum(1 for u in rep_uttrs if u.is_question)

    filler_count_rep = sum(_count_fillers(u.text) for u in rep_uttrs)
    filler_rate_rep = (filler_count_rep / word_count_rep * 100) if word_count_rep > 0 else 0.0

    if utterances:
        duration_ms = max(u.end_ms for u in utterances) - min(u.start_ms for u in utterances)
    else:
        duration_ms = 0

    return CallScore(
        talk_time_rep_ms=talk_time_rep,
        talk_time_customer_ms=talk_time_cust,
        talk_ratio_rep=talk_ratio_rep,
        word_count_rep=word_count_rep,
        word_count_customer=word_count_cust,
        question_count_rep=question_count_rep,
        filler_word_count_rep=filler_count_rep,
        filler_rate_rep=filler_rate_rep,
        duration_ms=duration_ms,
    )


class ScorecardJob:
    """Post-call scorecard job — no external dependencies."""

    name = "scorecard"

    async def run(self, event: Any) -> JobResult:
        utterances: list[UtteranceForScore] = getattr(event, "utterances_for_score", [])
        try:
            score = calculate_score(utterances)
            return JobResult(job_name=self.name, success=True, data=score.to_dict())
        except Exception as exc:  # noqa: BLE001
            return JobResult(job_name=self.name, success=False, data={}, error=str(exc))
