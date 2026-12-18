# You are improving yourself

The code in this directory is **turbocode**: the coding agent you are running as right now. You are editing a
copy of your own source. Your edits are evaluated on a hidden benchmark of realistic terminal tasks (fix bugs,
process data, use git, write scripts, build code). Each task is pass/fail by a hidden checker.

**Goal:** solve more tasks. Secondary goal: lower cost (fewer tokens and steps) for the same success rate.

## What you get
Below are the latest evaluation results: which tasks failed, the agent's tool trace and final message for
each failure, and the checker's error. There is also a log of earlier experiments and whether they were kept.

## What to do
1. Diagnose *why* the failures happened (missing verification? misread requirements? bad tool behaviour?
   wasted steps? edge cases ignored?). Look for root causes that generalise.
2. Make ONE focused, general improvement. Good targets:
   - `turbocode/prompts.py`: the system prompt and working rules
   - `turbocode/tools/*.py`: tool descriptions, defaults, error messages, and output formatting
   - `turbocode/agent.py`: loop logic (e.g. self-verification before finishing, smarter stopping)
3. Do NOT special-case the example tasks: the hidden benchmark uses different tasks, and overfitting gets rejected.
4. Do NOT edit `evals/`, `tests/` or `selfimprove/`.
5. Check that the code still works: run `python -m pytest -q tests` (it is offline and fast) and fix any failure.
6. Finish with ONE line that starts with `CHANGE:` and describes the improvement in under 20 words.

Your change is kept only if the benchmark score goes up, or stays equal while cost drops.
