"""File tools: read, write, edit, multi-edit."""

from .base import Tool, ToolError, truncate


def _read_text(ctx, path):
    if not ctx.executor.exists(path):
        raise ToolError(f"{path} does not exist")
    data = ctx.executor.read_bytes(path)
    if b"\x00" in data[:8000]:
        raise ToolError(f"{path} looks like a binary file ({len(data)} bytes); inspect it with bash (xxd, file, etc.)")
    return data.decode(errors="replace")


def _write_text(ctx, path, new):
    old = ctx.executor.read_bytes(path) if ctx.executor.exists(path) else None
    ctx.undo.append((ctx.executor.resolve(path), old))
    ctx.executor.write_bytes(path, new.encode())
    ctx.ui.diff(path, (old or b"").decode(errors="replace"), new)


class ReadFile(Tool):
    name = "read_file"
    read_only = True
    description = ("Read a text file. Returns numbered lines. For big files pass offset/limit "
                   "(1-based line number and line count) to read a slice.")
    parameters = {"type": "object", "properties": {
        "path": {"type": "string", "description": "File path (absolute or relative to the working directory)"},
        "offset": {"type": "integer", "description": "First line to read (1-based)"},
        "limit": {"type": "integer", "description": "Number of lines to read (default 2000)"},
    }, "required": ["path"]}

    def run(self, args, ctx):
        lines = _read_text(ctx, args["path"]).splitlines()
        start = max(int(args.get("offset") or 1), 1)
        count = int(args.get("limit") or 2000)
        chunk = lines[start - 1: start - 1 + count]
        body = "\n".join(f"{i:6}\t{line[:2000]}" for i, line in enumerate(chunk, start))
        if start - 1 + count < len(lines):
            body += f"\n[... file has {len(lines)} lines; read more with offset={start + count}]"
        return truncate(body or "(empty file)", ctx)


class WriteFile(Tool):
    name = "write_file"
    description = "Create or overwrite a file with the given content. Parent folders are created."
    parameters = {"type": "object", "properties": {
        "path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}

    def run(self, args, ctx):
        _write_text(ctx, args["path"], args["content"])
        return f"Wrote {args['path']} ({len(args['content'].splitlines())} lines)"


def _apply_edit(text, old, new, replace_all, path):
    count = text.count(old)
    if not old:
        raise ToolError("old_string is empty; use write_file to create a file")
    if count == 0:
        stripped = [l.strip() for l in old.strip().splitlines() if l.strip()]
        hint = ""
        if stripped:
            hits = [i + 1 for i, l in enumerate(text.splitlines()) if stripped[0] in l]
            if hits:
                hint = f" The first line of old_string appears near line(s) {hits[:5]}; whitespace may differ."
        raise ToolError(f"old_string not found in {path}.{hint} Re-read the file and copy the text exactly.")
    if count > 1 and not replace_all:
        raise ToolError(f"old_string appears {count} times in {path}. Add surrounding lines to make it unique, "
                        "or set replace_all=true.")
    return text.replace(old, new) if replace_all else text.replace(old, new, 1)


class EditFile(Tool):
    name = "edit_file"
    description = ("Replace an exact string in a file. old_string must match exactly once "
                   "(including whitespace) unless replace_all is true.")
    parameters = {"type": "object", "properties": {
        "path": {"type": "string"},
        "old_string": {"type": "string", "description": "Exact text to replace"},
        "new_string": {"type": "string", "description": "Replacement text"},
        "replace_all": {"type": "boolean", "description": "Replace every occurrence"},
    }, "required": ["path", "old_string", "new_string"]}

    def run(self, args, ctx):
        text = _read_text(ctx, args["path"])
        new = _apply_edit(text, args["old_string"], args["new_string"], args.get("replace_all"), args["path"])
        _write_text(ctx, args["path"], new)
        return f"Edited {args['path']}"


class MultiEdit(Tool):
    name = "multi_edit"
    description = ("Apply several exact-string edits to one file in order. All succeed or none are applied. "
                   "Each edit: {old_string, new_string, replace_all?}.")
    parameters = {"type": "object", "properties": {
        "path": {"type": "string"},
        "edits": {"type": "array", "items": {"type": "object", "properties": {
            "old_string": {"type": "string"}, "new_string": {"type": "string"},
            "replace_all": {"type": "boolean"}}, "required": ["old_string", "new_string"]}},
    }, "required": ["path", "edits"]}

    def run(self, args, ctx):
        text = _read_text(ctx, args["path"])
        for i, e in enumerate(args["edits"], 1):
            try:
                text = _apply_edit(text, e["old_string"], e["new_string"], e.get("replace_all"), args["path"])
            except ToolError as err:
                raise ToolError(f"edit {i} failed, nothing was written: {err}")
        _write_text(ctx, args["path"], text)
        return f"Applied {len(args['edits'])} edits to {args['path']}"
