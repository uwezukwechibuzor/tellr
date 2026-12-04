# ADR 0003 — PII Redaction Rule Ordering

**Status:** Accepted  
**Date:** 2026-12-04

## Context

PII redaction in `services/workers/src/workers/pii.py` applies three regex
patterns: email, card numbers (13–19 digits), and phone numbers (10 digits).

A 16-digit card number (e.g. `4111111111111111`) embeds a valid 10-digit phone
pattern (digits 1–10 of the card). If phone redaction runs first, the card is
only partially replaced:

```
Input:  "4111111111111111"
Phone:  "[REDACTED_PHONE]111111"   ← wrong; card number leaked
Card:   "[REDACTED_CARD]"          ← correct
```

## Decision

Apply redaction rules in this order:

1. **Email** — does not overlap with phone/card patterns
2. **Card** — longer, more specific pattern; replaces before phone runs
3. **Phone** — shorter pattern; runs last, nothing left to falsely match

Additionally, the phone regex uses `(?<!\d)` and `(?!\d)` word-boundary guards
to prevent matching inside longer digit sequences.

## Alternatives Considered

1. **Phone regex with minimal length guard**: only match if surrounded by
   non-digits. The current `(?<!\d)…(?!\d)` does this. Alone it is sufficient,
   but defence-in-depth (ordering + guards) is safer.

2. **Single combined regex**: harder to read and maintain; the separate,
   ordered rules are easier to extend with new PII types.

## Consequences

- Order of `_RULES` list in `pii.py` is load-bearing — do not reorder without tests.
- Gate test `test_card_16_digit_no_separator` validates this invariant.
