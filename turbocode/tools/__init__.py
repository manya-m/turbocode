"""Tool registry."""

import os

from .agentic import AskUser, RLMQuery, Task, TodoWrite
from .base import Tool, ToolContext, ToolError
from .files import EditFile, MultiEdit, ReadFile, WriteFile
from .shell import Bash, BashOutput, FindFiles, Grep, KillShell, ListDir
from .web import WebFetch, WebSearch


def default_tools(include_task: bool = True) -> dict[str, Tool]:
    tools = [Bash(), BashOutput(), KillShell(), ReadFile(), WriteFile(), EditFile(), MultiEdit(),
             Grep(), FindFiles(), ListDir(), TodoWrite(), RLMQuery(), AskUser()]
    if include_task:
        tools.append(Task())
    if os.environ.get("FIRECRAWL_API_KEY"):
        tools += [WebSearch(), WebFetch()]
    return {t.name: t for t in tools}


__all__ = ["Tool", "ToolContext", "ToolError", "default_tools"]
