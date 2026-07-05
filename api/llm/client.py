"""Thin wrapper around the Anthropic SDK so every LLM call in the codebase
goes through one place (model swap, token/latency capture, structured JSON
parsing, etc.)."""

import json
import os
import re
import time
from dataclasses import dataclass
from typing import Any

from anthropic import Anthropic

DEFAULT_MODEL = "claude-sonnet-4-6"

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)


def strip_code_fence(text: str) -> str:
    """Strip a ```json ... ``` (or bare ```) fence an LLM sometimes wraps
    structured output in, despite being told not to."""
    return _FENCE_RE.sub("", text.strip()).strip()


def parse_json_response(text: str) -> Any:
    cleaned = strip_code_fence(text)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as e:
        raise ValueError(f"LLM did not return valid JSON: {text[:500]!r}") from e


@dataclass
class LLMResult:
    text: str
    input_tokens: int
    output_tokens: int
    latency_ms: int

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass
class LLMUsage:
    input_tokens: int
    output_tokens: int
    latency_ms: int

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


class LLMClient:
    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        self._client = Anthropic(api_key=api_key or os.getenv("ANTHROPIC_API_KEY"))
        env_model = os.getenv("ANTHROPIC_MODEL", DEFAULT_MODEL)
        self.model: str = model if model is not None else env_model

    def complete(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        max_tokens: int = 1024,
    ) -> LLMResult:
        start = time.perf_counter()
        response = self._client.messages.create(
            model=self.model,  # type: ignore[arg-type]
            system=system,
            messages=messages,  # type: ignore[arg-type]
            max_tokens=max_tokens,
        )
        latency_ms = int((time.perf_counter() - start) * 1000)
        text = "".join(block.text for block in response.content if block.type == "text")
        return LLMResult(
            text=text,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            latency_ms=latency_ms,
        )


_default_client: LLMClient | None = None


def get_client() -> LLMClient:
    global _default_client
    if _default_client is None:
        _default_client = LLMClient()
    return _default_client
