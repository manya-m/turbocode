"""Model access: streaming chat with tool calls, retries, token and cost accounting, budget cap."""

import os
import time
from dataclasses import dataclass, field

from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI

DEFAULT_MODEL = os.environ.get("TURBOCODE_MODEL", "z-ai/glm-5.3")
BASE_URL = os.environ.get("TURBOCODE_BASE_URL", "https://openrouter.ai/api/v1")
REASONING = os.environ.get("TURBOCODE_REASONING")  # low | medium | high: caps "thinking" tokens on OpenRouter

# USD per million tokens (input, output). Used only when the provider does not report cost.
FALLBACK_PRICES = {"z-ai/glm-5.3": (0.07, 1.40)}


class BudgetExceeded(Exception):
    pass


@dataclass
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cached_tokens: int = 0
    cost: float = 0.0
    calls: int = 0

    def summary(self) -> str:
        return (f"{self.prompt_tokens / 1000:.1f}k in · {self.completion_tokens / 1000:.1f}k out · "
                f"${self.cost:.4f} · {self.calls} calls")


@dataclass
class LLM:
    model: str = DEFAULT_MODEL
    max_cost: float | None = None
    reasoning: str | None = REASONING
    usage: Usage = field(default_factory=Usage)
    last_prompt_tokens: int = 0

    def __post_init__(self):
        self.client = OpenAI(
            base_url=BASE_URL,
            api_key=os.environ.get("OPENROUTER_API_KEY", "missing-key"),
            max_retries=6,
            timeout=600,
        )

    # ---- accounting -------------------------------------------------------
    def _check_budget(self):
        if self.max_cost is not None and self.usage.cost >= self.max_cost:
            raise BudgetExceeded(f"budget of ${self.max_cost:.2f} reached (spent ${self.usage.cost:.4f})")

    def _extra(self) -> dict:
        extra = {"usage": {"include": True}}
        if self.reasoning:
            extra["reasoning"] = {"effort": self.reasoning}
        return extra

    def _record(self, usage):
        if usage is None:
            return
        prompt = usage.prompt_tokens or 0
        completion = usage.completion_tokens or 0
        details = getattr(usage, "prompt_tokens_details", None)
        cached = (getattr(details, "cached_tokens", 0) or 0) if details else 0
        cost = getattr(usage, "cost", None)
        if cost is None and getattr(usage, "model_extra", None):
            cost = usage.model_extra.get("cost")
        if cost is None:
            price_in, price_out = FALLBACK_PRICES.get(self.model, (1.0, 3.0))
            cost = (prompt * price_in + completion * price_out) / 1e6
        self.usage.prompt_tokens += prompt
        self.usage.completion_tokens += completion
        self.usage.cached_tokens += cached
        self.usage.cost += float(cost)
        self.usage.calls += 1
        self.last_prompt_tokens = prompt

    # ---- calls ------------------------------------------------------------
    def stream(self, messages, tools=None, on_text=None, on_reasoning=None):
        """Stream one assistant turn. Returns (message_dict, finish_reason)."""
        self._check_budget()
        kwargs = dict(model=self.model, messages=messages, stream=True,
                      stream_options={"include_usage": True}, extra_body=self._extra())
        if tools:
            kwargs["tools"] = tools
        for attempt in range(4):
            content, calls, finish, usage = "", {}, None, None
            try:
                for chunk in self.client.chat.completions.create(**kwargs):
                    if chunk.usage:
                        usage = chunk.usage
                    if not chunk.choices:
                        continue
                    choice = chunk.choices[0]
                    delta = choice.delta
                    reasoning = getattr(delta, "reasoning", None) or (delta.model_extra or {}).get("reasoning")
                    if reasoning and on_reasoning:
                        on_reasoning(reasoning)
                    if delta.content:
                        content += delta.content
                        if on_text:
                            on_text(delta.content)
                    for piece in delta.tool_calls or []:
                        call = calls.setdefault(piece.index, {"id": "", "type": "function",
                                                              "function": {"name": "", "arguments": ""}})
                        if piece.id:
                            call["id"] = piece.id
                        if piece.function and piece.function.name:
                            call["function"]["name"] += piece.function.name
                        if piece.function and piece.function.arguments:
                            call["function"]["arguments"] += piece.function.arguments
                    if choice.finish_reason:
                        finish = choice.finish_reason
                break
            except (APIConnectionError, APITimeoutError) as e:
                err = e
            except APIStatusError as e:
                if e.status_code not in (408, 429, 500, 502, 503, 504):
                    raise
                err = e
            if attempt == 3:
                raise err
            time.sleep(2 ** attempt * 2)
        self._record(usage)
        message = {"role": "assistant", "content": content}
        if calls:
            for i, call in enumerate(calls.values()):
                call["id"] = call["id"] or f"call_{i}"
            message["tool_calls"] = list(calls.values())
            finish = "tool_calls"
        return message, finish

    def complete(self, messages, max_tokens=None) -> str:
        """One non-streaming call that returns plain text (used for summaries and RLM sub-calls)."""
        self._check_budget()
        kwargs = dict(model=self.model, messages=messages, extra_body=self._extra())
        if max_tokens:
            kwargs["max_tokens"] = max_tokens
        response = self.client.chat.completions.create(**kwargs)
        self._record(response.usage)
        return response.choices[0].message.content or ""
