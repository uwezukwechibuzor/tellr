"""Coach — orchestrates trigger engine → LLM → tip filtering → publisher.

Tip filtering rules (per AGENTS.md §6):
  - Drop if show=False
  - Drop if confidence < playbook.threshold (default 0.7)
  - Drop if tip duplicates one from the last 120 s
  - Drop if cooldown has not elapsed since last tip
  - Drop if tip arrives > 4 s after the utterance ended (stale)
"""
from __future__ import annotations

import hashlib
import logging
import uuid
from dataclasses import dataclass, field

from coach.clock import Clock, RealClock
from coach.llm import LLMProvider, TipResponse
from coach.playbook import Playbook, _LABEL_KEYWORDS, extract_relevant_sections, retrieve_sections
from coach.publisher import NullPublisher, Publisher
from coach.stt import STTResult
from coach.transcript import TranscriptBuffer
from coach.trigger import SpeakerRole, TriggerEngine, TriggerResult

log = logging.getLogger(__name__)

_DEDUP_WINDOW_S = 120
_STALE_THRESHOLD_MS = 4000


def _tip_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


@dataclass
class Coach:
    """Per-call coach instance.  Create one per call, discard when call ends."""

    playbook: Playbook
    trigger_engine: TriggerEngine
    llm: LLMProvider
    buffer: TranscriptBuffer
    publisher: Publisher = field(default_factory=NullPublisher)
    clock: Clock = field(default_factory=RealClock)

    # State — use -inf so the first tip always passes the cooldown check
    _last_tip_at: float = field(default=-float("inf"), init=False, repr=False)
    _recent_hashes: list[tuple[float, str]] = field(default_factory=list, init=False, repr=False)

    async def on_utterance(
        self,
        result: STTResult,
        role: SpeakerRole,
        call_id: str,
        utterance_end_wall_ms: int,
    ) -> TipResponse | None:
        """Process one final utterance.  Returns the tip if shown, else None."""
        trigger = self.trigger_engine.evaluate(result, role)
        log.info("trigger role=%s fired=%s label=%s match=%r", role, trigger.fired, trigger.label, trigger.matched_text)
        if not trigger.fired:
            return None

        # Cooldown check
        now = self.clock.now()
        if now - self._last_tip_at < self.playbook.cooldown_s:
            log.info("cooldown active (%.0fs < %ds), suppressing tip", now - self._last_tip_at, self.playbook.cooldown_s)
            return None

        transcript_window = self.buffer.get_window(90.0)
        tip_resp = await self.llm.generate_tip(
            transcript_window=transcript_window,
            trigger=trigger,
            playbook_snippet=self._playbook_snippet(trigger),
        )

        # Stale check
        fired_at_ms = int(self.clock.now() * 1000)
        if (fired_at_ms - utterance_end_wall_ms) > _STALE_THRESHOLD_MS:
            log.info("tip stale (%d ms > %d ms), suppressing", fired_at_ms - utterance_end_wall_ms, _STALE_THRESHOLD_MS)
            return None

        # Confidence threshold
        log.info("llm response show=%s confidence=%.2f tip=%r", tip_resp.show, tip_resp.confidence, tip_resp.tip[:60])
        if not tip_resp.show or tip_resp.confidence < self.playbook.threshold:
            log.info("tip suppressed: show=%s confidence=%.2f threshold=%.2f", tip_resp.show, tip_resp.confidence, self.playbook.threshold)
            return None

        # Word-count guard — truncate rather than suppress
        if tip_resp.word_count() > self.playbook.max_tip_words:
            words = tip_resp.tip.split()
            tip_resp.tip = " ".join(words[: self.playbook.max_tip_words])
            log.info("tip truncated to %d words", self.playbook.max_tip_words)

        # Dedup: drop if same content shown in last 120 s
        h = _tip_hash(tip_resp.tip)
        self._prune_hashes(now)
        if any(hsh == h for _, hsh in self._recent_hashes):
            log.info("duplicate tip suppressed (same content in last %ds)", _DEDUP_WINDOW_S)
            return None

        # Publish
        tip_id = str(uuid.uuid4())
        payload = {
            "id": tip_id,
            "call_id": call_id,
            "tenant_id": self.playbook.tenant_id,
            "trigger_label": trigger.label,
            "tip": tip_resp.tip,
            "label": tip_resp.label,
            "confidence": tip_resp.confidence,
            "playbook_ref": tip_resp.playbook_ref or trigger.rule_id,
            "prompt_version": tip_resp.prompt_version,
            "model": tip_resp.model,
            "published_at_ms": fired_at_ms,
        }
        await self.publisher.publish(self.playbook.tenant_id, call_id, payload)

        self._last_tip_at = now
        self._recent_hashes.append((now, h))
        return tip_resp

    def _playbook_snippet(self, trigger: TriggerResult) -> str:
        label = "none"
        rule_header = ""
        if trigger.rule_id:
            for rule in self.playbook.rules:
                if rule.rule_id == trigger.rule_id:
                    label = rule.label
                    rule_header = f"Rule: {rule.rule_id} ({rule.label})\n"
                    break

        content = self.playbook.system_prompt_extra
        if not content:
            return rule_header

        # Build BM25 query: label expansion keywords + the actual matched text.
        # This lets BM25 find e.g. "Handoff / AcmeCloud" for a buying_signal
        # triggered by "when can we start", or the right battlecard for "salesforce".
        label_kws = " ".join(_LABEL_KEYWORDS.get(label, []))
        matched = trigger.matched_text or ""
        query = f"{label_kws} {matched}".strip()

        relevant = retrieve_sections(content, query) if query else extract_relevant_sections(content, label)
        return rule_header + relevant

    def _prune_hashes(self, now: float) -> None:
        cutoff = now - _DEDUP_WINDOW_S
        self._recent_hashes = [(t, h) for t, h in self._recent_hashes if t >= cutoff]
