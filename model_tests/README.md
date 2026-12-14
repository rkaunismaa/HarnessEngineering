# Harder model tests

Five small bug-fixing tasks for comparing models as the course's agent. They're harder than the capstone task: each has hidden tests that a fix which is wrong, or too narrow, doesn't pass. The design is in `docs/superpowers/specs/2026-12-08-harder-model-comparison-design.md`, and the results are in the "Harder tasks" section of `MODEL_COMPARISON.md`.

| Task | What's wrong | What the hidden tests catch |
|---|---|---|
| `six-bugs` | lesson 9's six buggy helpers | fixes that only satisfy the visible examples |
| `money-rounding` | floats and `round()` give 2.675 → 2.67 | quick float patches instead of exact decimal arithmetic |
| `month-end-dates` | 31 January + 1 month crashes | a second, unseen bug in the year arithmetic |
| `shared-state` | a mutable default argument | the same mistake in other places |
| `misleading-symptom` | a report total is wrong | a fix in the report instead of the parser |

Each task folder holds:

- `project/`: what the agent gets a copy of
- `hidden_tests/`: never copied, so the agent doesn't see them
- `check.py`: points the shared checker, `model_tests/check.py`, at those hidden tests
- `task.txt`: the prompt

A run passes when the visible and hidden tests pass and `tests/` is unchanged. All of these tests run inside bubblewrap.

## Results

The first comparison, on 2026-12-08, is written up in the "Harder tasks" section of `MODEL_COMPARISON.md`. The raw output of its scored runs is kept in `results/`:

- `results/2026-12-08-qwen3.8-27b.txt`: 39 of 50 passed
- `results/2026-12-08-qwen4-35b-a3b.txt`: 43 of 50 passed

The same tasks were then used on 2026-12-14 to compare the 27B in LM Studio with the same model in Ollama, written up in [`SERVER_COMPARISON.md`](../SERVER_COMPARISON.md):

- `results/2026-12-14-qwen3.8-27b-ollama.txt`: 35 of 50 passed
- `results/2026-12-14-qwen3.8-27b-lmstudio.txt`: 34 of 50 passed

Each file is the `summary.txt` that `run_all.sh` wrote. It has the model, settings and GPU placement, then every run's result, request count, tokens, time and log name. A few details in them are only for the original runs:

- In the 2026-12-08 files, the `commit:` line, `bea5c8b`, is the commit the runs started from. The tasks themselves weren't committed until `f5013c8`, and they didn't change in between.
- The "Working copies" folders were temporary and are gone.
- The logs they name are in `.agent/logs/`, which git ignores, so they exist only on the machine that ran them.

## Running them

Load the model in LM Studio, entirely on the RTX 4090, at 32,768 context. Then, from the repository root:

```
model_tests/run_all.sh qwen/qwen4-35b-a3b 10 /tmp/model-tests-qwen4
```

This runs lesson 11's `eval` once per task with `AGENT_CONTEXT_WINDOW=32768`, `AGENT_TEMPERATURE=0.6` and `AGENT_TOP_P=0.95`. It writes `summary.txt` in the output folder, recording the model, settings, commit and GPU placement, plus each task's results. The request logs go to `.agent/logs/`.

The checker's own tests run with `uv run pytest model_tests -q`. The task projects aren't collected, because they fail on purpose.

To run only some tasks, set `MODEL_TESTS_TASKS`, for example `MODEL_TESTS_TASKS="six-bugs shared-state"`.

The correct fixes aren't in the repository, so an agent can't find them. The hidden tests are, though, and the agent's sandbox can read the whole filesystem. No model has gone looking so far, but check the logs for paths into `model_tests/` if a result looks too good.
