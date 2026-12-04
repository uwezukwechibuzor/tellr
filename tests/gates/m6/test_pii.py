"""Gate M6: PII redaction — email, phone, card-like numbers."""
from __future__ import annotations

import pytest

from workers.pii import redact, redact_utterances


# ── Email ──────────────────────────────────────────────────────────────────

def test_email_basic() -> None:
    result = redact("Contact me at alice@example.com for details.")
    assert "alice@example.com" not in result
    assert "[REDACTED_EMAIL]" in result


def test_email_subdomain() -> None:
    result = redact("Reach me at bob.smith@mail.corp.example.org")
    assert "bob.smith" not in result
    assert "[REDACTED_EMAIL]" in result


def test_email_plus_address() -> None:
    result = redact("My address is user+filter@domain.io.")
    assert "@domain.io" not in result
    assert "[REDACTED_EMAIL]" in result


def test_no_false_positive_at_symbol() -> None:
    result = redact("I work @TechCorp as an engineer.")
    # "@TechCorp" is a handle, not an email — but our regex may or may not catch it
    # The important thing: plain @TechCorp without TLD should NOT match
    # (domain has no dot → no match)
    assert "[REDACTED_EMAIL]" not in result


# ── Phone ──────────────────────────────────────────────────────────────────

def test_phone_us_dashes() -> None:
    result = redact("Call me at 555-123-4567 anytime.")
    assert "555-123-4567" not in result
    assert "[REDACTED_PHONE]" in result


def test_phone_us_dots() -> None:
    result = redact("My number is 415.555.0100.")
    assert "555.0100" not in result
    assert "[REDACTED_PHONE]" in result


def test_phone_parentheses() -> None:
    result = redact("Dial (800) 555-1234 for support.")
    assert "(800)" not in result
    assert "[REDACTED_PHONE]" in result


def test_phone_country_code() -> None:
    result = redact("International: +1 206 555 0199")
    assert "+1 206" not in result
    assert "[REDACTED_PHONE]" in result


# ── Card-like numbers ──────────────────────────────────────────────────────

def test_card_16_digit_no_separator() -> None:
    result = redact("Card ending in 4111111111111111 was charged.")
    assert "4111111111111111" not in result
    assert "[REDACTED_CARD]" in result


def test_card_with_dashes() -> None:
    result = redact("My card is 4111-1111-1111-1111.")
    assert "4111-1111-1111-1111" not in result
    assert "[REDACTED_CARD]" in result


def test_card_with_spaces() -> None:
    result = redact("Card number: 4111 1111 1111 1111")
    assert "4111 1111 1111 1111" not in result
    assert "[REDACTED_CARD]" in result


def test_no_false_positive_short_number() -> None:
    result = redact("I have 5 items and paid $200.")
    assert "[REDACTED_CARD]" not in result


# ── Multiple PII in one string ─────────────────────────────────────────────

def test_multiple_pii_types_in_one_string() -> None:
    text = "Email alice@test.com or call 555-123-4567."
    result = redact(text)
    assert "alice@test.com" not in result
    assert "555-123-4567" not in result
    assert "[REDACTED_EMAIL]" in result
    assert "[REDACTED_PHONE]" in result


def test_no_pii_unchanged() -> None:
    text = "Let's discuss the pricing options on Tuesday."
    assert redact(text) == text


# ── Bulk utterances ────────────────────────────────────────────────────────

def test_redact_utterances_list() -> None:
    lines = [
        "Call me at alice@example.com",
        "My number is 555-000-1111",
        "No PII here.",
    ]
    result = redact_utterances(lines)
    assert len(result) == 3
    assert "[REDACTED_EMAIL]" in result[0]
    assert "[REDACTED_PHONE]" in result[1]
    assert result[2] == "No PII here."


def test_redact_utterances_empty() -> None:
    assert redact_utterances([]) == []


# ── Idempotency ────────────────────────────────────────────────────────────

def test_redact_idempotent() -> None:
    text = "Contact alice@example.com or call 555-123-4567."
    once = redact(text)
    twice = redact(once)
    assert once == twice
