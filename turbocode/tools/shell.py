"""Shell tools: bash (persistent cwd/env, timeouts, background jobs), plus search helpers built on it."""

import shlex

from .base import Tool, ToolError, truncate


class Bash(Tool):
    name = "bash"
    description = (
        "Run a bash command. The working directory and exported variables persist between calls. "
        "Use non-interactive commands only (no vim/less/top; pass -y to installers). "
        "timeout is in seconds (default 120, max 1800). For servers or long jobs set run_in_background=true, "
        "then poll with bash_output."
    )
    parameters = {"type": "object", "properties": {
        "command": {"type": "string"},
        "timeout": {"type": "integer", "description": "Seconds before the command is killed (default 120)"},
        "run_in_background": {"type": "boolean"},
    }, "required": ["command"]}

    def run(self, args, ctx):
        if args.get("run_in_background"):
            bg_id, pid = ctx.executor.start_background(args["command"])
            return f"Started in background as {bg_id} (pid {pid}). Use bash_output(id='{bg_id}') to read its output."
        timeout = min(int(args.get("timeout") or 120), 1800)
        out, code, timed_out = ctx.executor.shell(args["command"], timeout=timeout)
        out = truncate(out.rstrip(), ctx)
        if timed_out:
            return f"{out}\n[killed: timed out after {timeout}s. Use a larger timeout or run_in_background=true]"
        return f"{out}\n[exit code {code}]" if code else (out or "[no output, exit code 0]")


class BashOutput(Tool):
    name = "bash_output"
    read_only = True
    description = "Read new output from a background command started with bash(run_in_background=true)."
    parameters = {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}

    def run(self, args, ctx):
        if args["id"] not in getattr(ctx.executor, "_bg", {}):
            raise ToolError(f"no background job {args['id']}")
        return truncate(ctx.executor.background_output(args["id"]), ctx)


class KillShell(Tool):
    name = "kill_shell"
    description = "Stop a background command."
    parameters = {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}

    def run(self, args, ctx):
        if args["id"] not in getattr(ctx.executor, "_bg", {}):
            raise ToolError(f"no background job {args['id']}")
        return ctx.executor.kill_background(args["id"])


IGNORE = "-not -path '*/.git/*' -not -path '*/node_modules/*' -not -path '*/__pycache__/*' -not -path '*/.venv/*'"


class Grep(Tool):
    name = "grep"
    read_only = True
    description = ("Search file contents with a regular expression (ripgrep if available, else grep -E). "
                   "Returns file:line:text, at most 200 lines. Optionally restrict with glob, e.g. '*.py'.")
    parameters = {"type": "object", "properties": {
        "pattern": {"type": "string"},
        "path": {"type": "string", "description": "File or directory (default: working directory)"},
        "glob": {"type": "string", "description": "Only search files matching this name pattern"},
        "ignore_case": {"type": "boolean"},
    }, "required": ["pattern"]}

    def run(self, args, ctx):
        pat, path = shlex.quote(args["pattern"]), shlex.quote(args.get("path") or ".")
        i = "-i" if args.get("ignore_case") else ""
        rg_glob = f"-g {shlex.quote(args['glob'])}" if args.get("glob") else ""
        gr_glob = f"--include={shlex.quote(args['glob'])}" if args.get("glob") else ""
        cmd = (f"if command -v rg >/dev/null 2>&1; then rg -n --no-heading --max-columns 400 {i} {rg_glob} -e {pat} {path}; "
               f"else grep -rnE {i} {gr_glob} --exclude-dir=.git --exclude-dir=node_modules -e {pat} {path}; fi 2>/dev/null | head -n 200")
        out, _, _ = ctx.executor.shell(cmd, timeout=60)
        return truncate(out.strip() or "No matches", ctx)


class FindFiles(Tool):
    name = "find_files"
    read_only = True
    description = "Find files by name pattern (shell glob like '*.py' or 'test_*'), skipping .git/node_modules. Max 300 results."
    parameters = {"type": "object", "properties": {
        "pattern": {"type": "string"}, "path": {"type": "string", "description": "Directory (default: working directory)"},
    }, "required": ["pattern"]}

    def run(self, args, ctx):
        path = shlex.quote(args.get("path") or ".")
        out, _, _ = ctx.executor.shell(
            f"find {path} {IGNORE} -name {shlex.quote(args['pattern'])} 2>/dev/null | head -n 300", timeout=60)
        return out.strip() or "No files found"


class ListDir(Tool):
    name = "ls"
    read_only = True
    description = "List a directory (like ls -la). Use depth>1 for a tree view (max 300 entries)."
    parameters = {"type": "object", "properties": {
        "path": {"type": "string"}, "depth": {"type": "integer"}}, "required": []}

    def run(self, args, ctx):
        path = shlex.quote(args.get("path") or ".")
        depth = int(args.get("depth") or 1)
        if depth <= 1:
            out, _, _ = ctx.executor.shell(f"ls -la {path}", timeout=30)
        else:
            out, _, _ = ctx.executor.shell(f"find {path} -maxdepth {depth} {IGNORE} 2>/dev/null | sort | head -n 300", timeout=30)
        return truncate(out.strip(), ctx)
