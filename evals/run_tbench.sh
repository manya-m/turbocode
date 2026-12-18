#!/usr/bin/env bash
# Run turbocode on the Terminal-Bench 2.0 subset in evals/tbench_subset.txt.
# Usage: evals/run_tbench.sh <output-dir> [extra harbor args...]
set -euo pipefail
cd "$(dirname "$0")/.."
out="$1"; shift
args=()
while read -r t; do [ -n "$t" ] && args+=(-i "$t"); done < evals/tbench_subset.txt
exec .venv/bin/harbor run -d terminal-bench@2.0 "${args[@]}" \
  -a turbocode.harbor_agent:TurbocodeAgent -m "${TURBOCODE_MODEL:-z-ai/glm-5.3}" \
  --ak max_cost="${TASK_MAX_COST:-0.5}" -o "$out" -n "${CONCURRENCY:-4}" "$@"
