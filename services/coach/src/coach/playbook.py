"""Tenant playbook — rules, thresholds, and config loaded at call start."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

LABELS = frozenset({
    "objection_price",
    "objection_timing",
    "competitor",
    "pricing_question",
    "buying_signal",
    "confusion",
    "none",
})


@dataclass
class PlaybookRule:
    """One triggering rule from the tenant's playbook."""

    rule_id: str
    label: str              # one of LABELS
    keywords: list[str] = field(default_factory=list)   # case-insensitive word match
    patterns: list[str] = field(default_factory=list)   # regex (re.IGNORECASE)
    competitors: list[str] = field(default_factory=list)
    confidence: float = 0.9

    def __post_init__(self) -> None:
        if self.label not in LABELS:
            raise ValueError(f"Unknown label '{self.label}'. Must be one of {LABELS}")
        self._compiled = [re.compile(p, re.IGNORECASE) for p in self.patterns]

    def matches(self, text: str) -> tuple[bool, str | None]:
        """Return (matched, matched_text_excerpt)."""
        lower = text.lower()
        for kw in self.keywords:
            if kw.lower() in lower:
                return True, kw
        for comp in self.competitors:
            if comp.lower() in lower:
                return True, comp
        for regex in self._compiled:
            m = regex.search(text)
            if m:
                return True, m.group(0)
        return False, None


@dataclass
class Playbook:
    """Tenant playbook — loaded once at call start and kept in memory."""

    tenant_id: str
    version: str = "default"
    rules: list[PlaybookRule] = field(default_factory=list)
    threshold: float = 0.7      # minimum LLM confidence to show a tip
    cooldown_s: int = 20        # minimum seconds between tips
    max_tip_words: int = 25
    system_prompt_extra: str = ""  # appended to the base coach system prompt

    @classmethod
    def default(cls, tenant_id: str = "default") -> "Playbook":
        """A sensible default playbook for demos and tests."""
        return cls(
            tenant_id=tenant_id,
            version="default-v1",
            rules=[
                PlaybookRule(
                    rule_id="price-objection",
                    label="objection_price",
                    keywords=["expensive", "too much", "can't afford", "out of budget",
                              "price is", "pricing is", "cost too", "that's a lot"],
                    confidence=0.9,
                ),
                PlaybookRule(
                    rule_id="timing-objection",
                    label="objection_timing",
                    keywords=["not now", "not the right time", "bad timing",
                              "maybe next quarter", "revisit later"],
                    confidence=0.9,
                ),
                PlaybookRule(
                    rule_id="pricing-question",
                    label="pricing_question",
                    keywords=["how much", "what does it cost", "what's the price",
                              "pricing plans", "pricing page"],
                    confidence=0.85,
                ),
                PlaybookRule(
                    rule_id="buying-signal",
                    label="buying_signal",
                    keywords=["sounds good", "i'm interested", "let's move forward",
                              "when can we start", "how do we sign"],
                    confidence=0.85,
                ),
                PlaybookRule(
                    rule_id="confusion",
                    label="confusion",
                    keywords=["i don't understand", "confused", "not sure what you mean",
                              "can you explain", "what do you mean"],
                    confidence=0.8,
                ),
                PlaybookRule(
                    rule_id="competitor-mention",
                    label="competitor",
                    keywords=["salesforce", "hubspot", "pipedrive", "zoho", "microsoft dynamics",
                              "sugar crm", "sugarcrm", "close.com", "monday.com crm",
                              "we already use", "we have a crm", "we're using"],
                    confidence=0.9,
                ),
                PlaybookRule(
                    rule_id="discovery-question",
                    label="buying_signal",
                    keywords=["how does it work", "what does it do", "can it integrate",
                              "does it work with", "what about", "can you show me",
                              "walk me through"],
                    confidence=0.75,
                ),
            ],
        )
