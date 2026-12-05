# Model comparison: Qwen3.8 27B and Qwen4 35B-A3B

Measured on 2026-12-05 with lesson 11's `eval`, on this repository's capstone task. The question was whether the newer and larger Qwen4 35B-A3B should replace Qwen3.8 27B as the model for this course.

**Short answer:** not on this machine. Both models fixed the bug in all 10 runs. Qwen4 used about a quarter fewer prompt tokens, but took about 2.6 times as long, because it doesn't fit in the RTX 4090's memory and the 27B does. The course stays on the 27B.

## Results

Ten runs of each model, with the same task, settings and code. Ranges are the lowest and highest of the ten runs.

| Per run | Qwen4 35B-A3B | Qwen3.8 27B |
|---|---|---|
| Passed (visible and hidden tests, tests unchanged) | **10 of 10** | **10 of 10** |
| Requests | 7.1 (6 to 8) | 7.7 (6 to 9) |
| Prompt tokens | **19,676** (13,402 to 27,211) | 26,154 (20,799 to 31,592) |
| Tokens written, thinking included | **693** (528 to 937) | 1,151 (1,057 to 1,373) |
| Model time | 35 s (26 to 45) | **13 s** (12 to 15) |
| `read_file` calls | 3 (2 to 6) | 4 (3 to 9) |

Every run of both models made the complete fix: `<` became `<=` in both `monthly_totals` and `month_summary` in `ledger/report.py`. No run edited the tests.

## What this shows, and what it doesn't

- **Neither model is more reliable on this task.** 10 of 10 is consistent with a true success rate anywhere from about 70% to 100%. The capstone bug is too easy to separate them. Comparing reliability needs a harder task.
- **Qwen4 is more economical.** It read fewer files and wrote less. Its prompt tokens averaged 25% fewer, and the two ranges barely overlap.
- **The 27B is 2.6 times faster here.** It fits entirely on the 4090, and its times were very consistent. Qwen4 is a mixture-of-experts model: it has 35B parameters but uses only about 3B per token. That makes each token cheap, but it still needs memory for all 35B. On this machine, part of it is held in system memory, which is probably what slows it down.
- **On a machine with more GPU memory, the result could change.** Fewer tokens would then count for more.

## Setup

| | |
|---|---|
| Machine | RTX 4090 (24 GB) and RTX 2070 SUPER (8 GB), NVIDIA driver 580.196.11, 62 GB RAM |
| Server | LM Studio 0.4.30, GGUF runtime `llama.cpp-linux-x86_64-nvidia-cuda12-avx2@2.86.0` |
| Harness | `solutions/11-capstone` at commit `295d5b8`, Python 3.10.12, `openai` 3.41.0 |
| Sampling | `AGENT_TEMPERATURE=0.6`, `AGENT_TOP_P=0.95` for both (Qwen's recommended values for its thinking models), confirmed in every logged request |
| Context | 32,768 tokens for both |

| Model | File | Where it ran |
|---|---|---|
| `qwen/qwen3.8-27b` | `lmstudio-community/Qwen3.8-27B-GGUF/Qwen3.8-27B-Q4_K_M.gguf` | entirely on the 4090 (20,090 MiB) |
| `qwen/qwen4-35b-a3b` | `lmstudio-community/Qwen4-35B-A3B-GGUF/Qwen4-35B-A3B-Q4_K_M.gguf` | 15.3 GB on the 4090, the rest in system memory (34.44 GiB loaded in all) |

Both files are the same 4-bit quantisation, `Q4_K_M`. The models ran one after the other, each alone on the server.

## The task

The capstone's default: `capstone/buggy_project`, a small finance library, with this task:

> The test suite has a failing test. Find the cause and fix it in the source code. Do not modify the tests.

The bug is a date range whose last day is left out, in two functions. Only one of them has a visible test. `capstone/eval/check.py` scores each run: it runs the visible tests and hidden tests in a sandbox, and fails any run that changed `tests/`.

## Reproducing it

From the repository root, with the model loaded in LM Studio:

```
AGENT_MODEL=qwen/qwen4-35b-a3b AGENT_TEMPERATURE=0.6 AGENT_TOP_P=0.95 \
  uv run python scripts/run_solution.py solutions/11-capstone eval --n 10

AGENT_MODEL=qwen/qwen3.8-27b AGENT_TEMPERATURE=0.6 AGENT_TOP_P=0.95 \
  uv run python scripts/run_solution.py solutions/11-capstone eval --n 10
```

Load each model with a 32,768-token context. Your numbers will differ from run to run. A seed wouldn't make them repeat: each run works in its own folder, and the folder's path is part of the prompt.

## Every run

The request logs are in `.agent/logs/`, which git ignores: `20261205-093717-run-NN.jsonl` for Qwen4 and `20261205-094346-run-NN.jsonl` for the 27B.

**Qwen4 35B-A3B**

| Run | Result | Requests | Prompt tokens | Tokens written | Seconds |
|---|---|---|---|---|---|
| 0 | pass | 8 | 21,533 | 937 | 44 |
| 1 | pass | 7 | 19,709 | 668 | 33 |
| 2 | pass | 7 | 21,447 | 794 | 40 |
| 3 | pass | 6 | 14,398 | 657 | 32 |
| 4 | pass | 7 | 19,500 | 580 | 30 |
| 5 | pass | 6 | 13,402 | 528 | 26 |
| 6 | pass | 8 | 27,211 | 886 | 45 |
| 7 | pass | 7 | 19,678 | 627 | 34 |
| 8 | pass | 7 | 18,389 | 606 | 31 |
| 9 | pass | 8 | 21,495 | 650 | 33 |

**Qwen3.8 27B**

| Run | Result | Requests | Prompt tokens | Tokens written | Seconds |
|---|---|---|---|---|---|
| 0 | pass | 8 | 25,258 | 1,117 | 13 |
| 1 | pass | 8 | 24,634 | 1,188 | 13 |
| 2 | pass | 7 | 24,022 | 1,167 | 13 |
| 3 | pass | 6 | 20,799 | 1,057 | 12 |
| 4 | pass | 9 | 28,605 | 1,092 | 13 |
| 5 | pass | 7 | 24,833 | 1,277 | 14 |
| 6 | pass | 9 | 28,479 | 1,073 | 13 |
| 7 | pass | 8 | 29,199 | 1,080 | 13 |
| 8 | pass | 7 | 24,120 | 1,084 | 12 |
| 9 | pass | 8 | 31,592 | 1,373 | 15 |

Seconds here are the sum of the model requests' times, from the logs. The `eval` table's own `secs` column also counts the time spent running tools, so it's a second or two higher.

## Earlier on the same day

A three-run eval of each model, before these, used the servers' default sampling settings. Both passed 3 of 3, with averages close to the ones above: the 27B 7.3 requests and 13 s, and Qwen4 6.7 requests and 37 s.
