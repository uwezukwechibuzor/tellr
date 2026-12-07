"""Tenant playbook -- rules, thresholds, and config loaded at call start."""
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

# Parsing patterns for uploaded markdown playbooks
_VS_RE = re.compile(
    r"\*\*[Vv]s\.?\s+([A-Za-z][A-Za-z0-9 .]{0,30}?)\s*[\*:]",
    re.MULTILINE,
)
_OBJECTION_RE = re.compile(
    r"\*\*[Oo]bjection:\s*[\"']?([^\"'\n\*]{3,80})[\"']?\*\*"
)

# Keywords used to score which markdown sections are relevant to each trigger label
_LABEL_KEYWORDS: dict[str, list[str]] = {
    "buying_signal": [
        "close", "start", "sign", "setup", "onboard", "case study", "trial",
        "win", "handoff", "go-live", "24 hour", "deploy", "proof", "collateral",
    ],
    "competitor": [
        "vs.", "battlecard", "competitor", "compet", "salesforce", "hubspot",
        "pipedrive", "zoho", "workday", "dynamics",
    ],
    "objection_price": [
        "objection", "expens", "budget", "roi", "cost", "pricing", "value",
        "afford", "invest",
    ],
    "objection_timing": [
        "objection", "timing", "quarter", "revisit", "trial", "wait", "delay",
        "not now", "urgency",
    ],
    "pricing_question": [
        "pricing", "price", "plan", "starter", "growth", "enterprise", "seat",
        "cost", "packaging",
    ],
    "confusion": ["explain", "overview", "how it work", "feature", "capability"],
    "none": [],
}

_PRICE_SIGNALS = ("expens", "budget", "cost", "afford", "price", "fee")
_TIMING_SIGNALS = ("quarter", "revisit", "timing", "not now", "not the right time", "later", "wait")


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
    """Tenant playbook -- loaded once at call start and kept in memory."""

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


def parse_playbook_rules(content: str) -> list[PlaybookRule]:
    """Extract trigger rules from uploaded markdown playbook content.

    Scans for two patterns:
    - **Vs. CompanyName:** -- competitor rule with those names
    - **Objection: "phrase"** -- price or timing objection rule

    Returns only the rules found; the caller merges these with Playbook.default()
    rules, replacing any rules whose label is covered by the parsed set.
    """
    rules: list[PlaybookRule] = []

    # --- Competitors from **Vs. NAME:** lines ---
    seen: set[str] = set()
    competitor_names: list[str] = []
    for m in _VS_RE.finditer(content):
        name = m.group(1).strip()
        key = name.lower()
        if key and key not in seen:
            seen.add(key)
            competitor_names.append(key)

    if competitor_names:
        rules.append(PlaybookRule(
            rule_id="competitor-mention",
            label="competitor",
            competitors=competitor_names,
            confidence=0.9,
        ))

    # --- Objections from **Objection: "..."** lines ---
    price_kws: list[str] = []
    timing_kws: list[str] = []
    for m in _OBJECTION_RE.finditer(content):
        phrase = m.group(1).strip().lower()

        if any(sig in phrase for sig in _PRICE_SIGNALS):
            for token in re.split(r"[\s/,]+", phrase):
                tok = token.strip("\"'")
                if any(sig in tok for sig in _PRICE_SIGNALS) and tok not in price_kws:
                    price_kws.append(tok)

        if any(sig in phrase for sig in _TIMING_SIGNALS):
            for multi, kw in [
                ("next quarter", "next quarter"),
                ("not now", "not now"),
                ("not the right time", "not the right time"),
                ("revisit", "revisit"),
                ("later", "later"),
                ("wait", "wait"),
            ]:
                if multi in phrase and kw not in timing_kws:
                    timing_kws.append(kw)

    if price_kws:
        rules.append(PlaybookRule(
            rule_id="objection-price",
            label="objection_price",
            keywords=price_kws,
            confidence=0.9,
        ))

    if timing_kws:
        rules.append(PlaybookRule(
            rule_id="objection-timing",
            label="objection_timing",
            keywords=timing_kws,
            confidence=0.9,
        ))

    return rules


def _split_sections(content: str) -> list[str]:
    """Split markdown on ## / ### headings into a list of section strings."""
    raw = re.split(r"(?m)^(#{2,3} )", content)
    sections: list[str] = []
    i = 0
    if raw and not raw[0].startswith("#"):
        preamble = raw[0].strip()
        if preamble:
            sections.append(preamble)
        i = 1
    while i < len(raw) - 1:
        sections.append(raw[i] + raw[i + 1])
        i += 2
    return sections or [content]


def _tokenize(text: str) -> list[str]:
    """Lowercase, strip punctuation, split on whitespace for BM25."""
    return re.sub(r"[^\w\s]", " ", text.lower()).split()


def retrieve_sections(content: str, query: str, max_sections: int = 3) -> str:
    """BM25 retrieval over playbook sections.

    Splits content on ## / ### headings, builds a BM25Okapi index, queries
    with the provided string, and returns the top max_sections sections.
    Falls back to returning full content when BM25 scores everything zero
    (e.g. query terms appear nowhere in the playbook).

    The query should be built from the trigger label keywords + matched text
    so BM25 can find the section most relevant to the specific moment.
    """
    if not content:
        return content

    from rank_bm25 import BM25Okapi  # lazy import -- rank_bm25 is optional at import time

    sections = _split_sections(content)
    if len(sections) <= 1:
        return content

    tokenized_corpus = [_tokenize(s) for s in sections]
    bm25 = BM25Okapi(tokenized_corpus)

    query_tokens = _tokenize(query)
    scores = bm25.get_scores(query_tokens)

    ranked = sorted(range(len(sections)), key=lambda i: scores[i], reverse=True)
    top = [sections[i] for i in ranked[:max_sections] if scores[i] > 0]

    if not top:
        return content

    return "\n\n---\n\n".join(top)


def extract_relevant_sections(content: str, label: str, max_sections: int = 3) -> str:
    """Keyword-scoring fallback used when no trigger matched-text is available."""
    if not content:
        return content

    sections = _split_sections(content)
    if not sections:
        return content

    keywords = _LABEL_KEYWORDS.get(label, [])

    def _score(section: str) -> int:
        lower = section.lower()
        return sum(1 for kw in keywords if kw in lower)

    scored = sorted(sections, key=_score, reverse=True)
    top = [s for s in scored[:max_sections] if _score(s) > 0]

    return "\n\n---\n\n".join(top) if top else content
