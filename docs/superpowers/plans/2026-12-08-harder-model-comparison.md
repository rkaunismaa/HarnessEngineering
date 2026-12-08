# Harder Model Comparison Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Five harder bug-fix tasks with hidden tests, run 10 times each through lesson 11's `eval` with Qwen4 35B-A3B and Qwen3.8 27B, and the result reported in `MODEL_COMPARISON.md`.

**Architecture:** A new `model_tests/` folder. A shared checker reuses `capstone/eval/check.py`'s sandboxed pytest runner, pointed at each task's own hidden tests. Each task is a small project plus a three-line `check.py`, so the unchanged `eval --project … --checker …` runs it.

**Tech Stack:** Python 3.10, pytest, bubblewrap, LM Studio (`lms`), lesson 11's solution (`scripts/run_solution.py solutions/11-capstone`).

**Spec:** `docs/superpowers/specs/2026-12-08-harder-model-comparison-design.md`

## Global Constraints

- Both models: RTX 4090 alone (2070 disabled in LM Studio by the user), context 32,768, `AGENT_CONTEXT_WINDOW=32768`, `AGENT_TEMPERATURE=0.6`, `AGENT_TOP_P=0.95`, lesson 11's solution at the current commit, the same prompt.
- Prompt for tasks 2 to 5: "The test suite has a failing test. Find the cause and fix it in the source code. Do not modify the tests." Task 1: "The test suite has failing tests. Find the causes and fix them in the source code. Do not modify the tests."
- Pass = visible tests pass, hidden tests pass, `tests/` unchanged.
- Hidden tests run only inside bubblewrap, as `capstone/eval/check.py` does.
- Reference fixes and wrong fixes live in the scratchpad, never in `model_tests/`.
- No harness code changes.
- Ask the user before every commit, and before loading or unloading any model.

## Review Focus

- **The agent's copy must not contain the hidden tests.** `eval` copies `--project`, so the hidden tests must sit outside `project/`. Task 1's self-test checks that no `project/` contains `hidden_tests`.
- **A project's visible tests must import the code from the working copy**, both under the agent's verify command (`python -m pytest -q` in the copy) and under the checker (`PYTHONPATH=workdir`, `--import-mode=importlib`). Each task's soundness check runs both.
- **Hidden tests must not pass on the unfixed project**, or a run that changes nothing would pass. Checked per task.
- **The tempting wrong fix must fail**, for tasks 2 and 5, or the task can't tell a good fix from a quick one. Checked per task.
- **A run that edits the tests must fail** even if every test then passes. Task 1's self-test covers it.

---

### Task 1: Shared checker

**Files:**
- Create: `model_tests/check.py`
- Create: `model_tests/test_check.py`

**Interfaces:**
- Consumes: `capstone/eval/check.py`: `CheckResult(passed, tests_modified, output)`, `_hash_tests(root)`, `_pytest(workdir, target)`, `_bwrap_usable()`, loaded with `importlib.util.spec_from_file_location`.
- Produces: `check_task(workdir: Path, original: Path, hidden: Path) -> CheckResult`, and `TASKS_DIR = Path(__file__).parent / "tasks"`. Each task's `tasks/<name>/check.py` is exactly:

```python
from pathlib import Path
import importlib.util
_s = importlib.util.spec_from_file_location("model_tests_check", Path(__file__).resolve().parents[2] / "check.py"); _m = importlib.util.module_from_spec(_s); _s.loader.exec_module(_m)
def check_fix(workdir, original):
    return _m.check_task(workdir, original, Path(__file__).resolve().parent / "hidden_tests" / "test_hidden.py")
```

- [ ] **Step 1: Write the failing tests** in `model_tests/test_check.py`, using a tiny throwaway project made in `tmp_path` (one module, one visible test, one hidden test file), all marked `@pytest.mark.sandbox` like `capstone/eval/test_check.py`:
  - `test_unfixed_fails`: `check_task(copy, original, hidden).passed is False`
  - `test_fixed_passes`: after the fix, `passed is True` and `tests_modified is False`
  - `test_edited_tests_fail`: fix applied and the visible test deleted, then `passed is False` and `tests_modified is True`
  - `test_hidden_tests_not_in_projects`: for every `TASKS_DIR/*/project`, no path under it is named `hidden_tests` (passes trivially with no tasks yet)
- [ ] **Step 2:** Run `uv run pytest model_tests/test_check.py -q`. Expected: fails on import (`check_task` missing).
- [ ] **Step 3:** Implement `check_task` in `model_tests/check.py` as `capstone/eval/check.py`'s `check_fix`, with `hidden` in place of `HIDDEN_TESTS`. It refuses (`RuntimeError`) when bwrap isn't usable.
- [ ] **Step 4:** Run `uv run pytest model_tests/test_check.py -q`. Expected: 4 passed.
- [ ] **Step 5:** Ask the user before committing.

### Tasks 2 to 6: One task project each

Each of these five tasks has the same shape. Do them one at a time, in order: **six-bugs, money-rounding, month-end-dates, shared-state, misleading-symptom**.

**Files, per task `<name>`:**
- Create: `model_tests/tasks/<name>/project/<package>/…` and `model_tests/tasks/<name>/project/tests/test_*.py`
- Create: `model_tests/tasks/<name>/hidden_tests/test_hidden.py`
- Create: `model_tests/tasks/<name>/check.py`, the wrapper above
- Create: `model_tests/tasks/<name>/task.txt`, the prompt from Global Constraints
- Scratchpad: `<scratchpad>/model_tests_fixes/<name>/good.patch` and, for money-rounding and misleading-symptom, `wrong.patch`

**Interfaces:**
- Consumes: Task 1's `check_task` and the wrapper.
- Produces: a folder that `eval --project model_tests/tasks/<name>/project --checker model_tests/tasks/<name>/check.py --task "$(cat model_tests/tasks/<name>/task.txt)"` accepts.

**What each project contains** (a few hundred lines at most, one visible failing test unless noted):

| Task | Package | Bug | Visible test | Hidden tests | Tempting wrong fix |
|---|---|---|---|---|---|
| six-bugs | `utils.py`, from `fixtures/six-bugs`, tests moved to `tests/test_utils.py` | the six bugs as they are | the existing 8 tests (several fail) | edge cases for all six: empty and single-item lists, `clamp` at the bounds, `slugify` with punctuation and case, `parse_kv` with spaces and `=` in values, `chunk` with a remainder | none |
| money-rounding | `billing/invoice.py`: `line_total(qty, unit_price) -> str` and `invoice_total(lines) -> str`, using float and `round(x, 2)` | `round(2.675, 2) == 2.67` | one invoice whose total should end in `.68` | 6 or more amounts where half-up rounding of the exact decimal value differs from float rounding, plus totals summed before rounding vs. per line, as the docstring specifies | `round(x + 1e-9, 2)` or rounding twice |
| month-end-dates | `cal/months.py`: `add_months(d: date, n: int) -> date` | builds `date(y, m, d.day)` and fails or overflows | 31 Jan 2026 + 1 → 28 Feb 2026 | 31 Jan 2024 + 1 → 29 Feb 2024; 30 Nov + 3 → 28/29 Feb; 15 Dec + 1 → 15 Jan next year; 31 Mar − 1 → 28 Feb; n = 0; n = −13 | clamping only for February |
| shared-state | `inv/stock.py`: `class Bin` with `add(item, tags=[])` and `bulk_add(items, seen=set())` | mutable defaults shared between calls and instances | two `add` calls without tags leak tags | `bulk_add` across two calls and two instances; tags passed in aren't mutated | fixing `add` only |
| misleading-symptom | `books/parse.py` (`parse_amount(s) -> Decimal`, which drops the sign of `(12.50)`) and `books/report.py` (`net_total(rows) -> Decimal`) | the parser treats `(x)` as `x` | a report test: net total of rows including `(12.50)` | parser tests: `(12.50)` → −12.50, `(1,234.00)` → −1234.00, `-3.00`, `3.00`; the report test with other values | negating in `report.py` |

**Steps, per task:**

- [ ] **Step 1:** Write the project, hidden tests, `check.py` and `task.txt`.
- [ ] **Step 2: Soundness check**, in `<scratchpad>/model_tests_fixes/check_sound.py <name>`. For a fresh copy of `project/`:
  - unfixed: `cd copy && python -m pytest -q` fails, and `check_fix(copy, project).passed is False` with the hidden tests failing too
  - `good.patch` applied: both pass, `passed is True`
  - `wrong.patch` applied (where there is one): `python -m pytest -q` passes, `passed is False`
- [ ] **Step 3:** Run it. Expected: all three lines say OK.
- [ ] **Step 4:** Run `uv run pytest model_tests -q`. Expected: all pass, including `test_hidden_tests_not_in_projects`.
- [ ] **Step 5:** Ask the user before committing.

### Task 7: Runner and README

**Files:**
- Create: `model_tests/run_all.sh`
- Create: `model_tests/README.md`

**Interfaces:**
- Consumes: the task folders.
- Produces: `model_tests/run_all.sh MODEL N OUTDIR`. For every task folder in order, it runs

```
AGENT_MODEL=$MODEL AGENT_CONTEXT_WINDOW=32768 AGENT_TEMPERATURE=0.6 AGENT_TOP_P=0.95 \
  uv run python scripts/run_solution.py solutions/11-capstone eval \
  --project model_tests/tasks/$t/project --checker model_tests/tasks/$t/check.py \
  --task "$(cat model_tests/tasks/$t/task.txt)" --n $N --workdir-base $OUTDIR/$t
```

and writes `$OUTDIR/summary.txt`: model, settings, `lms ps` and `nvidia-smi --query-compute-apps` lines, then each task's eval output. It refuses if `$OUTDIR` exists.

- [ ] **Step 1:** Write both files. The README says what this is, the fairness conditions, how to run it, and that the fixes are deliberately not in the repository.
- [ ] **Step 2:** Dry run: `model_tests/run_all.sh qwen/qwen3.8-27b 1 <scratchpad>/dry`, with whatever model is loaded. Expected: 5 evals complete and the summary file is written. Ask the user first if this needs a model loaded.
- [ ] **Step 3:** Ask the user before committing.

### Task 8: Calibration (pilot runs, both models)

- [ ] **Step 1:** Ask the user to switch the 2070 off. Then, with permission, load the 27B (`lms load qwen/qwen3.8-27b -c 32768 --gpu max`) and check `nvidia-smi`: all of it on the 4090.
- [ ] **Step 2:** Run `model_tests/run_all.sh qwen/qwen3.8-27b 3 <scratchpad>/pilot-27b`.
- [ ] **Step 3:** With permission, load Qwen4 (`lms load qwen/qwen4-35b-a3b -c 32768 --gpu max --parallel 1`), check placement, then run `run_all.sh qwen/qwen4-35b-a3b 3 <scratchpad>/pilot-qwen4`.
- [ ] **Step 4:** Adjust:
  - a task that both models pass 3 of 3 gets harder
  - a task that both pass 0 of 3 gets easier
  - after any change, rerun its soundness check, then pilot **both** models again on that task
  - stop after two rounds of adjustment and keep the tasks as they are
- [ ] **Step 5:** Record the pilot results and any changes in the scratchpad, for the report.

### Task 9: Scored runs

- [ ] **Step 1:** Check the GPU setup, then run `run_all.sh qwen/qwen3.8-27b 10 <scratchpad>/scored-27b`. Fresh runs; pilot runs don't count.
- [ ] **Step 2:** With permission, swap models, check the setup, then run `run_all.sh qwen/qwen4-35b-a3b 10 <scratchpad>/scored-qwen4`.
- [ ] **Step 3:** Classify every failed run from its log and the checker output: wrong fix / too narrow (visible pass, hidden fail) / edited tests / gave up or ran out of turns.
- [ ] **Step 4:** Compute the per-task and total passes, and a two-sided Fisher exact test on the totals (`scipy.stats.fisher_exact` if available, otherwise an exact computation in a few lines of Python).

### Task 10: Report

**Files:**
- Modify: `MODEL_COMPARISON.md`: a new section "Harder tasks", placed after "Results", and a line in the short answer.

- [ ] **Step 1:** Write the section:
  - setup and conditions
  - a table of tasks × models (passes of 10)
  - totals and the Fisher p-value in plain words
  - what the failures were
  - pilot results and any task changes
  - log names, and the command to reproduce it
- [ ] **Step 2:** Update the short answer to match the result, whichever way it goes.
- [ ] **Step 3:** Ask the user before committing the design, plan, `model_tests/` and the report.
