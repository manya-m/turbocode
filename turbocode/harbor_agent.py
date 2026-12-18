"""Terminal-Bench / Harbor adapter.

turbocode runs on the host; every tool call is executed inside the task container through
harbor's environment API. Run with:

    harbor run -d terminal-bench@2.0 -a turbocode.harbor_agent:TurbocodeAgent -m z-ai/glm-5.3
"""

import asyncio
import base64
import json
import shlex
import tempfile
from pathlib import Path

from harbor.agents.base import BaseAgent
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

from . import __version__
from .agent import Agent
from .executor import Executor, wrap
from .llm import DEFAULT_MODEL, LLM
from .prompts import build_system_prompt, load_project_notes
from .ui import PlainUI

STATE_DIR = "/tmp/.turbocode"


class RemoteExecutor(Executor):
    """Runs commands in the harbor environment from a worker thread (the agent loop is synchronous)."""

    def __init__(self, env: BaseEnvironment, loop: asyncio.AbstractEventLoop, cwd: str):
        self.env, self.loop, self.cwd, self.bg_dir = env, loop, cwd, STATE_DIR

    def _call(self, coro, timeout):
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(timeout=timeout)

    def shell(self, command, timeout=120):
        script = wrap(command, STATE_DIR, self.cwd)
        inner = f"bash -c {shlex.quote(script)}"
        full = (f"mkdir -p {STATE_DIR}; if command -v timeout >/dev/null 2>&1; "
                f"then timeout -k 5 {timeout} {inner}; else {inner}; fi")
        try:
            result = self._call(self.env.exec(full, timeout_sec=timeout + 30), timeout + 60)
        except Exception as e:  # harbor raises on its own timeout
            return f"[command failed to complete: {e}]", -1, True
        out = (result.stdout or "") + (result.stderr or "")
        return out, result.return_code, result.return_code == 124

    def current_dir(self):
        out, code, _ = self.shell("pwd", timeout=20)
        return out.strip().splitlines()[-1] if code == 0 and out.strip() else self.cwd

    def read_bytes(self, path):
        out, code, _ = self.shell(f"base64 < {shlex.quote(path)} | tr -d '\\n'", timeout=60)
        if code != 0:
            raise FileNotFoundError(out.strip())
        return base64.b64decode(out.strip())

    def write_bytes(self, path, data):
        target = self.resolve(path)
        with tempfile.NamedTemporaryFile(delete=False) as f:
            f.write(data)
        self.shell(f"mkdir -p {shlex.quote(str(Path(target).parent))}", timeout=30)
        self._call(self.env.upload_file(f.name, target), 120)
        Path(f.name).unlink(missing_ok=True)


class TurbocodeAgent(BaseAgent):
    @staticmethod
    def name() -> str:
        return "turbocode"

    def version(self) -> str:
        return __version__

    async def setup(self, environment: BaseEnvironment) -> None:
        pass

    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        loop = asyncio.get_running_loop()
        workdir = (await environment.exec("pwd")).stdout.strip() or "/app"
        executor = RemoteExecutor(environment, loop, workdir)
        model = (self.model_name or DEFAULT_MODEL).removeprefix("openrouter/")
        llm = LLM(model=model, max_cost=float(self._kwargs_get("max_cost", 1.5)))
        log_path = self.logs_dir / "turbocode.log"

        def work():
            with open(log_path, "w") as log:
                ui = PlainUI(stream=log)
                system = build_system_prompt(executor, interactive=False,
                                             project_notes=load_project_notes(executor))
                agent = Agent(llm, executor, ui, system, interactive=False, auto_approve=True,
                              max_steps=int(self._kwargs_get("max_steps", 120)))
                try:
                    final = agent.run(instruction)
                    log.write(f"\nFINAL: {final}\n")
                finally:
                    (self.logs_dir / "transcript.json").write_text(json.dumps(agent.messages, indent=1))

        try:
            await asyncio.to_thread(work)
        finally:
            u = llm.usage
            context.n_input_tokens = u.prompt_tokens
            context.n_cache_tokens = u.cached_tokens
            context.n_output_tokens = u.completion_tokens
            context.cost_usd = u.cost

    def _kwargs_get(self, key, default):
        return getattr(self, "_extra", {}).get(key, default)

    def __init__(self, *args, max_cost=None, max_steps=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._extra = {k: v for k, v in {"max_cost": max_cost, "max_steps": max_steps}.items() if v is not None}
