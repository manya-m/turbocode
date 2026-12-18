"""Recursive self-improvement loop (autoresearch-style).

Each iteration:
  1. copy the current best turbocode into a git worktree
  2. run turbocode (that same best version) on its own copy, with the latest eval failures as evidence
  3. evaluate the edited copy on the eval suite
  4. keep the change (commit to the `self-improve` branch) only if the score improves,
     or stays equal while cost drops; otherwise throw it away
Because each accepted version is the one that runs the next iteration, the improver improves too.

    python selfimprove/loop.py --iterations 5 --budget 3.0
"""

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "evals"))
from run_evals import run_all  # noqa: E402

RUNS = ROOT / "runs" / "si"
PROGRAM = (Path(__file__).parent / "program.md").read_text()
PROTECTED = ["evals", "tests", "selfimprove", "pyproject.toml"]


def git(*args, cwd=ROOT, check=True):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=check).stdout.strip()


def dossier(eval_dir: Path, summary: dict, history: list[str]) -> str:
    parts = [f"## Latest results: {summary['passed']}/{summary['total']} passed, total cost ${summary['cost']:.3f}"]
    for name, ok in summary["results"].items():
        r = json.loads((eval_dir / f"{name}.result.json").read_text())
        parts.append(f"- {name}: {'PASS' if ok else 'FAIL'} (${r['cost']:.4f}, {r['seconds']}s)")
    for name, ok in summary["results"].items():
        if ok:
            continue
        r = json.loads((eval_dir / f"{name}.result.json").read_text())
        task = (ROOT / "evals" / "tasks" / name / "task.md").read_text()
        parts.append(f"\n## FAILED: {name}\n### Task\n{task}\n### Checker error\n{r['check_error'][-600:]}\n"
                     f"### Agent tool trace (tail)\n{r['log'][-2500:]}\n### Agent final message\n{r['final'][-800:]}")
    if history:
        parts.append("\n## Earlier experiments\n" + "\n".join(history[-12:]))
    return "\n".join(parts)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--iterations", type=int, default=5)
    p.add_argument("--budget", type=float, default=3.0, help="USD for the whole loop")
    p.add_argument("--improver-cost", type=float, default=0.4)
    p.add_argument("--parallel", type=int, default=6)
    p.add_argument("--reuse-baseline", help="eval dir of the current HEAD to reuse instead of re-running it")
    p.add_argument("--notes", help="extra evidence for the improver (e.g. benchmark observations)")
    a = p.parse_args()
    notes = Path(a.notes).read_text() if a.notes else ""

    RUNS.mkdir(parents=True, exist_ok=True)
    log_path = RUNS / "results.tsv"
    if not log_path.exists():
        log_path.write_text("iter\tcommit\tpassed\ttotal\tcost\tstatus\tchange\n")
    best = git("rev-parse", "HEAD")
    git("branch", "-f", "self-improve", best)
    spent, history = 0.0, []
    git("branch", "-f", "self-improve", best)

    def worktree(name, commit):
        path = RUNS / name
        subprocess.run(["git", "worktree", "remove", "--force", str(path)], cwd=ROOT, capture_output=True)
        git("worktree", "add", "--detach", str(path), commit)
        return path

    base_wt = worktree("base", best)
    if a.reuse_baseline:
        best_eval_dir = Path(a.reuse_baseline)
        best_summary = json.loads((best_eval_dir / "summary.json").read_text())
        rows = [l.split("\t") for l in log_path.read_text().splitlines()[1:] if l.strip()]
        history = [f"- iter {r[0]} [{r[5]}] {r[6]} -> {r[2]}/{r[3]}" for r in rows if r[5] not in ("baseline",)]
        start = max([int(r[0]) for r in rows] + [0]) + 1
    else:
        print(f"[si] evaluating baseline {best[:8]}", flush=True)
        best_eval_dir = RUNS / "eval-0"
        best_summary = run_all(base_wt, best_eval_dir, parallel=a.parallel)
        spent += best_summary["cost"]
        start = 1
        with open(log_path, "a") as f:
            f.write(f"0\t{best[:8]}\t{best_summary['passed']}\t{best_summary['total']}\t{best_summary['cost']}\tbaseline\t-\n")
    print(f"[si] baseline {best_summary['passed']}/{best_summary['total']} ${best_summary['cost']:.3f}", flush=True)

    for it in range(start, start + a.iterations):
        if spent + a.improver_cost + best_summary["cost"] * 1.5 > a.budget:
            print(f"[si] stopping: budget (${spent:.2f} of ${a.budget:.2f} spent)")
            break
        wt = worktree(f"iter-{it}", best)
        prompt = PROGRAM + "\n\n" + dossier(best_eval_dir, best_summary, history) + (f"\n\n## Other benchmark observations\n{notes}" if notes else "")
        stats = RUNS / f"improver-{it}.stats.json"
        env = {**os.environ, "PYTHONPATH": str(wt), "PATH": f"{ROOT / '.venv' / 'bin'}:{os.environ['PATH']}"}
        print(f"[si] iter {it}: improver running", flush=True)
        improver = subprocess.run(
            [sys.executable, "-m", "turbocode", "-p", prompt, "-C", str(wt), "--max-cost", str(a.improver_cost),
             "--stats", str(stats), "--transcript", str(RUNS / f"improver-{it}.transcript.json")],
            env=env, capture_output=True, text=True, timeout=3600)
        spent += json.loads(stats.read_text())["cost"] if stats.exists() else 0
        change = next((l.split("CHANGE:", 1)[1].strip() for l in improver.stdout.splitlines() if "CHANGE:" in l),
                      improver.stdout.strip().splitlines()[-1][:120] if improver.stdout.strip() else "?")
        git("checkout", "--", *PROTECTED, cwd=wt, check=False)          # undo edits to protected paths
        git("clean", "-fdq", "--", *PROTECTED, cwd=wt, check=False)
        if not git("status", "--porcelain", cwd=wt):
            status, cand = "no-change", None
        else:
            tests = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests"], cwd=wt, env=env,
                                   capture_output=True, text=True)
            if tests.returncode != 0:
                status, cand = "tests-failed", None
            else:
                print(f"[si] iter {it}: evaluating candidate ({change})", flush=True)
                cand = run_all(wt, RUNS / f"eval-{it}", parallel=a.parallel)
                spent += cand["cost"]
                better = cand["passed"] > best_summary["passed"] or (
                    cand["passed"] == best_summary["passed"] and cand["cost"] < 0.8 * best_summary["cost"])
                status = "keep" if better else "discard"
        commit = "-"
        if status == "keep":
            git("add", "-A", cwd=wt)
            git("commit", "-qm", f"self-improve iter {it}: {change}\n\nCo-Authored-By: turbocode (self-improvement loop)", cwd=wt)
            best = commit = git("rev-parse", "HEAD", cwd=wt)
            git("branch", "-f", "self-improve", best)
            best_summary, best_eval_dir = cand, RUNS / f"eval-{it}"
        score = f"{cand['passed']}\t{cand['total']}\t{cand['cost']}" if cand else "-\t-\t-"
        with open(log_path, "a") as f:
            f.write(f"{it}\t{commit[:8]}\t{score}\t{status}\t{change}\n")
        history.append(f"- iter {it} [{status}] {change}" + (f" -> {cand['passed']}/{cand['total']}" if cand else ""))
        print(f"[si] iter {it}: {status} | {change} | spent ${spent:.2f}", flush=True)
        subprocess.run(["git", "worktree", "remove", "--force", str(wt)], cwd=ROOT, capture_output=True)

    subprocess.run(["git", "worktree", "remove", "--force", str(base_wt)], cwd=ROOT, capture_output=True)
    print(f"[si] done. best={best[:8]} {best_summary['passed']}/{best_summary['total']} spent=${spent:.2f}")
    print(log_path.read_text())


if __name__ == "__main__":
    main()
