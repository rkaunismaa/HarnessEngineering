#!/usr/bin/env bash
# Run every model_tests task N times with one model, through lesson 11's eval.
# Usage: model_tests/run_all.sh MODEL N OUTDIR      (run from the repository root)
# Set MODEL_TESTS_TASKS="name name" to run only some tasks.
set -uo pipefail
if [ $# -ne 3 ]; then echo "usage: $0 MODEL N OUTDIR" >&2; exit 2; fi
MODEL=$1; N=$2; OUT=$3
if [ -e "$OUT" ]; then echo "$OUT already exists; give a new OUTDIR" >&2; exit 1; fi
cd "$(dirname "$0")/.." || exit 1
export PATH="$PATH:$HOME/.lmstudio/bin:$HOME/.cache/lm-studio/bin"
TASKS="${MODEL_TESTS_TASKS:-six-bugs money-rounding month-end-dates shared-state misleading-symptom}"
mkdir -p "$OUT"
SUMMARY="$OUT/summary.txt"
{
  echo "model: $MODEL   runs per task: $N   started: $(date -Is)"
  echo "settings: AGENT_CONTEXT_WINDOW=32768 AGENT_TEMPERATURE=0.6 AGENT_TOP_P=0.95"
  echo "commit: $(git rev-parse --short HEAD)"
  echo "--- lms ps"; lms ps 2>&1 | grep -v "^\s*$"
  echo "--- GPU processes"; nvidia-smi --query-compute-apps=process_name,gpu_name,used_memory --format=csv,noheader
} > "$SUMMARY"
for t in $TASKS; do
  dir="model_tests/tasks/$t"
  echo "=== $t" | tee -a "$SUMMARY"
  AGENT_MODEL="$MODEL" AGENT_CONTEXT_WINDOW=32768 AGENT_TEMPERATURE=0.6 AGENT_TOP_P=0.95 \
    uv run python scripts/run_solution.py solutions/11-capstone eval \
      --project "$dir/project" --checker "$dir/check.py" --task "$(cat "$dir/task.txt")" \
      --n "$N" --workdir-base "$OUT/$t" 2>&1 | tee -a "$SUMMARY"
done
echo "finished: $(date -Is)" >> "$SUMMARY"
