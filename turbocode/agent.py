"""The agent loop: model -> tool calls -> results -> model, with permissions, compaction and sub-agents."""

import json
from concurrent.futures import ThreadPoolExecutor

from .llm import LLM, BudgetExceeded
from .prompts import COMPACT_PROMPT, PLAN_PROMPT
from .tools import ToolContext, ToolError, default_tools

COMPACT_AT_TOKENS = 110_000   # compact when the last prompt was bigger than this
KEEP_RECENT = 8               # messages kept word-for-word when compacting


class Agent:
    def __init__(self, llm: LLM, executor, ui, system_prompt: str, interactive=True,
                 auto_approve=False, max_steps=150, tools=None, depth=0):
        self.llm, self.executor, self.ui = llm, executor, ui
        self.interactive, self.auto_approve = interactive, auto_approve
        self.max_steps, self.depth = max_steps, depth
        self.tools = tools if tools is not None else default_tools(include_task=depth == 0)
        if not interactive:
            self.tools.pop("ask_user", None)
        self.system_prompt = system_prompt
        self.messages = [{"role": "system", "content": system_prompt}]
        self.always_allow: set[str] = set()
        self.ctx = ToolContext(executor=executor, llm=llm, ui=ui, interactive=interactive,
                               spawn_agent=self._spawn)

    # ---- public -------------------------------------------------------------
    def run(self, text: str, plan: bool = False) -> str:
        """Run one user request to completion. Returns the final assistant text."""
        tools = {n: t for n, t in self.tools.items() if t.read_only} if plan else self.tools
        self.messages.append({"role": "user", "content": (PLAN_PROMPT + text) if plan else text})
        try:
            return self._loop(tools)
        except BudgetExceeded as e:
            self.ui.error(str(e))
            return f"Stopped: {e}"

    def compact(self):
        """Summarise older history; keep the system prompt and the most recent messages verbatim."""
        split = len(self.messages) - KEEP_RECENT
        while split > 1 and self.messages[split]["role"] != "assistant":
            split -= 1
        if split <= 1:
            split = len(self.messages)          # nothing safe to keep: summarise everything
        old, recent = self.messages[1:split], self.messages[split:]
        if not old:
            return
        transcript = "\n".join(_render(m) for m in old)
        summary = self.llm.complete([{"role": "system", "content": COMPACT_PROMPT},
                                     {"role": "user", "content": transcript[-400_000:]}])
        first_request = next((m["content"] for m in old if m["role"] == "user"), "")
        note = f"[Earlier conversation was compacted]\nOriginal request:\n{first_request[:6000]}\n\nSummary:\n{summary}"
        self.messages = [self.messages[0], {"role": "user", "content": note}] + recent
        self.ui.info("conversation compacted")

    # ---- internals ----------------------------------------------------------
    def _loop(self, tools) -> str:
        specs = [t.spec() for t in tools.values()]
        for step in range(self.max_steps):
            if self.llm.last_prompt_tokens > COMPACT_AT_TOKENS:
                self.compact()
                self.llm.last_prompt_tokens = 0
            view = self.ui.stream_view(quiet=self.depth > 0)
            try:
                message, _ = self.llm.stream(self.messages, specs, on_text=view.text, on_reasoning=view.reasoning)
            finally:
                view.close()
            self.messages.append(message)
            calls = message.get("tool_calls")
            if not calls:
                if not message["content"].strip() and step < self.max_steps - 1:
                    self.messages.append({"role": "user", "content": "Continue. If the task is complete, say so and summarise."})
                    continue
                return message["content"]
            for call, result in zip(calls, self._execute(calls, tools)):
                self.messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})
        self.ui.error(f"stopped after {self.max_steps} steps")
        return "Stopped: step limit reached."

    def _execute(self, calls, tools) -> list[str]:
        """Run tool calls. Consecutive read-only calls run in parallel; others run one by one with approval."""
        results: list[str | None] = [None] * len(calls)
        parsed = []
        for call in calls:
            name = call["function"]["name"]
            try:
                args = json.loads(call["function"]["arguments"] or "{}")
                if not isinstance(args, dict):
                    raise ValueError("arguments must be a JSON object")
            except ValueError as e:
                args = None
                err = f"Error: invalid JSON arguments for {name}: {e}. Send valid JSON."
            parsed.append((name, args, None if args is not None else err))

        def run_one(i):
            name, args, err = parsed[i]
            if err:
                return err
            tool = tools.get(name)
            if tool is None:
                return f"Error: unknown tool '{name}'. Available: {', '.join(tools)}"
            self.ui.tool_call(name, tool.preview(args), quiet=self.depth > 0)
            try:
                out = tool.run(args, self.ctx)
            except ToolError as e:
                out = f"Error: {e}"
            except BudgetExceeded:
                raise
            except Exception as e:  # any crash becomes a message the model can react to
                out = f"Error: {type(e).__name__}: {e}"
            self.ui.tool_result(name, out, quiet=self.depth > 0)
            return out

        i = 0
        while i < len(calls):
            name, args, err = parsed[i]
            tool = tools.get(name)
            if tool is not None and tool.read_only and not err:
                j = i
                while j < len(calls) and tools.get(parsed[j][0]) is not None and tools[parsed[j][0]].read_only and not parsed[j][2]:
                    j += 1
                with ThreadPoolExecutor(max_workers=8) as pool:
                    for k, out in zip(range(i, j), pool.map(run_one, range(i, j))):
                        results[k] = out
                i = j
                continue
            if tool is not None and not err and not self._approved(name, tool, args):
                results[i] = "The user denied this action. Do not retry it; ask or choose another approach."
            else:
                results[i] = run_one(i)
            i += 1
        return results

    def _approved(self, name, tool, args) -> bool:
        if self.auto_approve or tool.read_only or name in self.always_allow:
            return True
        answer = self.ui.approve(name, args)
        if answer == "always":
            self.always_allow.add(name)
        return answer in ("yes", "always")

    def _spawn(self, prompt: str) -> str:
        self.ui.info("sub-agent started")
        sub = Agent(self.llm, self.executor, self.ui, self.system_prompt, interactive=False,
                    auto_approve=True, max_steps=60, depth=self.depth + 1)
        result = sub.run(prompt)
        self.ui.info("sub-agent finished")
        return result


def _render(m: dict) -> str:
    text = m.get("content") or ""
    if m["role"] == "tool":
        text = text[:1500]
    parts = [f"[{m['role']}] {text[:4000]}"]
    for call in m.get("tool_calls") or []:
        parts.append(f"  -> {call['function']['name']}({call['function']['arguments'][:500]})")
    return "\n".join(parts)
