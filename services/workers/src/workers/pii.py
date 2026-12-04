"""PII redaction for transcripts before persistence or LLM submission.

Redacts:
- Email addresses            → [REDACTED_EMAIL]
- US/international phones    → [REDACTED_PHONE]
- Card-like numbers (13–19 digits with optional separators) → [REDACTED_CARD]

Per AGENTS.md §7: "PII redaction (emails, phone numbers, card-like numbers)
before transcripts are persisted or sent to post-call LLMs, configurable per tenant."
"""
from __future__ import annotations

import re

_EMAIL = re.compile(
    r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b",
    re.IGNORECASE,
)

_PHONE = re.compile(
    r"""
    (?<!\d)                      # not preceded by a digit (prevents match inside card numbers)
    (?:
        \+?1[\s.\-]?             # optional country code +1
    )?
    (?:\(?\d{3}\)?[\s.\-]?)      # area code
    \d{3}[\s.\-]?\d{4}           # local number
    (?!\d)                       # not followed by a digit (prevents match inside card numbers)
    """,
    re.VERBOSE,
)

_CARD = re.compile(
    r"""
    (?<!\d)                      # not preceded by a digit
    (?:\d[\s\-]?){13,19}         # 13–19 digits with optional separators
    (?!\d)                       # not followed by a digit
    """,
    re.VERBOSE,
)

_RULES: list[tuple[re.Pattern[str], str]] = [
    (_EMAIL, "[REDACTED_EMAIL]"),
    (_CARD, "[REDACTED_CARD]"),   # card before phone: card numbers are longer and more specific
    (_PHONE, "[REDACTED_PHONE]"),
]


def redact(text: str) -> str:
    """Return `text` with PII replaced by redaction placeholders."""
    for pattern, replacement in _RULES:
        text = pattern.sub(replacement, text)
    return text


def redact_utterances(utterances: list[str]) -> list[str]:
    """Redact all utterance strings in bulk."""
    return [redact(u) for u in utterances]
