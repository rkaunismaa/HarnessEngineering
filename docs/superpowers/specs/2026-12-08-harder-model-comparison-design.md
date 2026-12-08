# Harder model comparison: where does Qwen4 get it right and the 27B not?

## Intent

`MODEL_COMPARISON.md` shows Qwen4 35B-A3B and Qwen3.8 27B tied on reliability: both fixed the capstone bug in every run. The user wants to know whether Qwen4 **gets things right that the 27B gets wrong**. The capstone task is too easy to show that. This test uses harder tasks, run through the course's own agent, so it measures each model as the agent the user would actually use.

## Goals

- A small set of harder bug-fixing tasks, each scored automatically, including hidden tests the agent never sees.
- Both models run on every task the same number of times, under the same conditions, so any difference comes from the model.
- A plain report of pass rates per task and overall, added to `MODEL_COMPARISON.md`, whatever the result.

## Non-goals

- Not a general benchmark. Five tasks can show a difference on this kind of work; they can't rank the models in general.
- No changes to the harness code. Lesson 11's `eval` already takes `--project`, `--checker` and `--task`.
- No test of context size. Both models get the same 32K window, so Qwen4's extra room on two GPUs doesn't count.

## Anti-goals

- **Choosing the tasks to make Qwen4 win.** Task difficulty may be calibrated, but on pilot runs of *both* models, and the scored runs are fresh runs, never the pilot runs.
- **Reporting only a favourable result.** If the 27B does as well or better, that's the result.
- **Tasks that are unfair to one model**, such as ones that depend on one model's chat template or need more than 32K of context.

## Constraints

- **Same conditions for both models:**
  - the RTX 4090 alone (the user switches the 2070 off in LM Studio first)
  - 32,768 context, `AGENT_CONTEXT_WINDOW=32768`
  - `AGENT_TEMPERATURE=0.6`, `AGENT_TOP_P=0.95`
  - lesson 11's solution code at the current commit
  - the same task prompt
- **The hidden tests run in the existing bubblewrap sandbox**, as `capstone/eval/check.py` does.
- **About an hour of model time in total**, at about 15 s a run for the 27B and 8 s for Qwen4.
- **Ask before committing, and before loading or unloading models.**

## Approaches considered

1. **Harder bug-fix tasks through lesson 11's `eval`** (chosen). This tests the models as agents, which is what the user cares about. It costs the most to build.
2. **The lesson 9 six-bug project alone.** It's cheap, but the 27B may solve it as reliably as Qwen4. It's kept as one task of the five instead.
3. **A question set asked directly through the API.** It's fast with a clear score, but it tests the bare model, not the agent.

## Design

### Layout

A new folder at the repository root, `model_tests/`, with one folder per task:

```
model_tests/
  README.md                 what this is, how to run it
  check.py                  shared checker: check_fix(workdir, original), as in capstone/eval/check.py,
                            but it finds the hidden tests next to the project (tasks/<name>/hidden_tests/)
  run_all.sh                runs every task for one model and writes a summary
  tasks/
    <name>/
      project/              what the agent works on: source + tests/
      hidden_tests/test_hidden.py
      task.txt              the prompt (the same wording for every task unless noted)
```

Each task has its own `check.py`, a three-line wrapper that points the shared checker at that task's hidden tests, because `eval --checker` loads a file that defines `check_fix`.

### The tasks

Each task has one visible failing test, and hidden tests that catch a fix that's wrong or too narrow. The prompt for all of them is lesson 11's default: "The test suite has a failing test. Find the cause and fix it in the source code. Do not modify the tests." Task 1 uses "The test suite has failing tests…" instead.

1. **six-bugs** (from lesson 9, moved into a `tests/` folder). Several functions are wrong. The hidden tests check every function, including ones the visible tests don't cover.
2. **money-rounding.** An invoice total uses floats and Python's `round()`, so `2.675` rounds to `2.67`. The visible test shows one wrong total. The right fix uses `Decimal` with half-up rounding. The hidden tests check several amounts where a quick patch, like adding a small epsilon or rounding twice, gives the wrong answer.
3. **month-end dates.** `add_months(date, n)` fails for 31 January + 1 month. The visible test covers that case only. The hidden tests cover leap years, December into January, negative `n` and day 30 into February.
4. **shared state.** A class uses a mutable default argument, so two instances share one list. The visible test shows the leak in one method. The hidden tests check the other method that has the same mistake, and that instances are independent.
5. **misleading symptom.** A report shows the wrong total because the parser drops the sign of accounting-style negatives such as `(12.50)`. The failing test is a report test, so the obvious fix is in the report code, and that passes the visible test while the hidden parser tests fail. The right fix is in the parser.

Each project stays small (a few hundred lines), so no run comes near 32K tokens.

### Making sure the tasks are sound

Before any model runs:

- the visible tests fail on the original project, and the hidden tests fail too
- a correct reference fix (kept out of the repository's task folders, in the scratchpad) passes both
- for tasks 2 and 5, the tempting wrong fix passes the visible tests and fails the hidden ones

### Calibration

Three pilot runs per task with **each** model. A task that both models solve 3 of 3 is too easy to show anything, so it's made harder and piloted again (both models). A task that neither model solves at all is made easier. Pilot runs are reported, but not counted in the result.

### The scored runs

For each model, the user's GPU setup is checked first (`lms ps`, `nvidia-smi`): the model on the 4090 alone, at 32,768. Then 10 runs per task with `eval --project … --checker … --n 10`. That's 50 runs per model.

### Reporting

A new section in `MODEL_COMPARISON.md`:

- passes per task and in total, for each model
- what each failed run got wrong (wrong fix, too narrow, edited the tests, gave up), read from the logs
- how confident the result is: with 50 runs each, a difference of about 10 or more passes is unlikely to be chance (a two-sided Fisher exact test is given)
- the log file names, and the commands to reproduce it

## Calls left to the builder

- The exact code of each task project and its hidden tests, within the descriptions above.
- How to harden or ease a task after the pilot runs, as long as both models' pilots are rerun.
- `run_all.sh`'s exact form, as long as it records the model, settings and log names.
