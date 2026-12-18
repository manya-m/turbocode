import json
import os

import pytest
from openai import OpenAI

from turbocode.agent import Agent
from turbocode.executor import LocalExecutor
from turbocode.llm import LLM, BudgetExceeded
from turbocode.rlm import rlm_answer
from turbocode.tools import ToolContext, default_tools
from turbocode.ui import PlainUI

from .fake_server import FakeServer, text, tool


@pytest.fixture
def workdir(tmp_path):
    return LocalExecutor(str(tmp_path))


def make_agent(server, executor, **kw):
    llm = LLM(model="fake")
    llm.client = OpenAI(base_url=server.url, api_key="x", max_retries=0)
    return Agent(llm, executor, PlainUI(show_text=False), "system", interactive=False, auto_approve=True, **kw), llm


def test_streamed_tool_calls_are_reassembled_and_run(workdir):
    server = FakeServer([tool("write_file", {"path": "a.txt", "content": "hello"}), text("done!")])
    agent, llm = make_agent(server, workdir)
    assert agent.run("write a file") == "done!"
    assert open(os.path.join(workdir.cwd, "a.txt")).read() == "hello"
    assert llm.usage.calls == 2 and llm.usage.cost == pytest.approx(0.002)
    server.close()


def test_tool_errors_go_back_to_the_model(workdir):
    server = FakeServer([tool("read_file", {"path": "missing.txt"}), text("ok")])
    agent, _ = make_agent(server, workdir)
    agent.run("read it")
    tool_msg = [m for m in agent.messages if m["role"] == "tool"][0]
    assert tool_msg["content"].startswith("Error:") and "does not exist" in tool_msg["content"]
    server.close()


def test_unknown_tool_and_bad_json(workdir):
    server = FakeServer([tool("nope", {}), text("ok")])
    agent, _ = make_agent(server, workdir)
    agent.run("x")
    assert "unknown tool" in [m for m in agent.messages if m["role"] == "tool"][0]["content"]
    server.close()


def test_plan_mode_offers_only_read_only_tools(workdir):
    server = FakeServer([text("1. do it")])
    agent, _ = make_agent(server, workdir)
    agent.run("task", plan=True)
    names = {t["function"]["name"] for t in server.requests[0]["tools"]}
    assert "write_file" not in names and "bash" not in names and "read_file" in names
    server.close()


def test_compaction_keeps_recent_messages(workdir):
    server = FakeServer(["SUMMARY"])
    agent, _ = make_agent(server, workdir)
    agent.messages += [{"role": "user", "content": "first request"}]
    for i in range(6):
        agent.messages += [{"role": "assistant", "content": f"a{i}"}, {"role": "user", "content": f"u{i}"}]
    agent.compact()
    assert "SUMMARY" in agent.messages[1]["content"] and "first request" in agent.messages[1]["content"]
    assert agent.messages[-1]["content"] == "u5" and len(agent.messages) < 14
    server.close()


def test_subagent_runs_and_reports(workdir):
    server = FakeServer([tool("task", {"description": "d", "prompt": "count"}), text("sub says 3"), text("parent done")])
    agent, _ = make_agent(server, workdir)
    assert agent.run("delegate") == "parent done"
    assert "sub says 3" in [m for m in agent.messages if m["role"] == "tool"][0]["content"]
    sub_tools = {t["function"]["name"] for t in server.requests[1]["tools"]}
    assert "task" not in sub_tools
    server.close()


def test_budget_stops_the_agent(workdir):
    server = FakeServer([tool("ls", {}), text("never")])
    agent, llm = make_agent(server, workdir)
    llm.max_cost = 0.0005
    assert agent.run("go").startswith("Stopped")
    server.close()


def test_rlm_runs_code_and_returns_final():
    server = FakeServer(["```python\nprint(context.count('needle'))\n```", "FINAL(3)"])
    llm = LLM(model="fake")
    llm.client = OpenAI(base_url=server.url, api_key="x", max_retries=0)
    assert rlm_answer(llm, "hay needle hay needle needle", "how many needles?") == "3"
    assert "Output:\n3" in server.requests[1]["messages"][-1]["content"]
    server.close()


def test_shell_persists_cwd_and_env(workdir):
    workdir.shell("mkdir sub && cd sub && export FOO=bar")
    out, code, _ = workdir.shell("pwd; echo $FOO")
    assert out.split()[0].endswith("/sub") and out.split()[1] == "bar" and code == 0


def test_shell_timeout(workdir):
    out, code, timed_out = workdir.shell("echo start; sleep 5", timeout=1)
    assert timed_out and "start" in out


def test_edit_tools(workdir):
    tools = default_tools()
    ctx = ToolContext(executor=workdir, llm=None, ui=PlainUI())
    tools["write_file"].run({"path": "f.py", "content": "a = 1\nb = 1\n"}, ctx)
    with pytest.raises(Exception, match="appears 2 times"):
        tools["edit_file"].run({"path": "f.py", "old_string": "= 1", "new_string": "= 2"}, ctx)
    tools["multi_edit"].run({"path": "f.py", "edits": [{"old_string": "a = 1", "new_string": "a = 5"},
                                                       {"old_string": "b = 1", "new_string": "b = 6"}]}, ctx)
    assert "1\ta = 5\n     2\tb = 6" in tools["read_file"].run({"path": "f.py"}, ctx)
    assert "f.py" in tools["grep"].run({"pattern": "a = 5"}, ctx)


def test_background_jobs(workdir):
    tools = default_tools()
    ctx = ToolContext(executor=workdir, llm=None, ui=PlainUI())
    started = tools["bash"].run({"command": "echo hi; sleep 30", "run_in_background": True}, ctx)
    assert "bg1" in started
    import time; time.sleep(0.5)
    assert "hi" in tools["bash_output"].run({"id": "bg1"}, ctx)
    assert "killed" in tools["kill_shell"].run({"id": "bg1"}, ctx)
