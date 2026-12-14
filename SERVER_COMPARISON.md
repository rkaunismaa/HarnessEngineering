# Server comparison: Qwen3.8 27B in LM Studio and in Ollama

Measured on 2026-12-14. The question was whether the 27B behaves differently in Ollama (`qwen3.8:27b`) than in LM Studio (`qwen/qwen3.8-27b`), the server this course uses. [`MODEL_COMPARISON.md`](MODEL_COMPARISON.md) compares two *models*; this compares two *servers* running the same one.

**Short answer:** with the same settings, they perform the same. On the five harder tasks in `model_tests/`, ten runs each, Ollama passed 35 of 50 and LM Studio 34 of 50, at the same speed and token cost. The model files are the same checkpoint, and the two servers build almost exactly the same prompt. What differs is their **defaults**. Ollama thinks at medium effort and, on this machine, uses a 16,384-token context. LM Studio thinks at xhigh and uses 32,768. Left at their defaults, the two would not be a fair comparison.

## The model files

| | LM Studio | Ollama |
|---|---|---|
| File | `lmstudio-community/Qwen3.8-27B-GGUF`, `Qwen3.8-27B-Q4_K_M.gguf` | `qwen3.8:27b`, blob `sha256-f5f1dd89...` |
| Size | 16,810,714,336 bytes | 16,810,714,464 bytes |
| Quantization | `Q4_K_M` | `Q4_K_M` |
| Tensors | 866 | 866, same names, types and shapes |
| Vision add-on | BF16, 931,145,856 bytes | BF16, 931,146,016 bytes, same tensors |

- **The extra 128 bytes are labels.** Ollama's copy adds `general.license`, `general.tags` and `general.version` (`0814`), and names the model `Qwen3.8 27B 0814` where LM Studio's says `Qwen_Qwen3.8 27B`.
- **The weights differ only by rounding.** 8,189,735 of 16,799,719,424 weight bytes differ, 0.049%. Of the 360 full-precision tensors, 48 differ: one small tensor in each of the model's 48 linear-attention layers, by at most about one part in ten million. The quantized tensors differ in a few bytes each. That's the pattern of the same checkpoint converted twice, with slightly different versions of llama.cpp. A different checkpoint would differ almost everywhere.
- **Both files carry the same chat template** (8,952 characters). LM Studio uses it. Ollama ignores it and uses its own built-in code (next section).

## How each server runs it

| | LM Studio 0.4.30 | Ollama 0.40.21 |
|---|---|---|
| Engine | llama.cpp, LM Studio's CUDA 12 runtime 2.86.1 | llama.cpp's `llama-server`, started by Ollama with `--no-jinja` |
| Prompt formatting | the Jinja chat template in the file | Ollama's own `qwen3.8` renderer and `qwen3.5` parser, written in Go |
| Default reasoning effort | **xhigh** | **medium** |
| Reasoning efforts accepted | `low`, `medium`, `xhigh` (anything else means xhigh) | `low`, `medium`, `xhigh` (anything else, including `high`, means medium) |
| Default context on this machine | 32,768 (saved in LM Studio) | 16,384 (`OLLAMA_CONTEXT_LENGTH` in the Ollama service) |
| Default sampling | temperature 1, top_k 20, top_p 0.95, min_p 0 | the same |
| Request slots | 4, sharing one 32,768-token cache | 1 |

Reasoning effort changes the prompt itself. At xhigh, the chat template starts the system message with "Reasoning effort is set to xhigh. Please think carefully through the task, validate key assumptions, consider plausible alternatives, and prioritize correctness, consistency, and clarity in the final answer." At low, it asks for brief thinking. At medium, it adds nothing. Both servers can be given an effort per request with `"reasoning_effort"`.

## The prompts they build

The same request was sent to both servers, and the prompt each built was compared: LM Studio's from `lms log stream`, Ollama's by its length in characters (from its debug log) and its token count.

- **A simple question:** identical at every effort. Low, medium and xhigh came to 278, 140 and 349 characters and 59, 33 and 71 tokens on both servers. At medium, with the same seed, both replies were also the same length, 39 tokens.
- **A real agent request** (lesson 4's final request: six tools, 12 messages): the same length in characters, 6,868 at xhigh, but **5 tokens fewer in Ollama** (1,687 against 1,692). Sending the conversation one message at a time showed the difference was in the tool list. Ollama writes each tool's `"required"` list before its `"properties"`; LM Studio's template writes it after. Rendering the template with that one change reproduced Ollama's count exactly. The rest of the conversation, including tool calls and tool results, came out the same.

One more difference appeared only when a request ends with an assistant message, which the harness never sends, so it doesn't affect the course.

## A fair test

Each server got the same conditions, one at a time, on the same day:

- **GPU:** the RTX 4090 alone. The 27B fits entirely on it in both: 20,090 MiB in LM Studio, 19,632 MiB in Ollama.
- **Context:** 32,768 tokens. For Ollama, a private copy of the server was started for the test, so the Ollama service wasn't changed (see "Reproducing it").
- **Sampling:** temperature 0.6 and top_p 0.95, as in `MODEL_COMPARISON.md`, confirmed in every logged request.
- **Reasoning effort:** xhigh, the effort every walkthrough in this course was recorded with. The harness has no setting for it, so [`scripts/effort_proxy.py`](scripts/effort_proxy.py) sat between the harness and each server and added `"reasoning_effort": "xhigh"` to every request.
- **Tasks:** the five tasks in `model_tests/`, ten runs each, through lesson 11's `eval`.

## Results

| Task | Ollama | LM Studio |
|---|---|---|
| six-bugs | 3 | 3 |
| money-rounding | 9 | 9 |
| month-end-dates | 6 | 2 |
| shared-state | 7 | 10 |
| misleading-symptom | 10 | 10 |
| **Passed** | **35 of 50** | **34 of 50** |

| Per run, average | Ollama | LM Studio |
|---|---|---|
| Requests | 7.6 | 7.3 |
| Prompt tokens | 23,405 | 22,072 |
| Tokens written | 3,571 | 3,219 |
| Model time | 32.1 s | 30.8 s |

Speed, timed with the same 400-token request as in `MODEL_COMPARISON.md` (the average of three runs after one warm-up): **83 tokens a second in Ollama, 80 in LM Studio.**

**What this shows:**

- **No difference between the servers.** The totals are one apart. The two tasks where they differ go in opposite directions, and neither difference is significant (two-sided Fisher exact test: p = 0.17 for month-end, p = 0.21 for shared-state, p = 1.0 overall).
- **The same speed and cost.** Every average is within a few percent.
- **Runs vary more than servers do.** On 2026-12-08, LM Studio's 27B passed 39 of 50 on the same tasks, including 7 of 10 on month-end, against 2 of 10 today. That spread is bigger than anything separating the two servers.

**What it doesn't show:** how the servers compare at their own defaults (medium against xhigh, 16,384 against 32,768), at other efforts, or with other models. It's one day's runs, 50 per server.

## Practical points

- **To match the course in Ollama,** give it a 32,768-token context and xhigh effort. The harness can't send an effort, so use the proxy, or accept medium. Don't ask for `"high"`: Ollama treats it as medium.
- **Ollama's first request after loading was slow** in this test: 12 seconds to read a 21-token prompt. Later requests were normal.
- **The two servers can't share the 4090.** The 27B takes about 20 GB in either, so unload one before loading the other.

## Reproducing it

From the repository root, with nothing loaded on the 4090.

**Ollama.** Start a private Ollama on port 11500 that reads the service's models, with a 32,768 context, then the proxy:

```
OLLAMA_HOST=127.0.0.1:11500 OLLAMA_MODELS=/usr/share/ollama/.ollama/models OLLAMA_NOPRUNE=1 \
  CUDA_VISIBLE_DEVICES=0 OLLAMA_CONTEXT_LENGTH=32768 OLLAMA_FLASH_ATTENTION=1 ollama serve &
python3 scripts/effort_proxy.py 11600 11500 xhigh &
AGENT_BASE_URL=http://127.0.0.1:11600/v1 model_tests/run_all.sh qwen3.8:27b 10 /tmp/eval-ollama
```

Then stop the model with `OLLAMA_HOST=127.0.0.1:11500 ollama stop qwen3.8:27b`, and stop that `ollama serve` and the proxy. `CUDA_VISIBLE_DEVICES=0` is the 4090 here, as in the Ollama service. Adding `OLLAMA_DEBUG=2` logs each prompt's length (`prompt_len=`).

**LM Studio:**

```
lms load qwen/qwen3.8-27b -y
python3 scripts/effort_proxy.py 11601 1234 xhigh &
AGENT_BASE_URL=http://127.0.0.1:11601/v1 model_tests/run_all.sh qwen/qwen3.8-27b 10 /tmp/eval-lmstudio
```

The raw results are in `model_tests/results/2026-12-14-qwen3.8-27b-ollama.txt` and `model_tests/results/2026-12-14-qwen3.8-27b-lmstudio.txt`. The request logs they name, `.agent/logs/20261214-*-run-NN.jsonl`, are only on the machine that ran them. The working-copy folders in them were temporary.
