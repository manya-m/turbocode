import json
import os
import platform
import re
import subprocess
import urllib.request
from openai import OpenAI

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=os.environ["OPENROUTER_API_KEY"],
)
MODEL = "z-ai/glm-5.3:free"
FIRECRAWL_API_KEY = os.environ["FIRECRAWL_API_KEY"]
COMPACT_AT = 200_000  # characters of history (~50k tokens) before we summarise it


def call_model(messages, tools, echo=True):
    """Stream one model response. Prints text as it arrives; rebuilds tool calls from the pieces."""
    stream = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=[t.to_openai() for t in tools.values()],
        stream=True,
    )
    content = ""
    calls = {}
    finish_reason = None
    for chunk in stream:
        if not chunk.choices:
            continue
        choice = chunk.choices[0]
        if choice.delta.content:
            content += choice.delta.content
            if echo:
                print(choice.delta.content, end="", flush=True)
        for piece in choice.delta.tool_calls or []:
            call = calls.setdefault(piece.index, {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
            if piece.id:
                call["id"] = piece.id
            if piece.function and piece.function.name:
                call["function"]["name"] += piece.function.name
            if piece.function and piece.function.arguments:
                call["function"]["arguments"] += piece.function.arguments
        if choice.finish_reason:
            finish_reason = choice.finish_reason
    if echo and content:
        print()
    message = {"role": "assistant", "content": content}
    if calls:
        message["tool_calls"] = list(calls.values())
    return message, finish_reason


class Tool:
    name = ""
    description = ""
    parameters = {}
    is_read_only = False

    def execute(self, args: dict) -> str:
        raise NotImplementedError

    def to_openai(self):
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class ReadFileTool(Tool):
    name = "read_file"
    description = "Read a file from disk and return its contents."
    parameters = {
        "type": "object",
        "properties": {"path": {"type": "string", "description": "Path to the file"}},
        "required": ["path"],
    }
    is_read_only = True

    def execute(self, args: dict) -> str:
        with open(args["path"]) as f:
            return f.read()


class WriteFileTool(Tool):
    name = "write_file"
    description = "Write content to a file, overwriting it if it exists."
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Path to the file"},
            "content": {"type": "string", "description": "Content to write"},
        },
        "required": ["path", "content"],
    }
    is_read_only = False

    def execute(self, args: dict) -> str:
        with open(args["path"], "w") as f:
            f.write(args["content"])
        return f"Wrote {args['path']}"


class EditFileTool(Tool):
    name = "edit_file"
    description = "Replace an exact string in a file with a new string."
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Path to the file"},
            "old_string": {"type": "string", "description": "Exact text to replace"},
            "new_string": {"type": "string", "description": "Text to put in its place"},
        },
        "required": ["path", "old_string", "new_string"],
    }
    is_read_only = False

    def execute(self, args: dict) -> str:
        with open(args["path"]) as f:
            content = f.read()
        if args["old_string"] not in content:
            return f"Error: old_string not found in {args['path']}"
        with open(args["path"], "w") as f:
            f.write(content.replace(args["old_string"], args["new_string"], 1))
        return f"Edited {args['path']}"


class GrepTool(Tool):
    name = "grep"
    description = "Search files under a directory for lines matching a regex."
    parameters = {
        "type": "object",
        "properties": {
            "pattern": {"type": "string", "description": "Regex to search for"},
            "path": {"type": "string", "description": "Directory to search in"},
        },
        "required": ["pattern", "path"],
    }
    is_read_only = True

    def execute(self, args: dict) -> str:
        matches = []
        for root, _, files in os.walk(args["path"]):
            for name in files:
                file_path = os.path.join(root, name)
                with open(file_path, errors="ignore") as f:
                    for i, line in enumerate(f, 1):
                        if re.search(args["pattern"], line):
                            matches.append(f"{file_path}:{i}: {line.rstrip()}")
        return "\n".join(matches) or "No matches"


class BashTool(Tool):
    name = "bash"
    description = "Run a shell command and return its stdout and stderr."
    parameters = {
        "type": "object",
        "properties": {"command": {"type": "string", "description": "Shell command to run"}},
        "required": ["command"],
    }
    is_read_only = False

    def execute(self, args: dict) -> str:
        result = subprocess.run(args["command"], shell=True, capture_output=True, text=True)
        return result.stdout + result.stderr


class TodoWriteTool(Tool):
    name = "todo_write"
    description = "Write the full todo list for the current task. Send every item each time."
    parameters = {
        "type": "object",
        "properties": {
            "todos": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "content": {"type": "string"},
                        "status": {"type": "string", "enum": ["pending", "in_progress", "done"]},
                    },
                    "required": ["content", "status"],
                },
            }
        },
        "required": ["todos"],
    }
    is_read_only = True

    def execute(self, args: dict) -> str:
        self.todos = args["todos"]
        marks = {"pending": "[ ]", "in_progress": "[~]", "done": "[x]"}
        return "\n".join(f"{marks[t['status']]} {t['content']}" for t in self.todos)


class SpawnAgentTool(Tool):
    name = "task"
    description = "Start a fresh sub-agent to do a self-contained task. It returns its final answer."
    parameters = {
        "type": "object",
        "properties": {
            "description": {"type": "string", "description": "Short (3-5 word) summary of the task"},
            "prompt": {"type": "string", "description": "Full instructions for the sub-agent"},
        },
        "required": ["description", "prompt"],
    }
    is_read_only = False

    def execute(self, args: dict) -> str:
        sub_tools = {name: t for name, t in tools.items() if name != "task"}
        sub_messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": args["prompt"]},
        ]
        while True:
            message, finish_reason = call_model(sub_messages, sub_tools, echo=False)
            sub_messages.append(message)
            if finish_reason != "tool_calls":
                return message["content"]
            for call in message["tool_calls"]:
                result = sub_tools[call["function"]["name"]].execute(json.loads(call["function"]["arguments"]))
                sub_messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})


class WebFetchTool(Tool):
    name = "web_fetch"
    description = "Fetch a URL and return its readable text (truncated)."
    parameters = {
        "type": "object",
        "properties": {"url": {"type": "string", "description": "The URL to fetch"}},
        "required": ["url"],
    }
    is_read_only = True

    def execute(self, args: dict) -> str:
        request = urllib.request.Request(
            "https://api.firecrawl.dev/v2/scrape",
            data=json.dumps({"url": args["url"], "formats": ["markdown"]}).encode(),
            headers={"Authorization": f"Bearer {FIRECRAWL_API_KEY}", "Content-Type": "application/json"},
        )
        data = json.loads(urllib.request.urlopen(request).read())
        return data["data"]["markdown"][:5000]


class WebSearchTool(Tool):
    name = "web_search"
    description = "Search the web. Returns titles, URLs and snippets of the top results."
    parameters = {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "The search query"}},
        "required": ["query"],
    }
    is_read_only = True

    def execute(self, args: dict) -> str:
        request = urllib.request.Request(
            "https://api.firecrawl.dev/v2/search",
            data=json.dumps({"query": args["query"], "limit": 5}).encode(),
            headers={"Authorization": f"Bearer {FIRECRAWL_API_KEY}", "Content-Type": "application/json"},
        )
        data = json.loads(urllib.request.urlopen(request).read())
        return "\n\n".join(f"{r['title']}\n{r['url']}\n{r.get('description', '')[:300]}" for r in data["data"]["web"])


tools = {t.name: t for t in [ReadFileTool(), WriteFileTool(), EditFileTool(), GrepTool(), BashTool(), TodoWriteTool(), SpawnAgentTool(), WebFetchTool(), WebSearchTool()]}

cwd = os.getcwd()
system_prompt = "You are turbocode, a terminal coding agent. Be concise. Prefer tools over guessing."
system_prompt += "\nFor any task with more than a couple of steps, plan it with todo_write first and keep it updated."
system_prompt += f"\n\n# Environment\ncwd: {cwd}\nOS: {platform.platform()}\nFiles:\n"
system_prompt += "\n".join(sorted(os.listdir(cwd)))
if os.path.exists("CLAUDE.md"):
    with open("CLAUDE.md") as f:
        system_prompt += f"\n\n# Project instructions\n{f.read()}"

PLAN_PROMPT = (
    "[PLAN MODE] You can only use read-only tools. Investigate as needed, then reply with a "
    "numbered step-by-step plan. Do not make any changes yet.\n\nTask: "
)


def compact(messages):
    """Replace the whole history (except the system prompt) with a model-written summary."""
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": "Summarise this coding-agent conversation so the agent can continue the work. "
             "Keep: what the user asked for, decisions made, files read or changed, and what is left to do."},
            {"role": "user", "content": json.dumps(messages[1:])},
        ],
    )
    messages[1:] = [{"role": "user", "content": "Summary of the conversation so far:\n" + response.choices[0].message.content}]


def run_turn(messages, active_tools):
    """Keep calling the model until it stops asking for tools."""
    while True:
        if len(json.dumps(messages)) > COMPACT_AT:
            print("[compacting conversation]")
            compact(messages)

        message, finish_reason = call_model(messages, active_tools)
        messages.append(message)

        if finish_reason != "tool_calls":
            return

        for call in message["tool_calls"]:
            args = json.loads(call["function"]["arguments"])
            tool = active_tools[call["function"]["name"]]
            if not tool.is_read_only:
                print(f"{tool.name} {args}")
                if input("[y/n] ") != "y":
                    messages.append({"role": "tool", "tool_call_id": call["id"], "content": "user denied"})
                    continue
            result = tool.execute(args)
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})


def main():
    messages = [{"role": "system", "content": system_prompt}]
    read_only_tools = {name: t for name, t in tools.items() if t.is_read_only}
    print("turbocode — /plan <task> to plan first, /compact to shrink history, Ctrl+D to quit")

    while True:
        try:
            user_input = input("\n> ")
        except (EOFError, KeyboardInterrupt):
            print()
            return

        if user_input == "/compact":
            compact(messages)
            print("[conversation compacted]")
            continue

        if user_input.startswith("/plan "):
            messages.append({"role": "user", "content": PLAN_PROMPT + user_input[len("/plan "):]})
            run_turn(messages, read_only_tools)
            if input("\nExecute this plan? [y/n] ") != "y":
                continue
            messages.append({"role": "user", "content": "Plan approved. Carry it out now."})
            run_turn(messages, tools)
            continue

        messages.append({"role": "user", "content": user_input})
        run_turn(messages, tools)


if __name__ == "__main__":
    main()
