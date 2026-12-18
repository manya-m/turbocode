"""Where tools actually run.

Every tool goes through an Executor, so the same agent works on your machine (LocalExecutor)
or inside a benchmark container (RemoteExecutor in harbor_agent.py).

The shell is "persistent": the working directory and exported variables carry over between
commands, because each command restores them from a state dir and saves them on exit.
"""

import os
import shlex
import signal
import subprocess
import tempfile

def wrap(command: str, state_dir: str, start_cwd: str) -> str:
    """Wrap a command so it starts in the saved cwd/env and saves them when it exits."""
    d = state_dir
    return (
        f"cd {shlex.quote(start_cwd)} 2>/dev/null\n"
        f"[ -f {d}/env ] && . {d}/env 2>/dev/null\n"
        f"[ -f {d}/cwd ] && cd \"$(cat {d}/cwd)\" 2>/dev/null\n"
        f"__tc_save() {{ pwd > {d}/cwd; export -p | grep -v -E \"^declare -x (PWD|OLDPWD|SHLVL|_)=\" > {d}/env; }}\n"
        f"trap __tc_save EXIT\n"
        f"{command}"
    )


class Executor:
    """Interface. Subclasses implement shell(), read_bytes() and write_bytes()."""

    cwd: str
    bg_dir: str

    def shell(self, command: str, timeout: int = 120) -> tuple[str, int, bool]:
        """Run a shell command. Returns (combined output, exit code, timed_out)."""
        raise NotImplementedError

    def read_bytes(self, path: str) -> bytes:
        raise NotImplementedError

    def write_bytes(self, path: str, data: bytes) -> None:
        raise NotImplementedError

    def exists(self, path: str) -> bool:
        _, code, _ = self.shell(f"test -e {shlex.quote(path)}", timeout=20)
        return code == 0

    def remove(self, path: str) -> None:
        self.shell(f"rm -f -- {shlex.quote(path)}", timeout=20)

    # ---- background processes (same for every executor) -------------------
    def start_background(self, command: str) -> tuple[str, str]:
        n = len(getattr(self, "_bg", {})) + 1
        self._bg = getattr(self, "_bg", {})
        log = f"{self.bg_dir}/bg{n}.log"
        out, _, _ = self.shell(f"nohup bash -c {shlex.quote(command)} > {log} 2>&1 & echo $!", timeout=20)
        pid = out.strip().splitlines()[-1] if out.strip() else "?"
        self._bg[f"bg{n}"] = {"pid": pid, "log": log, "offset": 0}
        return f"bg{n}", pid

    def background_output(self, bg_id: str) -> str:
        bg = self._bg[bg_id]
        out, _, _ = self.shell(f"tail -c +{bg['offset'] + 1} {bg['log']}", timeout=20)
        bg["offset"] += len(out.encode())
        alive, _, _ = self.shell(f"kill -0 {bg['pid']} 2>/dev/null && echo running || echo finished", timeout=20)
        return f"[{alive.strip()}]\n{out}"

    def kill_background(self, bg_id: str) -> str:
        pid = self._bg[bg_id]["pid"]
        self.shell(f"pkill -P {pid} 2>/dev/null; kill {pid} 2>/dev/null", timeout=20)
        return f"killed {bg_id} (pid {pid})"

    def resolve(self, path: str) -> str:
        return path if path.startswith("/") else os.path.join(self.current_dir(), path)

    def current_dir(self) -> str:
        return self.cwd


class LocalExecutor(Executor):
    def __init__(self, cwd: str | None = None):
        self.cwd = os.path.abspath(cwd or os.getcwd())
        self.state_dir = tempfile.mkdtemp(prefix="turbocode-shell-")
        self.bg_dir = self.state_dir

    def current_dir(self) -> str:
        try:
            with open(f"{self.state_dir}/cwd") as f:
                return f.read().strip() or self.cwd
        except OSError:
            return self.cwd

    def shell(self, command, timeout=120):
        proc = subprocess.Popen(
            ["bash", "-c", wrap(command, self.state_dir, self.cwd)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            start_new_session=True,
        )
        try:
            out, _ = proc.communicate(timeout=timeout)
            return out.decode(errors="replace"), proc.returncode, False
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            out, _ = proc.communicate()
            return out.decode(errors="replace"), -1, True

    def read_bytes(self, path):
        with open(self.resolve(path), "rb") as f:
            return f.read()

    def write_bytes(self, path, data):
        path = self.resolve(path)
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    def exists(self, path):
        return os.path.exists(self.resolve(path))

    def remove(self, path):
        os.remove(self.resolve(path))
