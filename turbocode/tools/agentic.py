"""Tools that use the model or the user: todo list, sub-agents, RLM queries, asking the user."""

from ..rlm import rlm_answer
from .base import Tool, ToolError


class TodoWrite(Tool):
    name = "todo_write"
    read_only = True
    description = ("Create or update the task checklist. Send the full list every time. Use it for any task "
                   "with 3+ steps; keep exactly one item in_progress; mark items done as soon as they are.")
    parameters = {"type": "object", "properties": {"todos": {"type": "array", "items": {
        "type": "object", "properties": {
            "content": {"type": "string"},
            "status": {"type": "string", "enum": ["pending", "in_progress", "done"]}},
        "required": ["content", "status"]}}}, "required": ["todos"]}

    def preview(self, args):
        return f"{sum(t['status'] == 'done' for t in args['todos'])}/{len(args['todos'])} done"

    def run(self, args, ctx):
        ctx.todos[:] = args["todos"]
        marks = {"pending": "☐", "in_progress": "◐", "done": "☑"}
        text = "\n".join(f"{marks.get(t['status'], '?')} {t['content']}" for t in ctx.todos)
        ctx.ui.todos(ctx.todos)
        return text


class Task(Tool):
    name = "task"
    description = ("Delegate a self-contained subtask to a fresh sub-agent with the same tools (except task). "
                   "Good for broad searches or independent work that would clutter your context. "
                   "The sub-agent cannot see this conversation: give complete instructions. Returns its final report.")
    parameters = {"type": "object", "properties": {
        "description": {"type": "string", "description": "3-5 word summary"},
        "prompt": {"type": "string", "description": "Complete instructions for the sub-agent"},
    }, "required": ["description", "prompt"]}

    def run(self, args, ctx):
        return ctx.spawn_agent(args["prompt"]) or "(sub-agent returned no text)"


class RLMQuery(Tool):
    name = "rlm_query"
    description = (
        "Answer a question about a LARGE text without loading it into your context (recursive language model). "
        "source is a file path, or the id of a truncated tool output such as 'out1'. A helper model explores the "
        "text with Python and sub-queries and returns just the answer. Use it for big logs, data files, or long outputs."
    )
    parameters = {"type": "object", "properties": {
        "source": {"type": "string", "description": "File path or saved output id (e.g. 'out1')"},
        "question": {"type": "string"},
    }, "required": ["source", "question"]}

    def run(self, args, ctx):
        source = args["source"]
        if source in ctx.outputs:
            text = ctx.outputs[source]
        elif ctx.executor.exists(source):
            text = ctx.executor.read_bytes(source).decode(errors="replace")
        else:
            raise ToolError(f"'{source}' is neither a saved output id ({', '.join(ctx.outputs) or 'none'}) nor a file")
        return rlm_answer(ctx.llm, text, args["question"])


class AskUser(Tool):
    name = "ask_user"
    read_only = True
    description = "Ask the user a question when a decision is genuinely theirs. Not available in non-interactive runs."
    parameters = {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]}

    def run(self, args, ctx):
        if not ctx.interactive:
            return "No user is available (non-interactive run). Make the most reasonable assumption and continue."
        return ctx.ui.ask(args["question"])
