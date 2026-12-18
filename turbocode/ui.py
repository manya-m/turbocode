"""Terminal UI. RichUI for people; PlainUI for logs, pipes and benchmarks."""

import difflib
import sys

from rich.console import Console, Group
from rich.live import Live
from rich.markdown import Markdown
from rich.panel import Panel
from rich.spinner import Spinner
from rich.text import Text

ACCENT = "#7aa2f7"


class _NullView:
    def text(self, t): pass
    def reasoning(self, t): pass
    def close(self): pass


class _LiveView:
    """Spinner while waiting, then live-rendered markdown as tokens stream in."""

    def __init__(self, console: Console):
        self.console, self.buf, self.thinking = console, "", 0
        self.live = Live(Spinner("dots", Text(" thinking…", style="dim")), console=console,
                         refresh_per_second=12, transient=False, vertical_overflow="visible")
        self.live.start()

    def text(self, t):
        self.buf += t
        self.live.update(Markdown(self.buf))

    def reasoning(self, t):
        self.thinking += len(t)
        if not self.buf:
            self.live.update(Spinner("dots", Text(f" thinking… ({self.thinking} chars)", style="dim")))

    def close(self):
        self.live.update(Markdown(self.buf) if self.buf.strip() else Text(""))
        self.live.stop()


class RichUI:
    def __init__(self):
        self.console = Console(highlight=False)

    def banner(self, model: str, cwd: str, n_tools: int):
        body = Text.assemble(("turbocode", f"bold {ACCENT}"), ("  ·  terminal coding agent\n", "dim"),
                             ("model ", "dim"), (model, "bold"), ("   tools ", "dim"), (str(n_tools), "bold"),
                             ("\n", ""), ("cwd   ", "dim"), (cwd, ""),
                             ("\n\n/help for commands · /plan <task> to plan first · Ctrl+D to quit", "dim"))
        self.console.print(Panel(body, border_style=ACCENT, padding=(0, 1)))

    def stream_view(self, quiet=False):
        return _NullView() if quiet else _LiveView(self.console)

    def tool_call(self, name, preview, quiet=False):
        prefix = "  ↳ " if quiet else ""
        self.console.print(Text.assemble((f"{prefix}⏺ ", ACCENT), (name, "bold"), (f"({preview})", "dim")))

    def tool_result(self, name, out, quiet=False):
        if quiet or name in ("todo_write",):
            return
        lines = out.strip().splitlines() or [""]
        style = "red" if out.startswith("Error") else "dim"
        first = lines[0][:150]
        more = f"  (+{len(lines) - 1} lines)" if len(lines) > 1 else ""
        self.console.print(Text(f"  ⎿  {first}{more}", style=style))

    def diff(self, path, old, new):
        lines = list(difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=1))[2:]
        if not lines:
            return
        out = Text()
        for line in lines[:60]:
            style = "green" if line.startswith("+") else "red" if line.startswith("-") else "cyan" if line.startswith("@@") else "dim"
            out.append(f"    {line}\n", style=style)
        if len(lines) > 60:
            out.append(f"    … {len(lines) - 60} more diff lines\n", style="dim")
        self.console.print(out, end="")

    def todos(self, todos):
        marks = {"pending": ("☐", "dim"), "in_progress": ("◐", f"bold {ACCENT}"), "done": ("☑", "green")}
        out = Text("  Todos\n", style="bold")
        for t in todos:
            mark, style = marks.get(t["status"], ("?", ""))
            out.append(f"  {mark} {t['content']}\n", style=style + (" strike" if t["status"] == "done" else ""))
        self.console.print(out, end="")

    def approve(self, name, args) -> str:
        detail = args.get("command") or args.get("path") or str(args)[:300]
        self.console.print(Panel(Text.assemble((name, "bold yellow"), "  ", (str(detail)[:1500], "")),
                                 title="permission", border_style="yellow", padding=(0, 1)))
        answer = self.console.input("[yellow]Allow? [y]es / [n]o / [a]lways for this tool: [/]").strip().lower()
        return {"y": "yes", "yes": "yes", "a": "always", "always": "always"}.get(answer, "no")

    def ask(self, question) -> str:
        self.console.print(Text(f"? {question}", style="bold yellow"))
        return self.console.input("[yellow]› [/]")

    def info(self, msg):
        self.console.print(Text(f"  · {msg}", style="dim"))

    def error(self, msg):
        self.console.print(Text(f"  ✗ {msg}", style="bold red"))

    def footer(self, usage_summary, ctx_tokens):
        self.console.print(Text(f"  {usage_summary} · context {ctx_tokens / 1000:.1f}k tokens", style="dim"))

    def prompt(self) -> str:
        return self.console.input(f"\n[bold {ACCENT}]❯[/] ")


class PlainUI(RichUI):
    """No live rendering or colours: for -p runs, pipes and benchmark logs."""

    def __init__(self, stream=None, show_text=True):
        self.console = Console(file=stream or sys.stderr, highlight=False, no_color=True, width=200,
                               force_terminal=False)
        self.show_text = show_text

    def stream_view(self, quiet=False):
        return _NullView()

    def diff(self, path, old, new):
        pass

    def approve(self, name, args):
        return "yes"
