"""LLM provider abstractions for the coach pipeline.

The coach must not know which LLMProvider it uses.

Ref: Anthropic Messages API — https://platform.claude.com/docs/en/api/messages
     Tool use for structured output; system list for prompt caching.
"""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, Sequence, runtime_checkable

from coach.stt import STTResult
from coach.trigger import TriggerResult

log = logging.getLogger(__name__)

PROMPT_VERSION = "coach_v1"
_PROMPTS_DIR = Path(__file__).parent.parent.parent.parent / "prompts"

LABELS = ["objection_price", "objection_timing", "competitor",
          "pricing_question", "buying_signal", "confusion", "none"]

_EMIT_TIP_TOOL = {
    "name": "emit_tip",
    "description": "Emit a coaching tip for the sales rep.",
    "input_schema": {
        "type": "object",
        "properties": {
            "show": {
                "type": "boolean",
                "description": "Whether to display the tip",
            },
            "tip": {
                "type": "string",
                "description": "The coaching tip text, ≤25 words",
            },
            "label": {
                "type": "string",
                "enum": LABELS,
            },
            "confidence": {
                "type": "number",
                "description": "Confidence score 0.0–1.0",
            },
            "playbook_ref": {
                "type": ["string", "null"],
                "description": "Playbook rule ID that triggered this tip",
            },
        },
        "required": ["show", "tip", "label", "confidence", "playbook_ref"],
    },
}


@dataclass(frozen=True)
class TipResponse:
    show: bool
    tip: str
    label: str
    confidence: float
    playbook_ref: str | None
    prompt_version: str = PROMPT_VERSION
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0

    def word_count(self) -> int:
        return len(self.tip.split())

    def is_valid(self, max_words: int = 25) -> bool:
        return (
            self.label in LABELS
            and 0.0 <= self.confidence <= 1.0
            and (not self.show or self.word_count() <= max_words)
        )


@runtime_checkable
class LLMProvider(Protocol):
    async def generate_tip(
        self,
        transcript_window: list[STTResult],
        trigger: TriggerResult,
        playbook_snippet: str,
    ) -> TipResponse: ...

    async def close(self) -> None: ...


class ScriptedLLM:
    """Returns pre-scripted TipResponses in order — deterministic tests."""

    def __init__(self, responses: Sequence[TipResponse]) -> None:
        self._responses = list(responses)
        self._idx = 0

    async def generate_tip(
        self,
        transcript_window: list[STTResult],
        trigger: TriggerResult,
        playbook_snippet: str,
    ) -> TipResponse:
        if self._idx < len(self._responses):
            resp = self._responses[self._idx]
            self._idx += 1
            return resp
        # Default: show=False when script is exhausted
        return TipResponse(show=False, tip="", label="none", confidence=0.0, playbook_ref=None)

    async def close(self) -> None:
        pass


class AnthropicLLM:
    """Calls the Anthropic Messages API with tool_use for structured tip output.

    Ref: https://platform.claude.com/docs/en/api/messages
    Uses prompt caching on the static system + playbook prefix to reduce latency
    and cost on repeated calls within the same call session.
    """

    def __init__(
        self,
        api_key: str,
        model: str,
        fallback_model: str | None = None,
        timeout_s: float = 10.0,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._fallback_model = fallback_model
        self._timeout_s = timeout_s
        self._system_prompt = self._load_system_prompt()

    @staticmethod
    def _load_system_prompt() -> str:
        path = _PROMPTS_DIR / f"{PROMPT_VERSION}.md"
        if path.exists():
            return path.read_text()
        return "You are a real-time AI sales coach. Call emit_tip with your response."

    def _build_user_message(
        self,
        transcript_window: list[STTResult],
        trigger: TriggerResult,
        playbook_snippet: str,
    ) -> str:
        lines = [
            f"## Trigger\nLabel: {trigger.label}",
            f"Matched text: {trigger.matched_text or '(none)'}",
            "",
            "## Playbook guidance",
            playbook_snippet or "(no specific guidance)",
            "",
            "## Recent transcript (last 90 s)",
        ]
        for u in transcript_window[-15:]:  # cap at 15 utterances
            role = "REP" if u.speaker == 0 else "CUSTOMER"
            lines.append(f"[{role}] {u.text}")
        return "\n".join(lines)

    async def generate_tip(
        self,
        transcript_window: list[STTResult],
        trigger: TriggerResult,
        playbook_snippet: str,
    ) -> TipResponse:
        import anthropic  # import here so the rest of the codebase works without API keys

        client = anthropic.AsyncAnthropic(api_key=self._api_key)
        user_msg = self._build_user_message(transcript_window, trigger, playbook_snippet)

        async def _call(model: str) -> TipResponse:
            response = await client.messages.create(
                model=model,
                max_tokens=256,
                system=[
                    {
                        "type": "text",
                        "text": self._system_prompt,
                        "cache_control": {"type": "ephemeral"},
                    }
                ],
                tools=[_EMIT_TIP_TOOL],
                tool_choice={"type": "tool", "name": "emit_tip"},
                messages=[{"role": "user", "content": user_msg}],
                timeout=self._timeout_s,
            )
            for block in response.content:
                if block.type == "tool_use" and block.name == "emit_tip":
                    inp = block.input
                    usage = response.usage
                    return TipResponse(
                        show=bool(inp.get("show", False)),
                        tip=str(inp.get("tip", "")),
                        label=str(inp.get("label", "none")),
                        confidence=float(inp.get("confidence", 0.0)),
                        playbook_ref=inp.get("playbook_ref"),
                        prompt_version=PROMPT_VERSION,
                        model=model,
                        input_tokens=getattr(usage, "input_tokens", 0),
                        output_tokens=getattr(usage, "output_tokens", 0),
                        cache_read_tokens=getattr(usage, "cache_read_input_tokens", 0),
                    )
            return TipResponse(show=False, tip="", label="none", confidence=0.0, playbook_ref=None)

        try:
            return await _call(self._model)
        except Exception as exc:
            log.warning("Primary model failed: %s", exc)
            if self._fallback_model:
                try:
                    return await _call(self._fallback_model)
                except Exception as exc2:
                    log.error("Fallback model also failed: %s", exc2)
            return TipResponse(show=False, tip="", label="none", confidence=0.0, playbook_ref=None)

    async def close(self) -> None:
        pass


class GroqLLM:
    """Groq LLM for tip generation using Llama 3.1 (free tier).

    Ref: https://console.groq.com/docs/openai
    Uses Groq's OpenAI-compatible chat completions API with JSON mode.
    """

    def __init__(
        self,
        api_key: str,
        model: str = "qwen/qwen3.8-27b",
        timeout_s: float = 10.0,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout_s = timeout_s
        self._system_prompt = AnthropicLLM._load_system_prompt()

    def _build_messages(
        self,
        transcript_window: list[STTResult],
        trigger: TriggerResult,
        playbook_snippet: str,
    ) -> list[dict]:
        schema_hint = (
            '{"show": true|false, "tip": "≤25 words", '
            '"label": "' + "|".join(LABELS) + '", '
            '"confidence": 0.0-1.0, "playbook_ref": "string or null"}'
        )
        system = (
            self._system_prompt
            + "\n\nRespond with ONLY valid JSON — no markdown fences, no extra text:\n"
            + schema_hint
        )
        lines = [
            f"## Trigger\nLabel: {trigger.label}",
            f"Matched text: {trigger.matched_text or '(none)'}",
            "",
            "## Playbook guidance",
            playbook_snippet or "(no specific guidance)",
            "",
            "## Recent transcript (last 90 s)",
        ]
        for u in transcript_window[-15:]:
            role = "REP" if u.speaker == 0 else "CUSTOMER"
            lines.append(f"[{role}] {u.text}")
        return [
            {"role": "system", "content": system},
            {"role": "user", "content": "\n".join(lines)},
        ]

    async def generate_tip(
        self,
        transcript_window: list[STTResult],
        trigger: TriggerResult,
        playbook_snippet: str,
    ) -> TipResponse:
        from groq import AsyncGroq  # lazy import — works without key in tests

        client = AsyncGroq(api_key=self._api_key)
        messages = self._build_messages(transcript_window, trigger, playbook_snippet)
        try:
            response = await client.chat.completions.create(
                model=self._model,
                messages=messages,  # type: ignore[arg-type]
                max_tokens=256,
                timeout=self._timeout_s,
            )
            raw = response.choices[0].message.content or "{}"
            # Strip markdown code fences if present (```json ... ```)
            raw = raw.strip()
            if raw.startswith("```"):
                raw = raw.split("```", 2)[1]
                if raw.startswith("json"):
                    raw = raw[4:]
                raw = raw.rsplit("```", 1)[0].strip()
            # Strip <think>...</think> blocks emitted by reasoning models
            if "<think>" in raw:
                raw = raw[raw.rfind("</think>") + len("</think>"):].strip()
            data = json.loads(raw)
            label = str(data.get("label", "none"))
            if label not in LABELS:
                label = "none"
            usage = response.usage
            return TipResponse(
                show=bool(data.get("show", False)),
                tip=str(data.get("tip", "")),
                label=label,
                confidence=float(data.get("confidence", 0.0)),
                playbook_ref=data.get("playbook_ref"),
                prompt_version=PROMPT_VERSION,
                model=self._model,
                input_tokens=getattr(usage, "prompt_tokens", 0),
                output_tokens=getattr(usage, "completion_tokens", 0),
            )
        except Exception as exc:
            log.error("GroqLLM error: %s", exc)
            return TipResponse(show=False, tip="", label="none", confidence=0.0, playbook_ref=None)

    async def close(self) -> None:
        pass
