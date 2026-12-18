"""Command-line entry point: interactive REPL, or one-shot with -p."""

import argparse
import json
import os
import sys
import time
from pathlib import Path

from . import __version__
from .agent import Agent
from .executor import LocalExecutor
from .llm import DEFAULT_MODEL, LLM
from .prompts import build_system_prompt, load_project_notes

HOME = Path(os.environ.get("TURBOCODE_HOME", Path.home() / ".turbocode"))

HELP = """Commands
  /plan <task>   investigate read-only, propose a plan, then ask to execute it
  /compact       summarise older history to free up context
  /clear         start a fresh conversation
  /cost          tokens and money spent this session
  /model [name]  show or switch the model
  /undo          revert the last file change made by turbocode
  /tools         list available tools
  /resume        load the last saved session for this directory
  /exit          quit (or Ctrl+D)"""


def parse_args(argv=None):
    p = argparse.ArgumentParser(prog="turbocode", description="A terminal coding agent.")
    p.add_argument("prompt", nargs="*", help="run this prompt (interactive session continues unless -p)")
    p.add_argument("-p", "--print", dest="headless", action="store_true",
                   help="non-interactive: run the prompt to completion, print the answer, exit")
    p.add_argument("-y", "--yes", action="store_true", help="approve every tool call without asking")
    p.add_argument("-m", "--model", default=DEFAULT_MODEL)
    p.add_argument("--max-cost", type=float, default=None, help="stop when this many USD have been spent")
    p.add_argument("--max-steps", type=int, default=150)
    p.add_argument("--reasoning", choices=["low", "medium", "high"], help="reasoning effort (fewer thinking tokens = cheaper)")
    p.add_argument("--plan", action="store_true", help="plan mode for the initial prompt")
    p.add_argument("--resume", action="store_true", help="continue the last session in this directory")
    p.add_argument("--stats", help="write usage stats JSON to this file when done (headless)")
    p.add_argument("--transcript", help="write the full message history JSON to this file when done")
    p.add_argument("-C", "--cwd", default=None, help="working directory")
    p.add_argument("--version", action="version", version=f"turbocode {__version__}")
    return p.parse_args(argv)


def session_file(cwd: str) -> Path:
    return HOME / "sessions" / (cwd.strip("/").replace("/", "_") or "root") / "latest.json"


def save_session(agent: Agent, cwd: str):
    path = session_file(cwd)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"saved": time.time(), "messages": agent.messages}))


def undo(agent: Agent, ui):
    if not agent.ctx.undo:
        ui.info("nothing to undo")
        return
    path, previous = agent.ctx.undo.pop()
    if previous is None:
        agent.executor.remove(path)
        ui.info(f"removed {path} (it was newly created)")
    else:
        agent.executor.write_bytes(path, previous)
        ui.info(f"restored {path}")


def main(argv=None):
    args = parse_args(argv)
    if not os.environ.get("OPENROUTER_API_KEY"):
        sys.exit("turbocode: set OPENROUTER_API_KEY (get one at https://openrouter.ai/keys)")
    executor = LocalExecutor(args.cwd)
    prompt = " ".join(args.prompt).strip()
    if args.headless and not prompt and not sys.stdin.isatty():
        prompt = sys.stdin.read().strip()
    interactive = not args.headless

    if interactive:
        from .ui import RichUI
        ui = RichUI()
    else:
        from .ui import PlainUI
        ui = PlainUI()

    llm = LLM(model=args.model, max_cost=args.max_cost)
    if args.reasoning:
        llm.reasoning = args.reasoning
    system = build_system_prompt(executor, interactive, load_project_notes(executor))
    agent = Agent(llm, executor, ui, system, interactive=interactive,
                  auto_approve=args.yes or not interactive, max_steps=args.max_steps)

    if args.headless:
        if not prompt:
            sys.exit("turbocode: -p needs a prompt (argument or stdin)")
        answer = agent.run(prompt, plan=args.plan)
        print(answer)
        _write_outputs(args, agent, llm)
        return

    import readline  # noqa: F401  (line editing and history for input())
    history = HOME / "history"
    history.parent.mkdir(parents=True, exist_ok=True)
    try:
        readline.read_history_file(history)
    except OSError:
        pass

    ui.banner(llm.model, executor.cwd, len(agent.tools))
    if args.resume:
        _resume(agent, executor, ui)
    pending = prompt
    while True:
        if pending:
            user_input, pending = pending, ""
        else:
            try:
                user_input = ui.prompt().strip()
            except (EOFError, KeyboardInterrupt):
                ui.console.print()
                break
        if not user_input:
            continue
        try:
            if user_input.startswith("/"):
                if _command(user_input, agent, llm, executor, ui) == "exit":
                    break
                continue
            agent.run(user_input, plan=args.plan)
            args.plan = False
        except KeyboardInterrupt:
            ui.error("interrupted")
            # keep history valid: drop a dangling assistant tool-call turn without results
            while agent.messages and agent.messages[-1]["role"] == "assistant" and agent.messages[-1].get("tool_calls"):
                agent.messages.pop()
        ui.footer(llm.usage.summary(), llm.last_prompt_tokens)
        save_session(agent, executor.cwd)
        readline.write_history_file(history)
    _write_outputs(args, agent, llm)


def _command(line, agent, llm, executor, ui):
    cmd, _, rest = line.partition(" ")
    if cmd in ("/exit", "/quit"):
        return "exit"
    if cmd == "/help":
        ui.console.print(HELP, markup=False)
    elif cmd == "/plan":
        if not rest.strip():
            ui.info("usage: /plan <task>")
            return
        agent.run(rest, plan=True)
        if ui.console.input("\n[yellow]Execute this plan? [y/n] [/]").strip().lower().startswith("y"):
            agent.run("The plan is approved. Carry it out now, then verify.")
    elif cmd == "/compact":
        agent.compact()
    elif cmd == "/clear":
        agent.messages = agent.messages[:1]
        ui.info("conversation cleared")
    elif cmd == "/cost":
        ui.info(llm.usage.summary())
    elif cmd == "/model":
        if rest.strip():
            llm.model = rest.strip()
        ui.info(f"model: {llm.model}")
    elif cmd == "/undo":
        undo(agent, ui)
    elif cmd == "/tools":
        from rich.text import Text
        for t in agent.tools.values():
            ui.console.print(Text.assemble(("  " + t.name.ljust(12), "bold"),
                                           ("  asks " if not t.read_only else "       ", "yellow"),
                                           (t.description.split(". ")[0].rstrip("."), "dim")))
    elif cmd == "/resume":
        _resume(agent, executor, ui)
    else:
        ui.info(f"unknown command {cmd}; try /help")


def _resume(agent, executor, ui):
    path = session_file(executor.cwd)
    if not path.exists():
        ui.info("no saved session for this directory")
        return
    saved = json.loads(path.read_text())["messages"]
    agent.messages = [agent.messages[0]] + saved[1:]
    ui.info(f"resumed {len(saved) - 1} messages")


def _write_outputs(args, agent, llm):
    if args.stats:
        u = llm.usage
        Path(args.stats).write_text(json.dumps({
            "prompt_tokens": u.prompt_tokens, "completion_tokens": u.completion_tokens,
            "cached_tokens": u.cached_tokens, "cost": u.cost, "calls": u.calls}))
    if args.transcript:
        Path(args.transcript).write_text(json.dumps(agent.messages, indent=1))
