<div align="center">

# ⚡ turbocode

**A small, readable, self-improving terminal coding agent.**

Streaming · 14 tools (+2 web) · plan mode · sub-agents · RLM for huge inputs · auto-compaction · undo · Terminal-Bench adapter · a loop that improves its own code

</div>

```
╭──────────────────────────────────────────────────────────────╮
│ turbocode  ·  terminal coding agent                          │
│ model z-ai/glm-5.3   tools 14                                │
│ cwd   ~/projects/app                                         │
│                                                              │
│ /help for commands · /plan <task> to plan first · Ctrl+D     │
╰──────────────────────────────────────────────────────────────╯
❯ the tests in test_stats.py fail, fix it
⏺ read_file(stats.py)
⏺ read_file(test_stats.py)
⏺ edit_file(stats.py)
    @@ -1,2 +1,2 @@
     def mean(xs):
    -    return sum(xs) / len(xs) + 1
    +    return sum(xs) / len(xs)
⏺ bash(python3 test_stats.py)
  ⎿  ok
Fixed: `mean` had a stray `+ 1`. `python3 test_stats.py` now prints `ok`.
  8.5k in · 0.2k out · $0.0033 · 4 calls · context 2.3k tokens
```

## Install

```bash
uv tool install git+https://github.com/manya-m/turbocode    # or: pip install git+https://github.com/manya-m/turbocode
export OPENROUTER_API_KEY=sk-or-...                           # https://openrouter.ai/keys
export FIRECRAWL_API_KEY=fc-...                               # optional: enables web_search / web_fetch
turbocode
```

Any OpenAI-compatible endpoint works: set `TURBOCODE_BASE_URL` and `TURBOCODE_MODEL` (default `z-ai/glm-5.3` on OpenRouter).

## Usage

```bash
turbocode                                  # interactive session in the current folder
turbocode "add a --verbose flag"           # start with a prompt, stay interactive
turbocode -p "fix the failing test" -y     # headless: run to completion, print the answer, exit
turbocode -p "..." --max-cost 0.50         # hard spending cap in USD
turbocode --plan "migrate to pydantic v2"  # investigate read-only and propose a plan first
turbocode --resume                         # continue the last session in this folder
turbocode --reasoning low                  # fewer thinking tokens: cheaper and faster
```

| Command | What it does |
|---|---|
| `/plan <task>` | read-only investigation → numbered plan → asks before executing |
| `/compact` | summarise older history, keep recent turns verbatim |
| `/undo` | revert the last file change turbocode made |
| `/cost` | tokens and dollars spent this session |
| `/model <name>` | switch model mid-session |
| `/tools`, `/clear`, `/resume`, `/help`, `/exit` | |

Edits and shell commands ask for permission: `y` once, `a` always for that tool, `n` to refuse (the model is told and adapts). `-y` approves everything.

## Tools

| Tool | Notes |
|---|---|
| `bash` | persistent working directory and environment between calls, timeouts, `run_in_background` |
| `bash_output`, `kill_shell` | poll and stop background jobs (servers, long builds) |
| `read_file` | numbered lines, `offset`/`limit` for big files, refuses binary |
| `write_file`, `edit_file`, `multi_edit` | exact-match edits with helpful errors, atomic multi-edit, coloured diffs, undo |
| `grep`, `find_files`, `ls` | ripgrep when available, skips `.git`/`node_modules` |
| `todo_write` | live checklist for multi-step work |
| `task` | spawn a sub-agent with a fresh context for a self-contained subtask |
| `rlm_query` | ask questions about huge files or truncated outputs, recursively (see below) |
| `web_search`, `web_fetch` | via Firecrawl, when `FIRECRAWL_API_KEY` is set |
| `ask_user` | only in interactive sessions |

## How it works

```
turbocode/
  cli.py          REPL, slash commands, headless mode, sessions
  agent.py        the loop: stream → tool calls → results → repeat; permissions, compaction, sub-agents
  llm.py          streaming with tool-call reassembly, retries, token/cost accounting, budget cap
  executor.py     where commands run: LocalExecutor (your machine) or RemoteExecutor (benchmark containers)
  tools/          one small class per tool
  rlm.py          recursive language model queries
  prompts.py      system prompt (the self-improvement loop edits this)
  ui.py           rich terminal UI: live markdown, spinners, diffs, todos
  harbor_agent.py Terminal-Bench / Harbor adapter
```

**Optimisations**
- Consecutive read-only tool calls run in parallel threads.
- Tool errors (bad JSON, unknown tool, missing file, crashes) go back to the model as messages instead of killing the session.
- Long outputs keep head + tail; the full text is stored so `rlm_query` can analyse all of it without flooding the context.
- Compaction triggers on real prompt-token counts, keeps the last turns verbatim and always re-states the original request.
- Provider cost is read from the API response; `--max-cost` stops the run when the budget is reached.
- Retries with exponential backoff on 429/5xx and dropped streams.

### RLM: recursive language model queries
Based on *Recursive Language Models* (Zhang & Khattab, 2025). Instead of pasting a 50 MB log into the prompt, the text
lives in a Python variable. A helper model sees only its size and a preview, writes code to slice and search it, and can
call `llm_query()` on chunks. If a chunk is still too large, `llm_query` recurses into another RLM.

### Self-improvement loop
`selfimprove/loop.py` is an autoresearch-style loop in which **turbocode improves turbocode**:

1. Copy the current best version into a git worktree.
2. Run that same version on its own source, with the latest eval failures (task, tool trace, checker error) and the history of past experiments as evidence.
3. Run the offline tests, then evaluate the edited copy on the local eval suite (`evals/tasks`, 17 tasks with hidden checkers).
4. **Keep** the change (commit to the `self-improve` branch) only if more tasks pass, or the same number pass more cheaply. Otherwise discard it.

Each accepted version is the one that runs the next iteration, so the improver improves too.

```bash
python selfimprove/loop.py --iterations 5 --budget 3.0
```

## Results

All numbers below are from real runs with `z-ai/glm-5.3` on OpenRouter. The raw data is in [`evals/results/`](evals/results).

### Terminal-Bench 2.0 (subset)
20 tasks sampled with a fixed seed ([`evals/tbench_subset.txt`](evals/tbench_subset.txt)): 3 easy, 13 medium, 4 hard.
The run was stopped after 15 tasks finished, to stay within a $10 budget.

| | |
|---|---|
| **Passed** | **11 / 15 (73%)** |
| Cost | $3.10 total, median ≈ $0.12 per task |
| Failures | `chess-best-move`, `code-from-image` (image understanding), `cobol-modernization`, `extract-elf` (hit the wall-clock limit) |

This is a 15-task subset, **not** an official leaderboard score. Leaderboard runs use all 89 tasks with
several trials each. Run it yourself with `evals/run_tbench.sh`.

### Local eval suite
17 tasks with hidden checkers (bug fixing, log analysis, SQL, git recovery, C builds, a background HTTP server,
an O(1) TTL cache, a stack-language interpreter, …): **16 / 17 passed for $0.59**.

### Self-improvement loop
Four iterations, each run by turbocode on its own source:

| iter | proposed change (written by turbocode) | result | verdict |
|---|---|---|---|
| 1 | check the spec's literal examples; stop over-testing | 15/17, 20% cheaper | discarded |
| 2 | (spent its budget diagnosing; no edit) | — | no change |
| 3 | (ran out of budget mid-edit; offline tests failed) | — | rejected by the test gate |
| 4 | treat the task's examples as ground truth before finishing | 13/17, 41% cheaper | discarded |

No change was accepted. The guardrails worked as designed: each candidate was cheaper but solved fewer tasks,
so it was thrown away, and a half-finished edit was stopped by the test gate. Two lessons:
- On a suite the agent already nearly maxes out, single-run evaluation noise (±1–2 tasks) is larger than the effect of a
  prompt tweak. A harder eval set, or repeated trials per candidate, would give the loop a real gradient.
- The improver's cost is dominated by the model's reasoning tokens (147k output tokens in one iteration). The new
  `--reasoning low` flag cut output tokens by 65% on a test task.

**Limitation:** the improver runs with normal file access, so it *can* read the eval checkers. Its instructions forbid
special-casing them, and changes to `evals/`, `tests/` and `selfimprove/` are reverted automatically. Proper isolation
(running the improver in a sandbox without the checkers) is future work.

## Development

```bash
uv venv && uv pip install -e ".[dev,bench]"
pytest -q                                  # offline tests against a fake streaming server
python evals/run_evals.py --out runs/evals/mine
CONCURRENCY=4 evals/run_tbench.sh runs/tb  # Terminal-Bench subset (needs Docker)
```

The first, minimal version, built step by step (a ~40-line loop growing into 9 tools), is tagged
[`v0-minimal`](../../tree/v0-minimal).

## License
MIT
