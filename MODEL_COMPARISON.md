# Model comparison: Qwen3.8 27B and Qwen4 35B-A3B

Measured on 2026-12-05 with lesson 11's `eval`, on this repository's capstone task. The question was whether the newer and larger Qwen4 35B-A3B should replace Qwen3.8 27B as the model for this course.

**Short answer:** with Qwen4 loaded entirely onto the RTX 4090, it's the better model on this machine. Both models fixed the bug in all 10 runs, and Qwen4 took about half as long. Two more sets of ten Qwen4 runs, loaded from the LM Studio app with its settings saved, gave the same result: 30 of 30 passed, at 7 to 8 seconds a run. It wrote tokens about twice as fast: 162 a second, against the 27B's 82. Neither used clearly fewer tokens. Splitting Qwen4 across the 4090 and the RTX 2070 SUPER also passed 10 of 10, but was about 30% slower than the 4090 alone. What the split does buy is room: it held a 262,144-token context, against about 60,000 on the 4090 alone. On five harder tasks (see "Harder tasks"), Qwen4 passed 43 of 50 runs and the 27B 39 of 50. That's too close to be sure overall, but Qwen4 never failed the two tasks with a hidden second bug, which the 27B failed 5 times in 20. The course stays on the 27B, because every walkthrough was recorded with it, not because Qwen4 is worse.

For the 27B in LM Studio against the same model in Ollama, see [`SERVER_COMPARISON.md`](SERVER_COMPARISON.md).

**Load Qwen4 with GPU offload at the maximum.** LM Studio's automatic setting kept part of it in system memory, which made it six times slower and led to the opposite conclusion. See "The first attempt" below.

## Results

Ten runs of each model, with the same task, settings and code. Ranges are the lowest and highest of the ten runs.

| Per run | Qwen4 35B-A3B | Qwen3.8 27B |
|---|---|---|
| Passed (visible and hidden tests, tests unchanged) | **10 of 10** | **10 of 10** |
| Requests | 8.4 (6 to 11) | 7.7 (6 to 9) |
| Prompt tokens | 28,894 (15,583 to 50,161) | 26,154 (20,799 to 31,592) |
| Tokens written, thinking included | **911** (536 to 1,260) | 1,151 (1,057 to 1,373) |
| Model time | **7 s** (4 to 10) | 13 s (12 to 15) |
| `read_file` calls | 3.4 (1 to 7) | 4.5 (3 to 9) |

Every run of both models made the complete fix: `<` became `<=` in both `monthly_totals` and `month_summary` in `ledger/report.py`. No run edited the tests.

**Raw speed**, timed separately on the same 400-token answer (`Write about 300 words on rivers.`):

| | Tokens a second |
|---|---|
| Qwen4, all on the 4090 | **162** |
| Qwen3.8 27B, all on the 4090 | 82 |
| Qwen4 split across the 4090 and the 2070 | 116 |
| Qwen4 in Ollama, 16K context, all on the 4090 | 106 |
| Qwen4 in Ollama, 32K context, 39% CPU / 61% GPU | 105 |
| Qwen4 with LM Studio's automatic offload, partly in system memory | 27 |

## What this shows, and what it doesn't

- **Neither model is more reliable on this task.** 10 of 10 is consistent with a true success rate anywhere from about 70% to 100%. The capstone bug is too easy to separate them. Comparing reliability needs a harder task.
- **Qwen4 is about twice as fast.** It's a mixture-of-experts model: it has 35B parameters but uses only about 3B for each token, so each token is cheap to compute. The 27B uses all of its parameters for every token.
- **Neither is clearly more economical.** Qwen4 wrote fewer tokens, but used slightly more prompt tokens, and with a much wider spread: one run used 50,161. In the first attempt below, it used a quarter *fewer* prompt tokens than the 27B. Ten runs aren't enough to tell which is typical.
- **Speed depends on where the model sits.** Qwen4 needs about 23 GB, which is nearly all of the 4090's 24 GB. Any part that doesn't fit runs from system memory and slows everything down.

## Harder tasks

The capstone task is too easy to show which model gets more right, so five harder bug-fixing tasks were written for this, in `model_tests/` (design: `docs/superpowers/specs/2026-12-08-harder-model-comparison-design.md`). Each is a small project with failing visible tests, plus **hidden tests** the agent never sees, which a fix that is wrong or too narrow doesn't pass. A run passes when the visible and hidden tests pass and the tests are unchanged.

Both models ran on the RTX 4090 alone (the 2070 disabled), at 32,768 context, with `AGENT_CONTEXT_WINDOW=32768`, temperature 0.6, top_p 0.95, lesson 11's solution and the same prompts. Each model had 10 runs per task, 50 in all.

| Task | What makes it hard | Qwen3.8 27B | Qwen4 35B-A3B |
|---|---|---|---|
| `six-bugs` | six buggy helpers; the docstrings ask for more than the visible tests check (errors on empty input, punctuation in `slugify`, spaces in `parse_kv`) | **6 of 10** | 4 of 10 |
| `money-rounding` | floats round 2.675 to 2.67; only exact `Decimal` arithmetic passes, discounts included | 10 of 10 | 10 of 10 |
| `month-end-dates` | 31 January + 1 month crashes, and a second, unseen bug gets the year wrong around December | 7 of 10 | **10 of 10** |
| `shared-state` | a mutable default argument, and the same mistake in two other places | 8 of 10 | **10 of 10** |
| `misleading-symptom` | a report test fails, but the bug is in the parser, which must also handle several bank formats | 8 of 10 | **9 of 10** |
| **Total** | | **39 of 50** | **43 of 50** |

**What this shows:**

- **Overall, the difference could be chance.** 43 against 39 out of 50 gives a two-sided Fisher exact p of 0.44. Fifty runs each can't show a gap that small.
- **Where Qwen4 did better, it was looking past the failing test.** On `month-end-dates` and `shared-state`, where a second copy of the bug hides from the visible tests, Qwen4 passed 20 of 20 and the 27B 15 of 20. The 27B's five failures were all the same kind: it fixed the line the test pointed at and stopped. For example, in one `month-end-dates` run the 27B only clamped the day:

  ```python
  day = min(d.day, calendar.monthrange(year, month)[1])
  return date(year, month, day)
  ```

  That passes the visible tests but leaves `year = d.year + total // 12`, which puts 15 November + 1 month in December *next* year. Qwen4 rewrote the year and month arithmetic as well, in every run.
- **Treat that 20 against 15 with care.** Its p of 0.047 comes from picking two tasks out of five after seeing the results, which makes a low p easier to get by chance. It's a pattern worth testing again, not a proven difference.
- **Where the 27B did better, it was following the docstrings.** On `six-bugs`, both models usually fixed what the visible tests showed. The failures were documented details they missed, mostly stripping spaces in `parse_kv` and dropping punctuation in `slugify`. The 27B missed them in 4 runs and Qwen4 in 6.
- **No run edited the tests, and no run read anything outside its own copy.** Every log was checked for paths into `model_tests/` or the repository. Every failure was a fix that passed the visible tests and failed hidden ones.
- **Qwen4 was again about twice as fast:** 13 seconds a run on average, against the 27B's 31.

**How the tasks were tuned.** Before the scored runs, each model had three pilot runs per task.

- **First round:** the 27B passed 12 of 15 and Qwen4 15 of 15. Three tasks both models always solved were made harder: `six-bugs`, `money-rounding` and `misleading-symptom`.
- **Second round, on those three:** the 27B passed 9 of 9 and Qwen4 6 of 9.
- **A correction:** one hidden test in the second round expected a lower-case `dr` suffix, which the docstring didn't mention. It was removed, and the second round was re-scored. The agents never see the hidden tests, so re-scoring is the same as re-running.
- **`money-rounding` stayed as it was** after one round, though both models still solved it every time.

None of the pilot runs count in the table.

**Logs** (in `.agent/logs/`, `-run-00` to `-run-09`, one prefix per task in the order of the table):

- 27B: `20261208-101134`, `-101604`, `-102241`, `-102729`, `-103208`
- Qwen4: `20261208-103759`, `-104042`, `-104248`, `-104557`, `-104722`

The raw output of both scored sets, with every run's result, is in `model_tests/results/`.

**To reproduce:** load a model on the 4090 at 32,768, then run `model_tests/run_all.sh <model> 10 <new folder>`. See `model_tests/README.md`.

## Bad tool calls through LM Studio

Lesson 3's walkthrough ("What LM Studio didn't let through") found that the 27B couldn't send deliberately broken tool calls through LM Studio: an unknown tool, a wrong type or an unknown parameter came out corrected in its raw output. On 2026-12-08 both models got the same six requests, asking for those calls "exactly as written, without correcting it", with the lesson 3 solution's code, and their raw output captured with `lms log stream`.

| Asked for | 27B wrote | Qwen4 wrote | Harness received (both) |
|---|---|---|---|
| `grep` | `<function=search>` | `<function=search>` | `search` |
| `search` with `{}` | an empty `pattern` | an empty `pattern` | `search({"pattern":""})` |
| `"limit": "two"` | `<parameter=limit>2` | `<parameter=limit>2` | `limit: 2` |
| `"lines": 2` | `limit`+`offset`, then `limit`, then only `path` (3 tries) | only `path` (1 try) | never `lines` |
| `list_files` with `""` | `""` | `""` | `Error: ValueError: Unacceptable pattern: ''` |
| `read_file` three times | three times | three times | the third refused by the loop guard |

- **Neither model got a bad call through.** Both write tool calls in the same `<function=...>` / `<parameter=...>` format, and both were corrected in the same way. Qwen4 wrote "Now call 3, passing `"two"` as the string, as written:" and then `<parameter=limit>2`. That points to LM Studio constraining what can be written inside a tool call, not to either model. The mechanism still isn't confirmed.
- **The 27B reported the run accurately; Qwen4 didn't.** Qwen4's final answer said the harness "silently ignored" `lines` and "accepted" `"two"`. Neither ever reached the harness. The 27B said they "couldn't be sent as written". One run each, so this is an example, not a measurement.
- **A request to a model that isn't loaded can be answered by one that is.** The first attempt asked for `qwen/qwen4-35b-a3b` while the 27B was loaded. Qwen4 failed to load (`unable to allocate CUDA0 buffer`), and LM Studio answered with the 27B without an error. Only the reply's `model` field showed it. That run is the 27B row above.

Logs: `solutions/03-when-the-model-gets-it-wrong/.agent/logs/20261208-185434.jsonl` (27B) and `20261208-185717.jsonl` (Qwen4).

## Setup

| | |
|---|---|
| Machine | RTX 4090 (24 GB) and RTX 2070 SUPER (8 GB, disabled in LM Studio), NVIDIA driver 580.196.11, 62 GB RAM |
| Server | LM Studio 0.4.30, GGUF runtime `llama.cpp-linux-x86_64-nvidia-cuda12-avx2@2.86.0` |
| Harness | `solutions/11-capstone` at commit `295d5b8`, Python 3.10.12, `openai` 3.41.0 |
| Sampling | `AGENT_TEMPERATURE=0.6`, `AGENT_TOP_P=0.95` for both (Qwen's recommended values for its thinking models), confirmed in every logged request |
| Context | 32,768 tokens and 4 parallel slots for both |

| Model | File | Loaded with | On the 4090 |
|---|---|---|---|
| `qwen/qwen3.8-27b` | `lmstudio-community/Qwen3.8-27B-GGUF/Qwen3.8-27B-Q4_K_M.gguf` | `-c 32768` | 20,090 MiB, all of it |
| `qwen/qwen4-35b-a3b` | `lmstudio-community/Qwen4-35B-A3B-GGUF/Qwen4-35B-A3B-Q4_K_M.gguf` | `-c 32768 --gpu max` | 22,984 MiB, all of it |

Both files are the same 4-bit quantisation, `Q4_K_M`. The models ran one after the other, each alone on the server.

## The task

The capstone's default: `capstone/buggy_project`, a small finance library, with this task:

> The test suite has a failing test. Find the cause and fix it in the source code. Do not modify the tests.

The bug is a date range whose last day is left out, in two functions. Only one of them has a visible test. `capstone/eval/check.py` scores each run: it runs the visible tests and hidden tests in a sandbox, and fails any run that changed `tests/`.

## Reproducing it

From the repository root. Load one model at a time:

```
lms load qwen/qwen4-35b-a3b -c 32768 --gpu max
AGENT_MODEL=qwen/qwen4-35b-a3b AGENT_TEMPERATURE=0.6 AGENT_TOP_P=0.95 \
  uv run python scripts/run_solution.py solutions/11-capstone eval --n 10

lms unload --all
lms load qwen/qwen3.8-27b -c 32768
AGENT_MODEL=qwen/qwen3.8-27b AGENT_TEMPERATURE=0.6 AGENT_TOP_P=0.95 \
  uv run python scripts/run_solution.py solutions/11-capstone eval --n 10
```

Check with `nvidia-smi` that each model is entirely on the 4090. In the LM Studio app, set Qwen4's GPU Offload to the maximum in its load settings, so it's saved.

Your numbers will differ from run to run. A seed wouldn't make them repeat: each run works in its own folder, and the folder's path is part of the prompt.

## Two more sets, loaded from the app

Qwen4 was then loaded from the LM Studio app, with GPU Offload at the maximum, a 32,768-token context, and **one** slot instead of four. LM Studio saved these as Qwen4's settings, so later loads use them too. It used about 22,760 MiB on the 4090. The sampling settings were the same as before. Two sets of ten runs were made this way, with the model reloaded between them.

| Per run | Qwen4, 1 slot, set 1 | Qwen4, 1 slot, set 2 | Qwen4, 4 slots (the main results) | Qwen3.8 27B |
|---|---|---|---|---|
| Passed | **10 of 10** | **10 of 10** | 10 of 10 | 10 of 10 |
| Requests | 8.1 (7 to 10) | 7.7 (6 to 11) | 8.4 (6 to 11) | 7.7 (6 to 9) |
| Prompt tokens | 26,523 (17,365 to 43,459) | 25,614 (14,316 to 46,546) | 28,894 (15,583 to 50,161) | 26,154 (20,799 to 31,592) |
| Tokens written | 920 (634 to 1,477) | 1,010 (556 to 1,900) | 911 (536 to 1,260) | 1,151 (1,057 to 1,373) |
| Model time | **7.2 s** (5 to 11) | **7.8 s** (5 to 14) | 7.2 s (4 to 10) | 13.0 s (12 to 15) |

The three Qwen4 sets agree. The agent sends one request at a time, so the extra slots made no difference to speed. The prompt tokens average about the same as the 27B's, but vary far more from run to run: Qwen4's ranged from about 14,000 to 50,000, the 27B's from about 21,000 to 32,000. That supports the conclusion that neither model is clearly more economical. The first attempt's lower count looks like the odd one out.

**Loading Qwen4 from the app:** the first attempt from the app, with GPU Offload at the maximum and the app's other settings left as they were, failed. It tried to reserve 6,405 MiB for the conversation cache, and with the whole model on the GPU there wasn't room. The log doesn't record the settings it used, but the load worked once the slots were set to one. `lms load qwen/qwen4-35b-a3b -c 32768 --gpu max`, with four slots sharing one cache, fits too.

## Qwen4 split across both GPUs

The RTX 2070 SUPER is normally disabled in LM Studio for this course. For this test it was switched on, with LM Studio's GPU split set to "evenly", and Qwen4 was loaded with its saved settings (GPU Offload at the maximum, 32,768 context, one slot). LM Studio then put about 18,700 MiB on the 4090 and about 4,700 MiB on the 2070 (5,000 MiB in use there, of which about 350 MiB is the desktop), even though the whole model fits on the 4090. The sampling settings were the same as before.

| Per run | Qwen4, 4090 + 2070 | Qwen4, 4090 alone (1 slot, set 2) | Qwen3.8 27B |
|---|---|---|---|
| Passed | **10 of 10** | 10 of 10 | 10 of 10 |
| Requests | 7.9 (6 to 10) | 7.7 (6 to 11) | 7.7 (6 to 9) |
| Prompt tokens | 25,724 (13,608 to 42,690) | 25,614 (14,316 to 46,546) | 26,154 (20,799 to 31,592) |
| Tokens written | 1,063 (580 to 1,886) | 1,010 (556 to 1,900) | 1,151 (1,057 to 1,373) |
| Model time | 11.1 s (6 to 19) | **7.8 s** (5 to 14) | 13.0 s (12 to 15) |
| Speed (400 tokens, rivers prompt) | 116 tokens/s | 162 tokens/s | 82 tokens/s |

- **The split costs speed and buys nothing here.** Each token passes through every layer in turn, and the layers on the 2070 run at its speed. Its memory bandwidth is less than half the 4090's, so the whole model slows down. Measured over the eval, it wrote 96 tokens per second of model time, against 129 to 130 on the 4090 alone.
- **It's still much faster than spilling into system memory** (27 tokens a second).
- **The model behaved the same.** Pass rate, requests and token use match the 4090-alone sets. Only the speed differs.
- **A split is worth it only for room**, such as a context too long for the 4090 alone. Then the 2070's extra 8 GB is faster than system memory. See the next section.

A first split set was run by mistake without the temperature and top_p settings, so it used LM Studio's defaults. It also passed 10 of 10, in 8.8 s a run on average, but it isn't comparable and is left out of the table. Its logs are `.agent/logs/20261205-134803-run-NN.jsonl`.

## The largest context

Qwen4's conversation cache is small for its size: each extra 32,768 tokens of context adds only about 1.1 GiB. LM Studio's estimates (`lms load qwen/qwen4-35b-a3b --estimate-only -c N --parallel 1 --gpu max`, which loads nothing) were:

| Context | Estimated GPU memory |
|---|---|
| 32,768 | 23.05 GiB |
| 65,536 | 24.12 GiB |
| 131,072 | 26.28 GiB |
| 196,608 | 28.43 GiB |
| 262,144 | 30.58 GiB |
| 524,288 | 39.18 GiB |

The estimate at 32,768 matches the memory actually used. LM Studio says "may be loaded" for every size, even 524,288, because it's allowed to spill into system memory. That message doesn't mean the model fits on the GPUs.

**On the 4090 alone** (24 GiB), the limit is therefore about 60,000 tokens: 65,536 already needs a little more than the card has.

**Split across the 4090 and the 2070**, Qwen4 was loaded with one slot and GPU offload at the maximum at two sizes:

| Context | 2070 used (of 8,192 MiB) | 4090 used (of 24,564 MiB) | Load time | Answers |
|---|---|---|---|---|
| 32,768 | 5,042 MiB | 18,705 MiB | 49 s (first load) | yes |
| 196,608 | 6,355 MiB | 22,243 MiB | 7 s | yes |
| **262,144** | **6,848 MiB** | **23,695 MiB** | 7 s | yes |

All of it stayed on the GPUs each time. The 2070's figures include about 350 MiB for the desktop.

**A full prompt works.** At 262,144, a single prompt of **203,335 tokens** (9,000 lines of filler with one code word halfway through) was read in **88 seconds**, about 2,300 tokens a second, and the model answered with the right code word. GPU memory barely moved during the request, because llama.cpp reserves the whole cache at load time: if a size loads, it should run.

**262,144 is the practical maximum for this setup.** It leaves about 0.9 GB free on the 4090 and 1.3 GB on the 2070, and the next 32,768 tokens would need about 1.1 GiB more.

Two things to keep in mind:

- **Set the harness to match.** With a bigger window, set `AGENT_CONTEXT_WINDOW` to the same number, otherwise lesson 8's trimming still works to 32,768.
- **A full window is slow to read.** An agent request near 200,000 tokens waits about 90 seconds before the first token, against well under a second at the sizes this course uses.

**The eval at 262,144.** Ten runs with Qwen4 split across both cards, loaded at 262,144, with `AGENT_CONTEXT_WINDOW=262144` and the same sampling settings as the other sets:

| Per run | Split, 262,144 window | Split, 32,768 window | 4090 alone, 32,768 window (1 slot, set 2) |
|---|---|---|---|
| Passed | **10 of 10** | 10 of 10 | 10 of 10 |
| Requests | 8.3 (6 to 12) | 7.9 (6 to 10) | 7.7 (6 to 11) |
| Prompt tokens | 28,941 (15,481 to 53,645) | 25,724 (13,608 to 42,690) | 25,614 (14,316 to 46,546) |
| Tokens written | 945 (621 to 1,513) | 1,063 (580 to 1,886) | 1,010 (556 to 1,900) |
| Model time | 10.1 s (7 to 15) | 11.1 s (6 to 19) | **7.8 s** (5 to 14) |

**The bigger window made no difference to this task.** The largest single request in any run was 6,266 tokens, less than a fifth of 32,768, so nothing was trimmed with either window. The differences in time and tokens are within the normal run-to-run spread, and the larger reserved cache didn't slow down short requests. A bigger window would only matter for a task whose history grows past what lesson 8's trimming allows at 32,768, and the capstone task is too small to show that.

## Qwen4 in Ollama

The same file, `qwen4:latest` (`Q4_K_M`), also runs in Ollama 0.40.21. This machine's Ollama loads models with a 16,384-token context by default (`OLLAMA_CONTEXT_LENGTH=16384`), so it was also tried at 32,768, set with `"options": {"num_ctx": 32768}` on Ollama's own API:

| | Ollama at 16,384 | Ollama at 32,768 |
|---|---|---|
| Size, from `ollama ps` | 22 GB | 36 GB |
| Where it runs, from `ollama ps` | 100% GPU | 39% CPU / 61% GPU |
| On the 4090 | 23,044 MiB | 23,526 MiB |
| Speed, request to reply | 106 tokens/s | 105 tokens/s |

- **Ollama's estimate of the memory it needs jumped from 22 GB to 36 GB** when the context doubled. That's far more than the extra cache should take: LM Studio fits the same file on the 4090 at 32,768, with room to spare. So Ollama filled the 4090 and placed the rest on the CPU. Why its estimate grows that much wasn't established. It may reserve memory for the vision add-on or for working space.
- **Yet it was no slower.** If 39% of the model were really computed on the CPU, a large drop would be expected, as LM Studio's automatic setting showed (27 tokens a second). So "39% CPU" may overstate what actually runs there. That wasn't confirmed either.
- **LM Studio was faster** at the same 32,768 context, with everything on the 4090: 155 to 163 tokens a second.

The agent wasn't run against Ollama, so there are no eval results for it. The agent's requests don't set a context size, so to give it 32,768 tokens with Ollama, set `OLLAMA_CONTEXT_LENGTH=32768` in the Ollama service's environment.

## The first attempt

The first ten Qwen4 runs used LM Studio's automatic GPU offload. LM Studio had no saved settings for this new model, and its estimate of the memory needed came to almost exactly the 4090's size. So it put only 15.3 GB on the GPU, and kept the rest in system memory:

| Per run | Qwen4, partly in system memory | Qwen4, all on the 4090 |
|---|---|---|
| Passed | 10 of 10 | 10 of 10 |
| Requests | 7.1 (6 to 8) | 8.4 (6 to 11) |
| Prompt tokens | 19,676 (13,402 to 27,211) | 28,894 (15,583 to 50,161) |
| Tokens written | 693 (528 to 937) | 911 (536 to 1,260) |
| Model time | 35 s (26 to 45) | 7 s (4 to 10) |

The first version of this document compared those runs with the 27B and concluded that Qwen4 was 2.6 times slower. That was LM Studio's setting, not the model.

The two Qwen4 sets also differ in tokens, which they shouldn't: where the model sits doesn't change what it writes. Small differences in calculation between GPU and CPU may have sent the runs down different routes, or it's chance. Ten runs can't tell those apart.

### Why LM Studio didn't put it all on the GPU

**It had to guess.** Without a saved GPU Offload setting, LM Studio works out for itself how much of a model to put on the GPU. Qwen4 was new, so there was no saved setting for it in LM Studio's per-model settings. There is one for the 27B.

**Its estimate was close to the card's size.** LM Studio's log records the estimate it made just before loading:

| | |
|---|---|
| Model weights | 23.6 GB |
| Context (32K, 4 slots) | 1.2 GB |
| **Total on the GPU** | **24.7 GB** (about 23,600 MiB) |
| The 4090's memory | 24,564 MiB |

That leaves under 1,000 MiB spare. The estimate was accurate: fully loaded, Qwen4 used 22,984 MiB. But a model that nearly fills the card risks failing to load, or running out of memory partway through a request. The automatic setting seems to keep a safety margin, so it put about 15 GB on the GPU and the rest in system memory. LM Studio's exact rule isn't documented anywhere this comparison found, so the margin is inferred from what it did.

**The 27B never has this problem.** It needs about 20 GB, which leaves plenty of room, so the automatic setting puts all of it on the GPU.

**The 2070 didn't take the rest, because it's disabled in LM Studio.** That's deliberate: this course keeps its models on the 4090. With the 2070 enabled, LM Studio would probably have put the overflow there instead of in system memory, as it once did with the 27B. That would have been faster than system memory, but slower than everything on the 4090.

**Ollama got it right because it asked for less.** By default it loaded Qwen4 with a 16K context and one request slot, so it needed less memory and all of it fitted. With `--gpu max`, LM Studio fits it even at 32K and 4 slots, with a little under 1.6 GB to spare.

**To make the setting stick,** set Qwen4's GPU Offload to the maximum in its load settings in the LM Studio app, which saves it for that model. Or load it with `lms load qwen/qwen4-35b-a3b --gpu max`.

## Every run

The request logs are in `.agent/logs/`, which git ignores: `20261205-105312-run-NN.jsonl` for Qwen4 on the 4090, `20261205-111110-run-NN.jsonl` and `20261205-112110-run-NN.jsonl` for the two one-slot sets, `20261205-134959-run-NN.jsonl` for the split across both GPUs, `20261205-140524-run-NN.jsonl` for the split at 262,144, `20261205-094346-run-NN.jsonl` for the 27B, and `20261205-093717-run-NN.jsonl` for the first attempt.

**Qwen4 35B-A3B, all on the 4090**

| Run | Result | Requests | Prompt tokens | Tokens written | Seconds |
|---|---|---|---|---|---|
| 0 | pass | 9 | 28,369 | 999 | 8 |
| 1 | pass | 7 | 19,236 | 651 | 5 |
| 2 | pass | 11 | 50,161 | 1,260 | 10 |
| 3 | pass | 6 | 15,583 | 536 | 4 |
| 4 | pass | 9 | 33,619 | 1,218 | 9 |
| 5 | pass | 9 | 29,476 | 888 | 7 |
| 6 | pass | 8 | 29,499 | 970 | 7 |
| 7 | pass | 9 | 30,524 | 966 | 8 |
| 8 | pass | 9 | 30,598 | 896 | 7 |
| 9 | pass | 7 | 21,879 | 722 | 6 |

**Qwen4 35B-A3B, all on the 4090, one slot, set 1**

| Run | Result | Requests | Prompt tokens | Tokens written | Seconds |
|---|---|---|---|---|---|
| 0 | pass | 7 | 19,593 | 771 | 6 |
| 1 | pass | 9 | 32,076 | 950 | 8 |
| 2 | pass | 9 | 32,531 | 973 | 8 |
| 3 | pass | 8 | 24,180 | 923 | 7 |
| 4 | pass | 7 | 19,787 | 659 | 5 |
| 5 | pass | 10 | 43,459 | 1,477 | 11 |
| 6 | pass | 7 | 17,365 | 634 | 5 |
| 7 | pass | 8 | 28,461 | 1,312 | 10 |
| 8 | pass | 7 | 20,846 | 718 | 6 |
| 9 | pass | 9 | 26,927 | 783 | 6 |

**Qwen4 35B-A3B, all on the 4090, one slot, set 2**

| Run | Result | Requests | Prompt tokens | Tokens written | Seconds |
|---|---|---|---|---|---|
| 0 | pass | 6 | 14,316 | 556 | 5 |
| 1 | pass | 11 | 46,546 | 1,339 | 10 |
| 2 | pass | 8 | 25,245 | 1,061 | 8 |
| 3 | pass | 8 | 27,967 | 1,247 | 9 |
| 4 | pass | 7 | 18,456 | 581 | 5 |
| 5 | pass | 8 | 22,185 | 713 | 6 |
| 6 | pass | 7 | 20,854 | 994 | 7 |
| 7 | pass | 8 | 27,443 | 1,136 | 9 |
| 8 | pass | 8 | 37,750 | 1,900 | 14 |
| 9 | pass | 6 | 15,373 | 572 | 5 |

**Qwen4 35B-A3B, split across the 4090 and the 2070, 32,768 window**

| Run | Result | Requests | Prompt tokens | Tokens written | Seconds |
|---|---|---|---|---|---|
| 0 | pass | 9 | 31,874 | 1,232 | 12 |
| 1 | pass | 6 | 13,608 | 620 | 6 |
| 2 | pass | 10 | 42,690 | 1,713 | 17 |
| 3 | pass | 6 | 14,296 | 580 | 6 |
| 4 | pass | 10 | 34,459 | 1,500 | 15 |
| 5 | pass | 8 | 29,846 | 1,886 | 19 |
| 6 | pass | 7 | 18,315 | 748 | 8 |
| 7 | pass | 9 | 29,051 | 859 | 10 |
| 8 | pass | 7 | 21,694 | 709 | 8 |
| 9 | pass | 7 | 21,408 | 786 | 9 |

**Qwen4 35B-A3B, split across the 4090 and the 2070, 262,144 window**

| Run | Result | Requests | Prompt tokens | Tokens written | Seconds |
|---|---|---|---|---|---|
| 0 | pass | 9 | 31,747 | 941 | 12 |
| 1 | pass | 10 | 45,432 | 968 | 10 |
| 2 | pass | 8 | 24,427 | 856 | 9 |
| 3 | pass | 7 | 18,463 | 621 | 7 |
| 4 | pass | 6 | 15,481 | 695 | 7 |
| 5 | pass | 7 | 22,330 | 1,055 | 11 |
| 6 | pass | 7 | 21,899 | 869 | 9 |
| 7 | pass | 7 | 20,930 | 968 | 10 |
| 8 | pass | 10 | 35,057 | 963 | 10 |
| 9 | pass | 12 | 53,645 | 1,513 | 15 |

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

**Qwen4 35B-A3B, first attempt, partly in system memory**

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

Seconds here are the sum of the model requests' times, from the logs. The `eval` table's own `secs` column also counts the time spent running tools, so it's a second or two higher.

## Earlier on the same day

A three-run eval of each model, before these, used the servers' default sampling settings, with Qwen4 partly in system memory. Both passed 3 of 3: the 27B averaged 7.3 requests and 13 s, and Qwen4 6.7 requests and 37 s.
