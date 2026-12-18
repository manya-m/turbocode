"""Tool base class and the context every tool receives."""

from dataclasses import dataclass, field
from typing import Any, Callable

MAX_OUTPUT = 30_000  # characters of tool output sent to the model before truncating


@dataclass
class ToolContext:
    executor: Any                      # Executor
    llm: Any                           # LLM
    ui: Any                            # UI (or a quiet stand-in)
    interactive: bool = True
    outputs: dict = field(default_factory=dict)    # big outputs kept for rlm_query: id -> text
    undo: list = field(default_factory=list)       # (path, previous bytes or None)
    todos: list = field(default_factory=list)
    spawn_agent: Callable | None = None            # set by Agent: runs a sub-agent, returns text


class ToolError(Exception):
    """Raised by a tool to send a clean error message back to the model."""


class Tool:
    name = ""
    description = ""
    parameters: dict = {"type": "object", "properties": {}}
    read_only = False

    def run(self, args: dict, ctx: ToolContext) -> str:
        raise NotImplementedError

    def preview(self, args: dict) -> str:
        """One-line summary of a call, for the terminal."""
        first = next(iter(args.values()), "") if args else ""
        text = str(first).replace("\n", " ")
        return text[:100] + ("…" if len(text) > 100 else "")

    def spec(self) -> dict:
        return {"type": "function",
                "function": {"name": self.name, "description": self.description, "parameters": self.parameters}}


def truncate(text: str, ctx: ToolContext, limit: int = MAX_OUTPUT) -> str:
    """Keep the head and tail of long output; store the full text so rlm_query can analyse it."""
    if len(text) <= limit:
        return text
    key = f"out{len(ctx.outputs) + 1}"
    ctx.outputs[key] = text
    head, tail = text[: limit * 2 // 3], text[-limit // 3:]
    return (f"{head}\n\n[... {len(text) - len(head) - len(tail)} characters omitted. Full output saved as "
            f"'{key}': use rlm_query(source='{key}') to analyse all of it ...]\n\n{tail}")
