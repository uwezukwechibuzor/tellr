"""Gate M6: Scorecard calculation — talk ratio, question count, filler rate."""
from __future__ import annotations

import pytest

from workers.jobs.scorecard import (
    CallScore,
    SpeakerRole,
    UtteranceForScore,
    calculate_score,
)


def _rep(text: str, start_ms: int = 0, end_ms: int = 2000) -> UtteranceForScore:
    return UtteranceForScore(text=text, speaker_role=SpeakerRole.REP, start_ms=start_ms, end_ms=end_ms)


def _cust(text: str, start_ms: int = 0, end_ms: int = 2000) -> UtteranceForScore:
    return UtteranceForScore(text=text, speaker_role=SpeakerRole.CUSTOMER, start_ms=start_ms, end_ms=end_ms)


# ── Basic talk ratio ───────────────────────────────────────────────────────

def test_talk_ratio_equal_split() -> None:
    utterances = [
        _rep("Hello how are you", start_ms=0, end_ms=1000),
        _cust("I am fine thanks", start_ms=1000, end_ms=2000),
    ]
    score = calculate_score(utterances)
    assert abs(score.talk_ratio_rep - 0.5) < 0.001


def test_talk_ratio_rep_dominates() -> None:
    utterances = [
        _rep("blah " * 10, start_ms=0, end_ms=3000),
        _cust("ok", start_ms=3000, end_ms=4000),
    ]
    score = calculate_score(utterances)
    assert score.talk_ratio_rep == pytest.approx(0.75, abs=0.01)


def test_talk_ratio_no_rep_is_zero() -> None:
    utterances = [_cust("All customer", start_ms=0, end_ms=2000)]
    score = calculate_score(utterances)
    assert score.talk_ratio_rep == 0.0


def test_talk_ratio_no_customer_is_one() -> None:
    utterances = [_rep("All rep", start_ms=0, end_ms=2000)]
    score = calculate_score(utterances)
    assert score.talk_ratio_rep == 1.0


def test_talk_ratio_empty_utterances() -> None:
    score = calculate_score([])
    assert score.talk_ratio_rep == 0.0
    assert score.duration_ms == 0


# ── Question count ─────────────────────────────────────────────────────────

def test_question_count_rep() -> None:
    utterances = [
        _rep("What is your budget?"),
        _rep("Have you used this before?"),
        _rep("I think this will work."),
        _cust("What do you offer?"),  # customer question — not counted
    ]
    score = calculate_score(utterances)
    assert score.question_count_rep == 2


def test_question_count_zero() -> None:
    utterances = [_rep("Here is our pricing deck.")]
    score = calculate_score(utterances)
    assert score.question_count_rep == 0


# ── Filler words ───────────────────────────────────────────────────────────

def test_filler_count() -> None:
    utterances = [_rep("So um, like, we can basically uh do that for you.")]
    score = calculate_score(utterances)
    # "so", "um", "like", "basically", "uh" = 5 fillers
    assert score.filler_word_count_rep >= 4  # at least 4 of the 5 expected


def test_filler_rate_zero_for_clean_rep() -> None:
    utterances = [_rep("Our platform offers real-time transcription and coaching.")]
    score = calculate_score(utterances)
    assert score.filler_rate_rep == 0.0


def test_filler_rate_per_100_words() -> None:
    # 100 words total for rep, 10 fillers → rate == 10.0
    words = "um " * 10 + "word " * 90
    utterances = [_rep(words.strip())]
    score = calculate_score(utterances)
    assert score.filler_rate_rep == pytest.approx(10.0, abs=1.0)


# ── Word counts ────────────────────────────────────────────────────────────

def test_word_counts_correct() -> None:
    utterances = [
        _rep("one two three"),
        _cust("alpha beta"),
    ]
    score = calculate_score(utterances)
    assert score.word_count_rep == 3
    assert score.word_count_customer == 2


# ── Duration ──────────────────────────────────────────────────────────────

def test_duration_ms() -> None:
    utterances = [
        _rep("hello", start_ms=1000, end_ms=2000),
        _cust("world", start_ms=3000, end_ms=5000),
    ]
    score = calculate_score(utterances)
    assert score.duration_ms == 4000  # 5000 - 1000


# ── to_dict ────────────────────────────────────────────────────────────────

def test_to_dict_has_expected_keys() -> None:
    score = calculate_score([_rep("Hello?"), _cust("Hi")])
    d = score.to_dict()
    for key in ("talk_ratio_rep", "question_count_rep", "filler_rate_rep",
                 "word_count_rep", "word_count_customer", "duration_ms"):
        assert key in d, f"Missing key: {key}"


# ── UNKNOWN speaker ignored ────────────────────────────────────────────────

def test_unknown_speaker_ignored_in_ratio() -> None:
    utterances = [
        _rep("Rep speech", start_ms=0, end_ms=1000),
        UtteranceForScore("Unknown", SpeakerRole.UNKNOWN, 1000, 2000),
        _cust("Cust speech", start_ms=2000, end_ms=3000),
    ]
    score = calculate_score(utterances)
    # Only rep + customer talk time counts in ratio
    assert score.talk_ratio_rep == pytest.approx(0.5, abs=0.01)
