"""Run turbocode on the local eval tasks and score it with hidden checkers.

    python evals/run_evals.py --code . --out runs/evals/baseline

Each task folder has task.md (the instruction), setup.sh (builds the workspace) and check.py (hidden
checker, exit code 0 = pass). --code points at the turbocode source tree to evaluate, so the
self-improvement loop can evaluate candidate versions side by side.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TASKS = Path(__file__).parent / "tasks"


def run_task(task: Path, code: Path, out: Path, max_cost: float, timeout: int) -> dict:
    work = Path(tempfile.mkdtemp(prefix=f"tc-{task.name}-"))
    subprocess.run(["bash", str(task / "setup.sh")], cwd=work, capture_output=True, timeout=300)
    env = {**os.environ, "PYTHONPATH": str(code)}
    start = time.time()
    stats, transcript = out / f"{task.name}.stats.json", out / f"{task.name}.transcript.json"
    try:
        agent = subprocess.run(
            [sys.executable, "-m", "turbocode", "-p", (task / "task.md").read_text(), "-C", str(work),
             "--max-cost", str(max_cost), "--stats", str(stats), "--transcript", str(transcript)],
            env=env, capture_output=True, text=True, timeout=timeout)
        final, agent_err = agent.stdout[-3000:], agent.stderr[-6000:]
    except subprocess.TimeoutExpired as e:
        final, agent_err = "[agent timed out]", (e.stderr or b"")[-6000:].decode(errors="replace") if isinstance(e.stderr, bytes) else str(e.stderr)[-6000:]
    elapsed = time.time() - start
    try:
        check = subprocess.run([sys.executable, str(task / "check.py")], cwd=work, capture_output=True, text=True, timeout=120)
        passed, check_error = check.returncode == 0, check.stderr.strip()[-800:]
    except subprocess.TimeoutExpired:
        passed, check_error = False, "checker timed out after 120s (solution too slow or hanging)"
    cost = json.loads(stats.read_text())["cost"] if stats.exists() else 0.0
    result = {"task": task.name, "passed": passed, "cost": cost, "seconds": round(elapsed, 1),
              "check_error": check_error, "final": final.strip(), "log": agent_err}
    (out / f"{task.name}.result.json").write_text(json.dumps(result, indent=1))
    shutil.rmtree(work, ignore_errors=True)
    return result


def run_all(code: Path, out: Path, tasks=None, parallel=4, max_cost=0.25, timeout=900) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    selected = [t for t in sorted(TASKS.iterdir()) if t.is_dir() and (not tasks or t.name in tasks)]
    with ThreadPoolExecutor(parallel) as pool:
        results = list(pool.map(lambda t: run_task(t, code, out, max_cost, timeout), selected))
    summary = {"passed": sum(r["passed"] for r in results), "total": len(results),
               "cost": round(sum(r["cost"] for r in results), 4),
               "results": {r["task"]: r["passed"] for r in results}}
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    return summary


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--code", default=str(Path(__file__).parent.parent))
    p.add_argument("--out", required=True)
    p.add_argument("--tasks", nargs="*")
    p.add_argument("-n", "--parallel", type=int, default=4)
    p.add_argument("--max-cost", type=float, default=0.25)
    a = p.parse_args()
    s = run_all(Path(a.code).resolve(), Path(a.out), a.tasks, a.parallel, a.max_cost)
    print(json.dumps(s, indent=1))
