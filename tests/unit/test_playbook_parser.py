"""Unit tests for parse_playbook_rules and extract_relevant_sections."""
from __future__ import annotations

import pytest

from coach.playbook import Playbook, extract_relevant_sections, parse_playbook_rules, retrieve_sections


_FLOWCRM_SNIPPET = """
## Competitive Battlecards & Objection Scripts
* **Objection: "Too expensive / Out of budget"**
  * Pivot: acknowledge budget, then quantify admin waste.
* **Objection: "Revisit next quarter"**
  * Pivot: uncover hidden risk.
* **Vs. Salesforce:** Emphasize Speed & TCO.
* **Vs. HubSpot:** Emphasize Outbound & Forecasting Depth.
* **Vs. Pipedrive:** Emphasize Scale & AI.
"""

_COMPETITOR_ONLY = """
* **Vs. Acme CRM:** We have better integrations.
* **Vs. DealCloud:** No per-seat implementation fee.
"""

_OBJECTION_ONLY = """
* **Objection: "It costs too much"**
  * Acknowledge, then pivot to ROI.
* **Objection: "Not the right time for us"**
  * Surface the cost of waiting.
"""

_EMPTY = "# A playbook with no structured sections.\n\nJust prose text here."


class TestCompetitorParsing:
    def test_extracts_competitor_names(self) -> None:
        rules = parse_playbook_rules(_FLOWCRM_SNIPPET)
        comp = next((r for r in rules if r.label == "competitor"), None)
        assert comp is not None
        names = comp.competitors
        assert "salesforce" in names
        assert "hubspot" in names
        assert "pipedrive" in names

    def test_competitor_rule_id(self) -> None:
        rules = parse_playbook_rules(_FLOWCRM_SNIPPET)
        comp = next(r for r in rules if r.label == "competitor")
        assert comp.rule_id == "competitor-mention"

    def test_competitor_confidence(self) -> None:
        rules = parse_playbook_rules(_FLOWCRM_SNIPPET)
        comp = next(r for r in rules if r.label == "competitor")
        assert comp.confidence == 0.9

    def test_custom_competitors_only(self) -> None:
        rules = parse_playbook_rules(_COMPETITOR_ONLY)
        comp = next((r for r in rules if r.label == "competitor"), None)
        assert comp is not None
        assert "acme crm" in comp.competitors
        assert "dealcloud" in comp.competitors

    def test_no_duplicate_competitors(self) -> None:
        content = _FLOWCRM_SNIPPET + "\n* **Vs. Salesforce:** Again."
        rules = parse_playbook_rules(content)
        comp = next(r for r in rules if r.label == "competitor")
        assert comp.competitors.count("salesforce") == 1


class TestObjectionParsing:
    def test_extracts_price_objection(self) -> None:
        rules = parse_playbook_rules(_FLOWCRM_SNIPPET)
        price = next((r for r in rules if r.label == "objection_price"), None)
        assert price is not None
        # At least one keyword that matches what a customer would say
        assert len(price.keywords) > 0

    def test_extracts_timing_objection(self) -> None:
        rules = parse_playbook_rules(_FLOWCRM_SNIPPET)
        timing = next((r for r in rules if r.label == "objection_timing"), None)
        assert timing is not None
        assert any(k in ("next quarter", "revisit") for k in timing.keywords)

    def test_price_objection_from_cost_phrase(self) -> None:
        rules = parse_playbook_rules(_OBJECTION_ONLY)
        price = next((r for r in rules if r.label == "objection_price"), None)
        assert price is not None

    def test_timing_objection_from_right_time_phrase(self) -> None:
        rules = parse_playbook_rules(_OBJECTION_ONLY)
        timing = next((r for r in rules if r.label == "objection_timing"), None)
        assert timing is not None


class TestEmptyAndFallback:
    def test_no_rules_for_plain_prose(self) -> None:
        rules = parse_playbook_rules(_EMPTY)
        assert rules == []

    def test_empty_string_returns_no_rules(self) -> None:
        assert parse_playbook_rules("") == []


class TestMergeWithDefaults:
    """parse_playbook_rules output merged into Playbook.default() as server.py does."""

    def _merged_playbook(self, content: str) -> Playbook:
        playbook = Playbook.default("tenant-1")
        parsed = parse_playbook_rules(content)
        if parsed:
            parsed_labels = {r.label for r in parsed}
            kept = [r for r in playbook.rules if r.label not in parsed_labels]
            playbook.rules = kept + parsed
        return playbook

    def test_parsed_competitor_replaces_default_competitor_rule(self) -> None:
        playbook = self._merged_playbook(_COMPETITOR_ONLY)
        comp_rules = [r for r in playbook.rules if r.label == "competitor"]
        # Only one competitor rule, and it uses parsed names not hardcoded ones
        assert len(comp_rules) == 1
        assert "acme crm" in comp_rules[0].competitors
        # Default hardcoded names should NOT be present
        assert "salesforce" not in comp_rules[0].competitors

    def test_default_rules_for_unparsed_labels_are_kept(self) -> None:
        playbook = self._merged_playbook(_COMPETITOR_ONLY)
        labels = {r.label for r in playbook.rules}
        # These labels have no equivalent in _COMPETITOR_ONLY, so defaults survive
        assert "pricing_question" in labels
        assert "confusion" in labels
        assert "buying_signal" in labels

    def test_parsed_competitor_matches_in_trigger_engine(self) -> None:
        from coach.stt import STTResult
        from coach.trigger import SpeakerRole, TriggerEngine

        playbook = self._merged_playbook(_COMPETITOR_ONLY)
        engine = TriggerEngine(playbook)
        result = STTResult(
            text="We are currently using Acme CRM for all our sales tracking.",
            words=[], speaker=1, start_ms=0, end_ms=1000,
            is_final=True, speech_final=True,
        )
        tr = engine.evaluate(result, SpeakerRole.CUSTOMER)
        assert tr.fired
        assert tr.label == "competitor"
        assert tr.matched_text is not None

    def test_hardcoded_competitor_does_not_fire_after_replacement(self) -> None:
        """When custom playbook replaces the competitor rule, old hardcoded names are gone."""
        from coach.stt import STTResult
        from coach.trigger import SpeakerRole, TriggerEngine

        playbook = self._merged_playbook(_COMPETITOR_ONLY)
        engine = TriggerEngine(playbook)
        result = STTResult(
            text="We use Salesforce and HubSpot.",
            words=[], speaker=1, start_ms=0, end_ms=1000,
            is_final=True, speech_final=True,
        )
        tr = engine.evaluate(result, SpeakerRole.CUSTOMER)
        # Salesforce/HubSpot not in _COMPETITOR_ONLY, so no competitor trigger
        assert not tr.fired or tr.label != "competitor"


_MULTI_SECTION_PLAYBOOK = """
## 1. Company Context
FlowCRM delivers pipeline visibility in 24 hours.
AcmeCloud went live with 45 reps in 1 day.

## 2. Pricing & Packaging
Starter: $49/seat/month. Growth: $79/seat/month (most popular).
Never offer a discount on the first call.

## 3. Competitive Battlecards
* **Vs. Salesforce:** $0 implementation vs. $50k–$150k.
* **Vs. HubSpot:** Purpose-built for complex B2B deals.

## 4. Closing & Onboarding Handoff
Within 4 hours of Closed Won, complete the CS Handoff Tab.
Reference AcmeCloud case study for setup time proof.
Trial: 14-day sandbox with 5 reps to generate ROI data.
"""


class TestExtractRelevantSections:
    def test_buying_signal_returns_closing_section(self) -> None:
        result = extract_relevant_sections(_MULTI_SECTION_PLAYBOOK, "buying_signal")
        assert "Handoff" in result or "AcmeCloud" in result or "24 hour" in result

    def test_competitor_returns_battlecard_section(self) -> None:
        result = extract_relevant_sections(_MULTI_SECTION_PLAYBOOK, "competitor")
        assert "Salesforce" in result or "HubSpot" in result

    def test_pricing_question_returns_pricing_section(self) -> None:
        result = extract_relevant_sections(_MULTI_SECTION_PLAYBOOK, "pricing_question")
        assert "$49" in result or "Growth" in result or "Starter" in result

    def test_does_not_return_full_playbook_when_match_found(self) -> None:
        full_len = len(_MULTI_SECTION_PLAYBOOK)
        result = extract_relevant_sections(_MULTI_SECTION_PLAYBOOK, "competitor")
        # Should be significantly shorter than the full playbook
        assert len(result) < full_len

    def test_falls_back_to_full_content_when_no_match(self) -> None:
        result = extract_relevant_sections(_MULTI_SECTION_PLAYBOOK, "none")
        assert result == _MULTI_SECTION_PLAYBOOK

    def test_empty_content_returns_empty(self) -> None:
        assert extract_relevant_sections("", "buying_signal") == ""

    def test_plain_prose_no_headings_returns_full_content(self) -> None:
        prose = "This is a simple playbook with no headings."
        result = extract_relevant_sections(prose, "competitor")
        assert result == prose


class TestBM25Retrieval:
    def test_buying_signal_query_returns_closing_section(self) -> None:
        result = retrieve_sections(
            _MULTI_SECTION_PLAYBOOK,
            "buying signal when can we start onboard setup close handoff",
        )
        assert "Handoff" in result or "AcmeCloud" in result or "24 hour" in result

    def test_competitor_query_returns_battlecard_section(self) -> None:
        result = retrieve_sections(
            _MULTI_SECTION_PLAYBOOK,
            "competitor vs salesforce battlecard",
        )
        assert "Salesforce" in result or "HubSpot" in result

    def test_pricing_query_returns_pricing_section(self) -> None:
        result = retrieve_sections(
            _MULTI_SECTION_PLAYBOOK,
            "pricing price plan seat cost starter growth",
        )
        assert "$49" in result or "Growth" in result or "Starter" in result

    def test_bm25_returns_fewer_sections_than_full_playbook(self) -> None:
        full_len = len(_MULTI_SECTION_PLAYBOOK)
        result = retrieve_sections(_MULTI_SECTION_PLAYBOOK, "competitor vs salesforce")
        assert len(result) < full_len

    def test_zero_score_query_falls_back_to_full_content(self) -> None:
        result = retrieve_sections(_MULTI_SECTION_PLAYBOOK, "xyzzy quux nonce")
        assert result == _MULTI_SECTION_PLAYBOOK

    def test_empty_content_returns_empty(self) -> None:
        assert retrieve_sections("", "any query") == ""

    def test_single_section_returns_full_content(self) -> None:
        single = "No headings here, just a paragraph about pricing and competitors."
        assert retrieve_sections(single, "competitor") == single

    def test_matched_text_improves_specificity(self) -> None:
        # "salesforce" in the query should pull the battlecard, not pricing
        result_comp = retrieve_sections(_MULTI_SECTION_PLAYBOOK, "competitor salesforce")
        result_price = retrieve_sections(_MULTI_SECTION_PLAYBOOK, "pricing seat cost")
        assert result_comp != result_price
