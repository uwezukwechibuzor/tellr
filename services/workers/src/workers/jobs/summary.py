"""Call summary job — generates a structured call summary via LLM.

Uses Anthropic tool_use (same pattern as services/coach/src/coach/llm.py)
to force structured JSON output. Prompt lives in
services/workers/prompts/summary_v1.md, never inlined.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from workers.jobs.base import JobResult

log = logging.getLogger(__name__)

PROMPT_VERSION = "summary_v1"
_PROMPTS_DIR = Path(__file__).parents[3] / "prompts"

_EMIT_SUMMARY_TOOL = {
    "name": "emit_summary",
    "description": "Output the structured call summary.",
    "input_schema": {
        "type": "object",
        "properties": {
            "summary": {
                "type": "string",
                "description": "2–3 paragraph narrative summary of the call (≤200 words).",
            },
            "next_steps": {
                "type": "array",
                "items": {"type": "string"},
                "description": "3–5 concrete next steps, each starting with an action verb.",
                "minItems": 1,
                "maxItems": 7,
            },
            "topics_covered": {
                "type": "array",
                "items": {"type": "string"},
                "description": "3–8 short topic labels.",
                "minItems": 1,
                "maxItems": 10,
            },
        },
        "required": ["summary", "next_steps", "topics_covered"],
    },
}


@dataclass(frozen=True)
class SummaryResult:
    summary: str
    next_steps: list[str]
    topics_covered: list[str]
    prompt_version: str = PROMPT_VERSION
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "summary": self.summary,
            "next_steps": self.next_steps,
            "topics_covered": self.topics_covered,
            "prompt_version": self.prompt_version,
            "model": self.model,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
        }


@runtime_checkable
class SummaryLLM(Protocol):
    async def generate_summary(self, transcript: list[str]) -> SummaryResult:
        ...


class ScriptedSummaryLLM:
    """Test double for SummaryLLM — returns preset responses in sequence."""

    def __init__(self, responses: list[SummaryResult]) -> None:
        self._responses = list(responses)
        self._index = 0

    async def generate_summary(self, transcript: list[str]) -> SummaryResult:  # noqa: ARG002
        if self._index < len(self._responses):
            result = self._responses[self._index]
            self._index += 1
            return result
        return SummaryResult(
            summary="No scripted response available.",
            next_steps=[],
            topics_covered=[],
        )


class AnthropicSummaryLLM:
    """Production SummaryLLM backed by Anthropic tool_use.

    Model names come from COACH_MODEL / COACH_FALLBACK_MODEL env vars.
    Ref: https://docs.anthropic.com/en/api/messages
    """

    def __init__(self, model: str, fallback_model: str | None = None, timeout_s: float = 30.0) -> None:
        import anthropic  # noqa: PLC0415

        self._client = anthropic.AsyncAnthropic()
        self._model = model
        self._fallback = fallback_model
        self._timeout_s = timeout_s
        self._system = self._load_system_prompt()

    @staticmethod
    def _load_system_prompt() -> str:
        path = _PROMPTS_DIR / "summary_v1.md"
        return path.read_text(encoding="utf-8")

    async def generate_summary(self, transcript: list[str]) -> SummaryResult:
        user_text = "\n".join(f"[{i + 1}] {line}" for i, line in enumerate(transcript))
        return await self._call(self._model, user_text)

    async def _call(self, model: str, user_text: str) -> SummaryResult:
        import anthropic  # noqa: PLC0415

        try:
            resp = await self._client.messages.create(
                model=model,
                max_tokens=1024,
                system=[{"type": "text", "text": self._system, "cache_control": {"type": "ephemeral"}}],
                tools=[_EMIT_SUMMARY_TOOL],
                tool_choice={"type": "tool", "name": "emit_summary"},
                messages=[{"role": "user", "content": f"Transcript:\n{user_text}"}],
                timeout=self._timeout_s,
            )
        except (anthropic.APITimeoutError, anthropic.APIConnectionError) as exc:
            if self._fallback and model != self._fallback:
                log.warning("summary LLM timeout on %s, retrying with %s", model, self._fallback)
                return await self._call(self._fallback, user_text)
            raise RuntimeError(f"summary LLM failed: {exc}") from exc

        for block in resp.content:
            if block.type == "tool_use" and block.name == "emit_summary":
                args = block.input if isinstance(block.input, dict) else json.loads(block.input)
                return SummaryResult(
                    summary=args.get("summary", ""),
                    next_steps=args.get("next_steps", []),
                    topics_covered=args.get("topics_covered", []),
                    prompt_version=PROMPT_VERSION,
                    model=model,
                    input_tokens=resp.usage.input_tokens,
                    output_tokens=resp.usage.output_tokens,
                )
        raise RuntimeError("LLM did not call emit_summary tool")


class SummaryJob:
    """Post-call summary job."""

    name = "summary"

    def __init__(self, llm: SummaryLLM) -> None:
        self._llm = llm

    async def run(self, event: Any) -> JobResult:
        transcript: list[str] = getattr(event, "transcript_lines", [])
        try:
            result = await self._llm.generate_summary(transcript)
            return JobResult(job_name=self.name, success=True, data=result.to_dict())
        except Exception as exc:  # noqa: BLE001
            log.exception("summary job failed for call %s", getattr(event, "call_id", "?"))
            return JobResult(job_name=self.name, success=False, data={}, error=str(exc))
