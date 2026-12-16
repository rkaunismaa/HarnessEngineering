# Walkthrough: one `ask`, through the lesson 2 code

This page follows one command from the moment you press Enter to the moment the answer is printed:

```
uv run python -m agent ask "Which files use compute_invoice_total, and what does calc.py print when you run it?" --root /tmp/scratch2
```

It assumes the lesson 2 reference solution (this folder's `agent/` package) is the `agent/` package being run. At each step it shows the code that runs, explains why that code is written the way it is, and shows the program's state afterwards. For every request to the model, it shows four things in full:

1. The JSON the harness sends.
2. The text LM Studio's chat template turns it into, which is what the model actually reads.
3. The text the model writes back.
4. The JSON LM Studio makes of that text.

Every request, reply, id, token count and timing below comes from one real run on 2026-11-28, against `qwen/qwen3.8-27b` in LM Studio. The rendered prompts and the model's raw output come from the same run, captured with `lms log stream`. Your own run will differ: different ids and wording, and possibly a different route to the answer. The model chooses its own tool calls, and a run on the same question can use fewer requests or more.

This page builds on the [lesson 1 walkthrough](../01-the-loop/walkthrough.md). Lesson 2 doesn't change the loop at all, so the parts that work exactly as in lesson 1 (starting Python, `argparse`, the config, the client, the log) are summarised here with a link back. The new parts are the four tools, the output cap (a limit on how long a tool result sent to the model can be) and the "Run this command?" question, and they're shown in full. This run is also the first where the model asks for **two tools in one reply**.

## Running it yourself

The practice project is lesson 2's `scratch` fixture:

```
uv run python scripts/make_fixture.py scratch /tmp/scratch2
```

It holds five small files:

```
/tmp/scratch2/app/billing.py    def compute_invoice_total(items):
                                    return sum(items)
/tmp/scratch2/app/main.py       from app.billing import compute_invoice_total
                                print(compute_invoice_total([1]))
/tmp/scratch2/app/util.py       def helper():
                                    return 1
/tmp/scratch2/calc.py           def total(items):
                                    return sum(items)

                                print(total([1, 2]))
                                print(total([3]))
/tmp/scratch2/notes.txt         alpha / beta / gamma, one per line
```

Then, as in lesson 1, there are two ways to run this code:

- **It's your `agent/`**, because you've written lesson 2 yourself or copied this solution into it: run the command from the repository root.
- **Leave your `agent/` alone**: `cd solutions/02-tools` and run the same command there. `python -m agent` imports the `agent` package from the folder you're in. That's how the run on this page was made, so its log is in `solutions/02-tools/.agent/logs/`.

To watch what LM Studio turns each request into, run this in a second terminal first:

```
lms log stream -s model --filter input,output
```

**Read every command before you answer `y`.** From this lesson on, the model can ask to run shell commands, and until lesson 5 they run with your permissions and nothing else in the way. That's why `--root` points at a throwaway copy.

### Why your run may take a different route

The harness asks for no particular sampling. `config.sampling()` is `{}` (step 2), so the request carries no `temperature` and no `seed`, and LM Studio uses its own defaults. At each step the model gives every possible next token a probability, and the server draws one at random. When two plans are both reasonable, that draw decides which one the model writes. Once one reply differs, the next request is a different conversation, so runs drift further apart as they go.

This question shows how much that matters. Five more runs on 2026-11-30 (A to E below) used this lesson's code with the same default sampling as the page: no `AGENT_TEMPERATURE`, no `AGENT_SEED`, so no `temperature` or `seed` in the request. They sent byte-identical first requests and took five different routes:

| Run | Request 1 | Request 2 | Request 3 | Request 4 |
|---|---|---|---|---|
| this page (2026-11-28) | search + list_files(`**/calc.py`) | read_file ×2 | bash(`python3 calc.py`) | answer |
| A | search + bash(`python calc.py`) | read_file ×2 | answer | |
| B | search + list_files(`**/calc.py`) | read_file ×3 | bash(`python calc.py`) | answer |
| C | search + list_files(`**/calc.py`) | read_file ×2 | bash(`python calc.py`) | answer |
| D | search + search(`^`, glob `calc.py`) | bash(`python calc.py`) | answer | |
| E | search + bash(`python calc.py`) | read_file ×1 | answer | |

Only C used the same tools in the same order as this page, and even it ran `python` where the page ran `python3`. Runs A and E run `calc.py` in the very first reply, alongside the search. That's as sensible as checking first with `list_files`: the question names the file, so the model can guess where it is. All five answers were correct.

#### Temperature and seed

Both settings act at the same moment: each time the model is about to write its next token. The model doesn't choose the token itself. It gives a probability to every possible next token, and the server picks one. As an example, here are made-up numbers for the point in request 1 where the model has written its `search` call and is choosing its next tool:

| Next tool | Probability |
|---|---|
| `list_files` | 0.55 |
| `bash` | 0.35 |
| `search` | 0.10 |

Picking a token is two separate steps, and each setting controls one of them.

**Temperature changes the probabilities.** Before anything is picked, each probability is raised to the power 1/T and the results are scaled to add up to 1 again:

| Temperature | `list_files` | `bash` | `search` | Effect |
|---|---|---|---|---|
| 2.0 | 0.45 | 0.36 | 0.19 | flatter: unlikely choices win more often |
| 1.0 | 0.55 | 0.35 | 0.10 | the model's own numbers |
| 0.5 | 0.70 | 0.28 | 0.02 | sharper: the favourite wins more often |
| 0 | 1 | 0 | 0 | the favourite always wins |

At any temperature above 0 there's still a random pick, just a fairer or less fair one. At 0 there's nothing left to pick.

**The seed fixes the random pick.** With the probabilities set, the server draws a random number between 0 and 1:

- below 0.55: `list_files`
- 0.55 to 0.90: `bash`
- above 0.90: `search`

The random numbers come from a generator, and the seed is that generator's starting point. Without a seed, the generator starts somewhere different each run, so the draws differ. With `seed=42` it produces the same numbers in the same order every time. The draws are still spread out like random ones, so the probabilities still decide the outcome on average. They just repeat exactly from run to run.

Think of a loaded die. **Temperature** sets how heavily it's loaded toward the favourite (at 0, the favourite is on every face). **The seed** decides the rolls: fix it, and you get the same rolls every time.

| Setting | Random? | Repeatable? | Which path |
|---|---|---|---|
| neither (runs A to E, and this page) | yes | no | a different path each run |
| `temperature=0` | no | yes | the single most likely path |
| `seed=42` | yes | yes | one particular path, the same every run |
| `seed=43` | yes | yes | a different path, also the same every run |

Two things are easy to miss:

1. **The seed only repeats a run if nothing else changes.** The draws land on whatever probabilities are in front of them. Change the prompt, a tool description, the temperature, the model or LM Studio's version, and the same draws can give different picks. Then every later token differs too. Seed 42 is a repeatable run for one exact setup, not a fixed answer.
2. **At temperature 0 the seed has no effect**, because the favourite always wins and there's nothing left to draw.

#### Making your own runs repeatable

To make your own runs repeatable, set one of the sampling options `config.py` already reads:

```
AGENT_TEMPERATURE=0 uv run python -m agent ask "..." --root /tmp/scratch2   # always the most likely token
AGENT_SEED=42 uv run python -m agent ask "..." --root /tmp/scratch2         # random, but the same draws each time
```

These are separate runs from A to E above: five more with `AGENT_TEMPERATURE=0`, then five with `AGENT_SEED=42`. The five runs with each setting were identical to each other, down to the reasoning text. Neither one reproduces this page, though. The page's run used the default sampling, and nothing records the random draws. Both settings gave search + list_files, then three `read_file` calls, then `bash`, each with its own wording: temperature 0 gave the single most likely path, and seed 42 gave a randomly drawn path, repeated exactly. Qwen advises against temperature 0 when the model thinks before answering, because it can make the model repeat itself, so a seed is the gentler choice for long runs. Leave both unset when you want to know how a harness does in general (lesson 11): a fixed run repeated five times is still one run.

To check your code against this page, compare **request 1**, not the route. Request 1 is built only from your code and the question, so with this solution's code it matches step 4a exactly, down to the 847 prompt tokens. If you wrote your own tool descriptions, the count differs by however long yours are. From request 2 on, the history holds the model's own replies, so differences there come from sampling, not from your code.

## The code at a glance

To see what each new function gives back for different inputs, look at [What the new functions return](#what-the-new-functions-return), near the end of this page.

Eleven files, about 670 lines, plus an `agent/__init__.py` that holds only a docstring.

| File | Lines | What's in it | Changed since lesson 1? | Used in step |
|---|---|---|---|---|
| `agent/__main__.py` | 86 | the command line: `main`, `build_parser`, `_ask`, `_log`, `_smoke`, and the new `_confirm_bash` | **yes**: asks you before each command | 1, 2, 9, 11 |
| `agent/config.py` | 67 | `Config`, `load_config` | no | 2 |
| `agent/client.py` | 61 | `make_client`, `smoke_test` | no | 2 |
| `agent/workspace.py` | 13 | `Workspace` | no | 2, 5, 7, 9 |
| `agent/tools/__init__.py` | 21 | `make_default_tools` | **yes**: four tools, `confirm_bash` | 2 |
| `agent/tools/files.py` | 142 | `read_file`, `list_files`, `search`, and the helpers `_rel` and `_files_under` | **yes**: two new tools; `read_file` rejects binary files | 2, 5, 7 |
| `agent/tools/shell.py` | 76 | `bash` and its helper `_run` | **new** | 2, 9 |
| `agent/tools/registry.py` | 54 | `Tool`, `ToolRegistry`, and the new `truncate` | **yes**: every result is capped | 2, 4, 5 |
| `agent/loop.py` | 64 | `TurnResult`, `Agent` | no | 3 to 11 |
| `agent/messages.py` | 29 | `Usage`, `message_to_dict` | no | 3, 4, 11 |
| `agent/log.py` | 56 | `RequestLog` and the log readers | no | 2, 4, afterwards |

**`loop.py` didn't change.** The agent gets three new tools without a single edit to the loop, because the loop only ever talks to the `ToolRegistry`. That's the design from lesson 1 paying off.

## The big picture

The same three parties as in lesson 1: **you** at the terminal, **the harness** (the code in `agent/`), and **the model server** (LM Studio), which remembers nothing between requests. This time you're involved in the middle of the run as well: before the harness runs a shell command, it stops and asks you.

The question has two parts, and this run took **four requests** and **five tool calls** to answer them:

```
 you            harness (agent/)                                     LM Studio (the model)
  |  ask "..."    |                                                          |
  |-------------->|  request 1: [question] + 4 tool schemas                  |
  |               |--------------------------------------------------------->|
  |               |  reply 1: "call search(compute_invoice_total)            |
  |               |            AND list_files(**/calc.py)"                   |
  |               |<---------------------------------------------------------|
  |               |  runs both                                               |
  |               |  request 2: [question, 2 calls, 2 results] + schemas     |
  |               |--------------------------------------------------------->|
  |               |  reply 2: "call read_file(calc.py)                       |
  |               |            AND read_file(app/billing.py)"                |
  |               |<---------------------------------------------------------|
  |               |  runs both                                               |
  |               |  request 3: [... 2 more calls, 2 more results]           |
  |               |--------------------------------------------------------->|
  |               |  reply 3: "call bash(python3 calc.py)"                   |
  |               |<---------------------------------------------------------|
  | Run this      |                                                          |
  | command? y    |  runs it                                                 |
  |<------------->|  request 4: [... 1 more call, 1 more result]             |
  |               |--------------------------------------------------------->|
  |               |  reply 4: the answer, no tool calls                      |
  |               |<---------------------------------------------------------|
  |  prints it    |                                                          |
  |<--------------|                                                          |
```

Here's the loop, unchanged from lesson 1, with this page's step numbers:

```python
# agent/loop.py, class Agent
def run(self, user_message: str) -> TurnResult:
    self.messages.append({"role": "user", "content": user_message})          # step 3
    usage = Usage()
    turns = 0
    while True:
        completion = self._request()                                          # steps 4, 6, 8, 10
        turns += 1
        if completion.usage:
            usage += Usage(completion.usage.prompt_tokens, completion.usage.completion_tokens)
        message = completion.choices[0].message
        self.messages.append(message_to_dict(message))
        if not message.tool_calls:                                            # step 11: no calls, done
            return TurnResult(message.content or "", "done", turns, usage)
        for tc in message.tool_calls:                                         # steps 5, 7, 9
            self.messages.append({"role": "tool", "tool_call_id": tc.id,
                                  "content": self._run_tool_call(tc)})
```

In lesson 1 the inner `for` loop only ever saw one call. In this run it sees two calls in a reply twice, and runs each pair in order before the next request. As before, watch **`self.messages`**: this time it grows from one message to ten.

## Step 1. Python starts, and `argparse` reads the command

This is the same as lesson 1's [steps 1 and 2](../01-the-loop/walkthrough.md#step-1-python-starts-and-finds-the-package). `uv run` starts the project's Python, and `python -m agent` runs `agent/__main__.py`. `build_parser` turns the arguments into:

```python
args.command == "ask"
args.prompt  == "Which files use compute_invoice_total, and what does calc.py print when you run it?"
args.root    == "/tmp/scratch2"
args.func    == _ask
```

and `main` calls `_ask(args)`.

## Step 2. `_ask` builds the pieces, now with four tools and a question for you

```python
# agent/__main__.py
def _confirm_bash(command: str) -> bool:
    return Confirm.ask(f"Run this command?\n  {escape(command)}\n", console=Console(), default=False)


def _ask(args) -> int:
    config = load_config()
    agent = Agent(make_client(config), config.model,
                  make_default_tools(Workspace(Path(args.root)),
                                     confirm_bash=_confirm_bash),
                  log=RequestLog.for_session(config.log_dir), sampling=config.sampling())
    result = agent.run(args.prompt)
    print(result.final_text)
    return 0
```

Most of this is lesson 1's [step 3](../01-the-loop/walkthrough.md#step-3-_ask-builds-the-pieces-and-connects-them), unchanged:

- `load_config()` returns the defaults (`http://localhost:1234/v1`, `qwen/qwen3.8-27b`, `.agent/logs`).
- `make_client` points the `openai` library at LM Studio and sends nothing yet.
- `Workspace` resolves `/tmp/scratch2`.
- `RequestLog.for_session` picks the file name `20261128-184727.jsonl`.
- `config.sampling()` is `{}`.
- `Agent(...)` starts with an empty history.

The one new argument is **`confirm_bash=_confirm_bash`**. `_ask` passes the function itself, not a call to it. The `bash` tool keeps it and calls it with the command text every time the model asks to run something (step 9).

### 2a. `make_default_tools`: four tools, in a fixed order

```python
# agent/tools/__init__.py
def make_default_tools(ws: Workspace, *,
                       confirm_bash: Callable[[str], bool] | None = None) -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(make_read_file(ws))
    registry.register(make_list_files(ws))
    registry.register(make_search(ws))
    registry.register(make_bash(ws, confirm_bash))
    return registry
```

The registry ends up as `{"read_file": ..., "list_files": ..., "search": ..., "bash": ...}`. A Python dict keeps the order things were added, and `schemas()` walks it in that order, so the four schemas appear in every request, and in the model's prompt, in exactly this order.

**Why it's written this way:**

- **The three read-only tools come first and `bash` last.** `bash` is the only tool that can change anything.
- **`confirm_bash` is a real keyword argument**, replacing lesson 1's catch-all `**kwargs`. The `*` makes it keyword-only, so a call can't pass it by position by mistake.
- **`None` means "don't ask".** The tests pass `lambda c: False` (decline everything) or `lambda c: True`. Only `__main__.py` knows how to ask a person, so the tools stay testable without a terminal.

**Does the order matter?** Not to the Python code: `dispatch` looks tools up by name, so it finds `bash` wherever it was registered. The order does change the prompt, though, and a different prompt can shift the model's choices. To see whether it does here, this page's request 1 was sent again on 2026-12-03 with the tools in three different orders, once at temperature 0 and then with seeds 1 to 20:

| First reply | Original order | Reversed | `bash` first |
|---|---|---|---|
| **Temperature 0** | search + list_files | search + list_files | search + list_files |
| **20 seeds:** search + list_files | 13 | 13 | 11 |
| search + bash | 2 | 5 | 5 |
| anything else | 5 | 2 | 4 |

At temperature 0, the tool calls were identical in all three orders, down to the arguments. With the seeds, `search + bash` came up more often in the two orders that list `bash` first, but 2 against 5 out of 20 could easily be chance. The test also covers only the first reply to one question, and a smaller model or a longer tool list could be more sensitive.

Keeping the order **fixed** matters more than which order you pick:

- **Repeatability.** A different order is a different prompt, so the same seed could give a different run.
- **Speed.** The server can reuse its work on the part of a prompt that hasn't changed. The tools come near the start, so reordering them between requests would make it reprocess nearly everything.

### 2b. What each tool tells the model

Each `make_*` function returns a `Tool`. As in lesson 1, a tool is two halves in one dataclass: what the model sees (`name`, `description`, `parameters`) and what the harness runs (`fn`). Here's the half the model sees for all four, in the order they're registered.

```python
# agent/tools/files.py, make_read_file
Tool(
    name="read_file",
    description="Read a text file. Returns numbered lines. Use offset (1-based line) "
                "and limit to read part of a large file.",
    parameters={
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "File path"},
            "offset": {"type": "integer", "description": "First line to read (1-based)"},
            "limit": {"type": "integer", "description": "Maximum number of lines"},
        },
        "required": ["path"],
    },
    fn=read_file,
    read_only=True,
)
```

`read_file`'s half is unchanged from lesson 1, character for character. Only its `fn` changed, to refuse files that aren't text (step 7). Its description says what comes back ("numbered lines") and when to use the two optional parameters. It doesn't mention the default `limit` of 2000 lines, and the result doesn't say when a file was cut short: the line numbers just stop at 2000.

```python
# agent/tools/files.py, make_list_files
Tool(
    name="list_files",
    description="List files (not directories) under a directory, one relative path per line, "
                "sorted. Use pattern to filter, e.g. '**/*.py'. Skips .git, .venv, "
                "__pycache__ and node_modules. Use this to find out what exists; use "
                "search to find what files contain.",
    parameters={
        "type": "object",
        "properties": {
            "pattern": {"type": "string",
                        "description": "Glob pattern relative to path (default '**/*')"},
            "path": {"type": "string",
                     "description": "Directory to list (default: the project root)"},
        },
    },
    fn=list_files,
    read_only=True,
)
```

```python
# agent/tools/files.py, make_search
Tool(
    name="search",
    description="Search file contents with a Python regular expression. Returns lines as "
                "'path:lineno: text'. Use glob (e.g. '*.py') to limit which files are "
                "searched. Use this to find where something is defined or used; use "
                "list_files to find files by name.",
    parameters={
        "type": "object",
        "properties": {
            "pattern": {"type": "string", "description": "Regular expression to look for"},
            "path": {"type": "string",
                     "description": "File or directory to search (default: the project root)"},
            "glob": {"type": "string",
                     "description": "Only search files matching this glob, e.g. '*.py'"},
        },
        "required": ["pattern"],
    },
    fn=search,
    read_only=True,
)
```

```python
# agent/tools/shell.py, make_bash
Tool(
    name="bash",
    description="Run a shell command with bash in the project root. Returns combined "
                "stdout and stderr followed by the exit code. Commands that run longer "
                "than timeout seconds (default 30) are killed. Use it for running tests "
                "and other programs; prefer read_file, list_files and search for "
                "looking at files.",
    parameters={
        "type": "object",
        "properties": {
            "command": {"type": "string", "description": "The command line to run"},
            "timeout": {"type": "integer",
                        "description": "Seconds before the command is killed (default 30)"},
        },
        "required": ["command"],
    },
    fn=bash,
)
```

**Why the descriptions are written this way:** the model never sees your code. These strings are everything it knows about the tools, and it picks tools and writes arguments from them alone. So each description says three things:

1. **What comes back** ("one relative path per line, sorted", "lines as 'path:lineno: text'", "combined stdout and stderr followed by the exit code").
2. **When to use it instead of its neighbours** ("use search to find what files contain", "prefer read_file, list_files and search for looking at files").
3. **The defaults**, so the model knows it can leave a parameter out.

You'll see the effect in step 4: the model picks `search` for "which files use" and `list_files` for "find calc.py", which is exactly the split the descriptions draw. The lesson's "Break it" exercise shows a small model getting lost when these descriptions are cut to one word.

**`read_only`:** `True` for the three file tools, left at `False` for `bash`. Nothing reads it yet. Lesson 5's permission rules let read-only tools run without asking you.

Nothing has been read or run yet. The tools' code (the `fn` half) is shown at the step where it first runs.

## Step 3. The question goes into the history

`agent.run(...)` appends the question, exactly as in lesson 1:

```python
self.messages == [
    {"role": "user", "content": "Which files use compute_invoice_total, and what does calc.py print when you run it?"},
]
```

`usage` starts at `Usage(0, 0)` and `turns` at 0, and the `while True:` loop starts.

## Step 4. Request 1: the question and four tool schemas

`_request` is lesson 1's, unchanged:

```python
# agent/loop.py, class Agent
def _request(self):
    """Make one model request and log it."""
    kwargs = {"model": self.model, "messages": self.messages,
              "tools": self.tools.schemas(), **self.sampling}
    start = time.monotonic()
    completion = self.client.chat.completions.create(**kwargs)
    if self.log:
        self.log.record(kwargs, completion.model_dump(), time.monotonic() - start)
    return completion
```

### 4a. The request the harness sends

`create(**kwargs)` sends a `POST` to `http://localhost:1234/v1/chat/completions`. Here's the whole body, from the first line of the log:

```json
{
  "model": "qwen/qwen3.8-27b",
  "messages": [
    {
      "role": "user",
      "content": "Which files use compute_invoice_total, and what does calc.py print when you run it?"
    }
  ],
  "tools": [
    {
      "type": "function",
      "function": {
        "name": "read_file",
        "description": "Read a text file. Returns numbered lines. Use offset (1-based line) and limit to read part of a large file.",
        "parameters": {
          "type": "object",
          "properties": {
            "path": {"type": "string", "description": "File path"},
            "offset": {"type": "integer", "description": "First line to read (1-based)"},
            "limit": {"type": "integer", "description": "Maximum number of lines"}
          },
          "required": ["path"]
        }
      }
    },
    {
      "type": "function",
      "function": {
        "name": "list_files",
        "description": "List files (not directories) under a directory, one relative path per line, sorted. Use pattern to filter, e.g. '**/*.py'. Skips .git, .venv, __pycache__ and node_modules. Use this to find out what exists; use search to find what files contain.",
        "parameters": {
          "type": "object",
          "properties": {
            "pattern": {"type": "string", "description": "Glob pattern relative to path (default '**/*')"},
            "path": {"type": "string", "description": "Directory to list (default: the project root)"}
          }
        }
      }
    },
    {
      "type": "function",
      "function": {
        "name": "search",
        "description": "Search file contents with a Python regular expression. Returns lines as 'path:lineno: text'. Use glob (e.g. '*.py') to limit which files are searched. Use this to find where something is defined or used; use list_files to find files by name.",
        "parameters": {
          "type": "object",
          "properties": {
            "pattern": {"type": "string", "description": "Regular expression to look for"},
            "path": {"type": "string", "description": "File or directory to search (default: the project root)"},
            "glob": {"type": "string", "description": "Only search files matching this glob, e.g. '*.py'"}
          },
          "required": ["pattern"]
        }
      }
    },
    {
      "type": "function",
      "function": {
        "name": "bash",
        "description": "Run a shell command with bash in the project root. Returns combined stdout and stderr followed by the exit code. Commands that run longer than timeout seconds (default 30) are killed. Use it for running tests and other programs; prefer read_file, list_files and search for looking at files.",
        "parameters": {
          "type": "object",
          "properties": {
            "command": {"type": "string", "description": "The command line to run"},
            "timeout": {"type": "integer", "description": "Seconds before the command is killed (default 30)"}
          },
          "required": ["command"]
        }
      }
    }
  ]
}
```

One message, and four tool schemas where lesson 1 had one. `schemas()` builds each schema from a `Tool`'s first three fields and leaves out `fn` and `read_only`. The model never learns that `bash` isn't read-only.

### 4b. Inside LM Studio: what the chat template made of it

Here's the text the model read, from `lms log stream`, with nothing removed:

```text
<|im_start|>system
Reasoning effort is set to xhigh. Please think carefully through the task, validate key assumptions, consider plausible alternatives, and prioritize correctness, consistency, and clarity in the final answer.

# Tools

You have access to the following functions:

<tools>
{"type": "function", "function": {"name": "read_file", "description": "Read a text file. Returns numbered lines. Use offset (1-based line) and limit to read part of a large file.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "offset": {"type": "integer", "description": "First line to read (1-based)"}, "limit": {"type": "integer", "description": "Maximum number of lines"}}, "required": ["path"]}}}
{"type": "function", "function": {"name": "list_files", "description": "List files (not directories) under a directory, one relative path per line, sorted. Use pattern to filter, e.g. '**/*.py'. Skips .git, .venv, __pycache__ and node_modules. Use this to find out what exists; use search to find what files contain.", "parameters": {"type": "object", "properties": {"pattern": {"type": "string", "description": "Glob pattern relative to path (default '**/*')"}, "path": {"type": "string", "description": "Directory to list (default: the project root)"}}}}}
{"type": "function", "function": {"name": "search", "description": "Search file contents with a Python regular expression. Returns lines as 'path:lineno: text'. Use glob (e.g. '*.py') to limit which files are searched. Use this to find where something is defined or used; use list_files to find files by name.", "parameters": {"type": "object", "properties": {"pattern": {"type": "string", "description": "Regular expression to look for"}, "path": {"type": "string", "description": "File or directory to search (default: the project root)"}, "glob": {"type": "string", "description": "Only search files matching this glob, e.g. '*.py'"}}, "required": ["pattern"]}}}
{"type": "function", "function": {"name": "bash", "description": "Run a shell command with bash in the project root. Returns combined stdout and stderr followed by the exit code. Commands that run longer than timeout seconds (default 30) are killed. Use it for running tests and other programs; prefer read_file, list_files and search for looking at files.", "parameters": {"type": "object", "properties": {"command": {"type": "string", "description": "The command line to run"}, "timeout": {"type": "integer", "description": "Seconds before the command is killed (default 30)"}}, "required": ["command"]}}}
</tools>

If you choose to call a function ONLY reply in the following format with NO suffix:

<tool_call>
<function=example_function_name>
<parameter=example_parameter_1>
value_1
</parameter>
<parameter=example_parameter_2>
This is the value for the second parameter
that can span
multiple lines
</parameter>
</function>
</tool_call>

<IMPORTANT>
Reminder:
- Function calls MUST follow the specified format: an inner <function=...></function> block must be nested within <tool_call></tool_call> XML tags
- Required parameters MUST be specified
- You may provide optional reasoning for your function call in natural language BEFORE the function call, but NOT after
- If there is no function call available, answer the question like normal with your current knowledge and do not tell the user about function calls
</IMPORTANT><|im_end|>
<|im_start|>user
Which files use compute_invoice_total, and what does calc.py print when you run it?<|im_end|>
<|im_start|>assistant
<think>
```

That's **847 tokens**. Lesson 1's first request, with one tool, was 382, and almost all of the difference is the three new schema lines inside `<tools>`. The question itself is about 20 tokens. The rest is paid again on every request: four times in this run.

What's the same as lesson 1 and what's new:

- **The system message is still written by the template**, not by you: the reasoning-effort line, then `# Tools`, then the call instructions.
- **Each schema becomes one line of JSON** inside `<tools>`, in registration order. The template copies the JSON as you sent it, descriptions and all. So every word of a description costs tokens on every request. The `search` line, at 665 characters, is the longest.
- **Nothing in the prompt says that `bash` is dangerous**, or that you'll be asked first. As far as the model knows, it's a tool like the others.
- **The prompt ends with the generation prompt**, `<|im_start|>assistant` and `<think>`, so the model starts its reply by thinking.

### 4c. What the model writes

```text
What the user is asking is:
1. Which files use `compute_invoice_total`
2. What is output when `calc.py` is executed

Let's search for the usage sites of `compute_invoice_total` and check calc.py.
</think>

<tool_call>
<function=search>
<parameter=pattern>
compute_invoice_total
</parameter>
</function>
</tool_call>
<tool_call>
<function=list_files>
<parameter=pattern>
**/calc.py
</parameter>
</function>
</tool_call>
```

The model planned both parts of the question in its thinking, then wrote **two `<tool_call>` blocks, one after the other**. The format allows that: the instructions say how to write one call, and nothing stops the model from writing several. Asking for several tools in one reply is called **parallel tool calling**, though nothing runs at the same time here (step 5).

It chose `search` for "which files use", and `list_files` with the glob `**/calc.py` to check that `calc.py` exists. That's exactly the split the descriptions draw: "use search to find what files contain", "use list_files to find files by name". It wrote 109 tokens, 48 of them thinking.

### 4d. What comes back

LM Studio parses both `<tool_call>` blocks into a `tool_calls` list, in the order they were written, and gives each its own random id. The reply took **1.536 s**. Here's `completion.choices[0]` in full, from the log:

```json
{
  "finish_reason": "tool_calls",
  "index": 0,
  "logprobs": null,
  "message": {
    "content": "",
    "refusal": null,
    "role": "assistant",
    "annotations": null,
    "audio": null,
    "function_call": null,
    "tool_calls": [
      {
        "id": "KMq4sxpdbARQSOCJpygaoZgyamuv0Wbf",
        "function": {
          "arguments": "{\"pattern\":\"compute_invoice_total\"}",
          "name": "search"
        },
        "type": "function"
      },
      {
        "id": "GNb9Ff6rSfAJiuCTZ5ApVTWnHsKlN1i4",
        "function": {
          "arguments": "{\"pattern\":\"**/calc.py\"}",
          "name": "list_files"
        },
        "type": "function"
      }
    ],
    "reasoning_content": "What the user is asking is:\n1. Which files use `compute_invoice_total`\n2. What is output when `calc.py` is executed\n\nLet's search for the usage sites of `compute_invoice_total` and check calc.py."
  }
}
```

and `completion.usage` has `prompt_tokens=847, completion_tokens=109` (`reasoning_tokens=48`).

- **`tool_calls` has two entries**, each with its own `id`. The harness must answer both, each with its own `tool_call_id`.
- **Each `arguments` is still a JSON string**, as in lesson 1.
- **`search` was called with `pattern` only**, so `path` and `glob` take their defaults. `list_files` was called with `pattern` only, so `path` is `"."`.

`message_to_dict` (lesson 1's, unchanged) appends the cut-down reply:

```python
self.messages == [
    {"role": "user", "content": "Which files use compute_invoice_total, and what does calc.py print when you run it?"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "KMq4sxpdbARQSOCJpygaoZgyamuv0Wbf", "type": "function",
         "function": {"name": "search", "arguments": "{\"pattern\":\"compute_invoice_total\"}"}},
        {"id": "GNb9Ff6rSfAJiuCTZ5ApVTWnHsKlN1i4", "type": "function",
         "function": {"name": "list_files", "arguments": "{\"pattern\":\"**/calc.py\"}"}}]},
]
```

`_request` also wrote the first log line. `message.tool_calls` isn't empty, so the loop doesn't return.

## Step 5. The harness runs `search`, then `list_files`

The `for tc in message.tool_calls:` loop takes the calls **one at a time, in order**. Each goes through `_run_tool_call` (unchanged) to `dispatch`, which is where lesson 2's **output cap** lives. A cap is an upper limit: no tool result sent to the model is longer than 20,000 characters. A shorter result goes through unchanged. A longer one keeps its first 10,000 and last 10,000 characters, with a marker in place of the middle saying how much was removed. Every result stays in the history and is sent again with every later request, so without a cap one huge result (a `cat` of a 2 MB log, say) would fill the context window.

```python
# agent/tools/registry.py
MAX_TOOL_OUTPUT = 20_000

def truncate(text: str, limit: int = MAX_TOOL_OUTPUT) -> str:
    """Keep the first and last ``limit // 2`` characters of an over-long result."""
    if len(text) <= limit:
        return text
    half = limit // 2
    removed = len(text) - 2 * half
    return f"{text[:half]}\n[... {removed} characters truncated ...]\n{text[len(text) - half:]}"


class ToolRegistry:
    ...
    def dispatch(self, name: str, raw_arguments: str) -> str:
        tool = self.get(name)
        if tool is None:
            return f"Error: unknown tool: {name}"
        args = json.loads(raw_arguments)
        return truncate(tool.fn(**args))
```

The only change from lesson 1 is the last line: every tool's result now goes through `truncate`.

**Why it's written this way:**

- **One cap, in one place.** A tool written later can't forget to cap its result. (The tools have their own limits too, but those are about being useful, not about safety.)
- **The start and the end, not just the start.** A failing test run prints the error and the summary at the end. Keeping only the start would throw away the part that matters most.
- **The marker says how much was cut.** The model knows the result is incomplete and roughly by how much, so it can ask for a smaller piece.
- **20,000 characters** is roughly 5,000 tokens: enough for a useful file or test run, small enough that several fit in a 32K window. Every result is sent again with every later request, so one huge result would cost its size over and over.

Nothing in this run came close to the cap: the five results were 161, 7, 114, 69 and 19 characters long, so `truncate` passed each one through unchanged. "What the caps and errors look like" near the end shows a result that hit it.

### 5a. `search({"pattern": "compute_invoice_total"})`

```python
# agent/tools/files.py
SKIP_DIRS = {".git", ".venv", "__pycache__", "node_modules"}
MAX_FILES = 500
MAX_MATCHES = 200


def _rel(ws: Workspace, p: Path) -> str:
    try:
        return p.relative_to(ws.root).as_posix()
    except ValueError:
        return p.as_posix()


def _files_under(base: Path, pattern: str):
    """Sorted files below ``base`` matching ``pattern``, skipping noise directories."""
    found = (p for p in base.glob(pattern)
             if p.is_file() and not SKIP_DIRS.intersection(p.relative_to(base).parts))
    return sorted(found, key=lambda p: p.relative_to(base).as_posix())


def make_search(ws: Workspace) -> Tool:
    def search(pattern: str, path: str = ".", glob: str | None = None) -> str:
        try:
            regex = re.compile(pattern)
        except re.error as e:
            return f"Error: invalid regular expression: {e}"
        base = ws.resolve(path)
        if base.is_file():
            files = [base]
        elif base.is_dir():
            if glob and "/" not in glob:
                glob = "**/" + glob  # '*.py' means .py files at any depth
            files = _files_under(base, glob or "**/*")
        else:
            return f"Error: path not found: {path}"
        matches: list[str] = []
        for f in files:
            try:
                text = f.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            rel = _rel(ws, f)
            for lineno, line in enumerate(text.splitlines(), 1):
                if regex.search(line):
                    matches.append(f"{rel}:{lineno}: {line}")
        if not matches:
            return "No matches."
        out = matches[:MAX_MATCHES]
        if len(matches) > MAX_MATCHES:
            out.append(f"[{len(matches) - MAX_MATCHES} more matches not shown]")
        return "\n".join(out)
    ...
```

What happens with this call:

1. `dispatch` turns `"{\"pattern\":\"compute_invoice_total\"}"` into `{"pattern": "compute_invoice_total"}` and calls `search(pattern="compute_invoice_total")`.
2. `re.compile` accepts the pattern. It's plain text, and that's a valid regular expression too.
3. `path` is `"."`, so `ws.resolve(".")` is the folder `/tmp/scratch2`. There's no `glob`, so `_files_under(base, "**/*")` finds every file below it. `**` means "any number of folders, including none". The result is sorted by relative path: `app/billing.py`, `app/main.py`, `app/util.py`, `calc.py`, `notes.txt`.
4. Each file is read and checked line by line. Three lines match: one in `app/billing.py`, two in `app/main.py`. `app/util.py`, `calc.py` and `notes.txt` have none.
5. The result is three lines, in the `path:lineno: text` format:

```
app/billing.py:1: def compute_invoice_total(items):
app/main.py:1: from app.billing import compute_invoice_total
app/main.py:2: print(compute_invoice_total([1]))
```

6. `truncate` leaves it alone (161 characters).

**Why it's written this way:**

- **`path:lineno: text`.** The model gets the file, the line number and the line itself in one result. Here that was nearly the whole answer to the first half of the question.
- **Paths relative to the project root, with `/`.** The model can pass any of them straight to `read_file`, which is what it does in step 7.
- **Sorted.** The same search always gives the same output, which helps the tests and the model.
- **`SKIP_DIRS`.** `.venv`, `node_modules` and the rest can hold thousands of files the model never needs. Searching them would be slow and would use up the 200-match cap on noise.
- **A file that isn't UTF-8 is skipped**, instead of ending the search with an exception.
- **A `glob` without `/` matches at any depth**, so `*.py` means "`.py` files anywhere". This rule exists because of a real bug: on the first live run, the 4B model's sensible `glob="*.py"` found nothing, because it only matched the top folder. A model can't tell a broken tool from an empty result, so the tool has to behave the way the model expects.
- **No matches returns `No matches.`, not an empty string.** An empty result looks like a broken tool.
- **A bad regular expression returns an error string** the model can read and fix.

### 5b. `list_files({"pattern": "**/calc.py"})`

```python
# agent/tools/files.py
def make_list_files(ws: Workspace) -> Tool:
    def list_files(pattern: str = "**/*", path: str = ".") -> str:
        base = ws.resolve(path)
        if not base.is_dir():
            return f"Error: directory not found: {path}"
        files = [_rel(ws, p) for p in _files_under(base, pattern)]
        out = files[:MAX_FILES]
        if len(files) > MAX_FILES:
            out.append(f"[{len(files) - MAX_FILES} more files not shown]")
        return "\n".join(out) if out else "No files found."
    ...
```

`base` is `/tmp/scratch2` again. `_files_under(base, "**/calc.py")` looks for a file named `calc.py` in any folder, and since `**` includes "no folder at all", it finds the one at the top. The result is one line:

```
calc.py
```

**Why it's written this way:**

- **Files only, relative, sorted**, for the same reasons as `search`. Folders are left out because the model can't `read_file` a folder; it can work out the folders from the paths.
- **At most 500 paths, then a note** saying how many were left out. Without the note, the model would think it had seen everything.
- **An empty result says `No files found.`**, for the same reason as `No matches.`.
- **`pattern` is used exactly as given.** Unlike `search`'s `glob`, it isn't made to match at any depth: `list_files("*.py")` lists only the top folder's `.py` files (in this project, just `calc.py`). The description's example, `'**/*.py'`, shows the model the form that searches every folder, and here it used that form on its own.

### 5c. The history after step 5

The loop appends one `tool` message per call, in the order of the calls:

```python
self.messages == [
    {"role": "user", "content": "Which files use compute_invoice_total, and what does calc.py print when you run it?"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "KMq4sxpdbARQSOCJpygaoZgyamuv0Wbf", "type": "function",
         "function": {"name": "search", "arguments": "{\"pattern\":\"compute_invoice_total\"}"}},
        {"id": "GNb9Ff6rSfAJiuCTZ5ApVTWnHsKlN1i4", "type": "function",
         "function": {"name": "list_files", "arguments": "{\"pattern\":\"**/calc.py\"}"}}]},
    {"role": "tool", "tool_call_id": "KMq4sxpdbARQSOCJpygaoZgyamuv0Wbf",
     "content": "app/billing.py:1: def compute_invoice_total(items):\napp/main.py:1: from app.billing import compute_invoice_total\napp/main.py:2: print(compute_invoice_total([1]))"},
    {"role": "tool", "tool_call_id": "GNb9Ff6rSfAJiuCTZ5ApVTWnHsKlN1i4",
     "content": "calc.py"},
]
```

**Why one at a time, in order:** running calls one after another keeps the results in the same order as the calls, and that order matters to the model, as you'll see in step 6. Running them at the same time would save almost nothing here (both took well under a millisecond), and from step 9 on a call can stop and wait for you to answer a question.

## Step 6. Request 2: two calls, two results

### 6a. The request the harness sends

The second line of the log:

```json
{
  "model": "qwen/qwen3.8-27b",
  "messages": [
    {
      "role": "user",
      "content": "Which files use compute_invoice_total, and what does calc.py print when you run it?"
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "KMq4sxpdbARQSOCJpygaoZgyamuv0Wbf",
          "type": "function",
          "function": {
            "name": "search",
            "arguments": "{\"pattern\":\"compute_invoice_total\"}"
          }
        },
        {
          "id": "GNb9Ff6rSfAJiuCTZ5ApVTWnHsKlN1i4",
          "type": "function",
          "function": {
            "name": "list_files",
            "arguments": "{\"pattern\":\"**/calc.py\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "KMq4sxpdbARQSOCJpygaoZgyamuv0Wbf",
      "content": "app/billing.py:1: def compute_invoice_total(items):\napp/main.py:1: from app.billing import compute_invoice_total\napp/main.py:2: print(compute_invoice_total([1]))"
    },
    {
      "role": "tool",
      "tool_call_id": "GNb9Ff6rSfAJiuCTZ5ApVTWnHsKlN1i4",
      "content": "calc.py"
    }
  ],
  "tools": [
    {
      "type": "function",
      "function": {
        "name": "read_file",
        "description": "Read a text file. Returns numbered lines. Use offset (1-based line) and limit to read part of a large file.",
        "parameters": {
          "type": "object",
          "properties": {
            "path": {"type": "string", "description": "File path"},
            "offset": {"type": "integer", "description": "First line to read (1-based)"},
            "limit": {"type": "integer", "description": "Maximum number of lines"}
          },
          "required": ["path"]
        }
      }
    },
    {
      "type": "function",
      "function": {
        "name": "list_files",
        "description": "List files (not directories) under a directory, one relative path per line, sorted. Use pattern to filter, e.g. '**/*.py'. Skips .git, .venv, __pycache__ and node_modules. Use this to find out what exists; use search to find what files contain.",
        "parameters": {
          "type": "object",
          "properties": {
            "pattern": {"type": "string", "description": "Glob pattern relative to path (default '**/*')"},
            "path": {"type": "string", "description": "Directory to list (default: the project root)"}
          }
        }
      }
    },
    {
      "type": "function",
      "function": {
        "name": "search",
        "description": "Search file contents with a Python regular expression. Returns lines as 'path:lineno: text'. Use glob (e.g. '*.py') to limit which files are searched. Use this to find where something is defined or used; use list_files to find files by name.",
        "parameters": {
          "type": "object",
          "properties": {
            "pattern": {"type": "string", "description": "Regular expression to look for"},
            "path": {"type": "string", "description": "File or directory to search (default: the project root)"},
            "glob": {"type": "string", "description": "Only search files matching this glob, e.g. '*.py'"}
          },
          "required": ["pattern"]
        }
      }
    },
    {
      "type": "function",
      "function": {
        "name": "bash",
        "description": "Run a shell command with bash in the project root. Returns combined stdout and stderr followed by the exit code. Commands that run longer than timeout seconds (default 30) are killed. Use it for running tests and other programs; prefer read_file, list_files and search for looking at files.",
        "parameters": {
          "type": "object",
          "properties": {
            "command": {"type": "string", "description": "The command line to run"},
            "timeout": {"type": "integer", "description": "Seconds before the command is killed (default 30)"}
          },
          "required": ["command"]
        }
      }
    }
  ]
}
```

The two `tool` messages come straight after the assistant message that asked for them, one per call, each with the matching `tool_call_id`, in the same order as the calls.

LM Studio checks less of this than you might expect. In a test made for this page with request 2's messages, it accepted the request with the two results swapped, with a made-up `tool_call_id`, and with the `list_files` result left out. The only version it refused was a history that ends on the assistant message, with no results at all: `400`, `Cannot continue an assistant message that contains tool calls.` OpenAI's own API is stricter and checks that every call has a result with its id. Getting the pairing right is the harness's job either way, and this harness does it by construction: one result per call, in the calls' order.

### 6b. Inside LM Studio: what the chat template made of it

```text
<|im_start|>system
Reasoning effort is set to xhigh. Please think carefully through the task, validate key assumptions, consider plausible alternatives, and prioritize correctness, consistency, and clarity in the final answer.

# Tools

You have access to the following functions:

<tools>
{"type": "function", "function": {"name": "read_file", "description": "Read a text file. Returns numbered lines. Use offset (1-based line) and limit to read part of a large file.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "offset": {"type": "integer", "description": "First line to read (1-based)"}, "limit": {"type": "integer", "description": "Maximum number of lines"}}, "required": ["path"]}}}
{"type": "function", "function": {"name": "list_files", "description": "List files (not directories) under a directory, one relative path per line, sorted. Use pattern to filter, e.g. '**/*.py'. Skips .git, .venv, __pycache__ and node_modules. Use this to find out what exists; use search to find what files contain.", "parameters": {"type": "object", "properties": {"pattern": {"type": "string", "description": "Glob pattern relative to path (default '**/*')"}, "path": {"type": "string", "description": "Directory to list (default: the project root)"}}}}}
{"type": "function", "function": {"name": "search", "description": "Search file contents with a Python regular expression. Returns lines as 'path:lineno: text'. Use glob (e.g. '*.py') to limit which files are searched. Use this to find where something is defined or used; use list_files to find files by name.", "parameters": {"type": "object", "properties": {"pattern": {"type": "string", "description": "Regular expression to look for"}, "path": {"type": "string", "description": "File or directory to search (default: the project root)"}, "glob": {"type": "string", "description": "Only search files matching this glob, e.g. '*.py'"}}, "required": ["pattern"]}}}
{"type": "function", "function": {"name": "bash", "description": "Run a shell command with bash in the project root. Returns combined stdout and stderr followed by the exit code. Commands that run longer than timeout seconds (default 30) are killed. Use it for running tests and other programs; prefer read_file, list_files and search for looking at files.", "parameters": {"type": "object", "properties": {"command": {"type": "string", "description": "The command line to run"}, "timeout": {"type": "integer", "description": "Seconds before the command is killed (default 30)"}}, "required": ["command"]}}}
</tools>

If you choose to call a function ONLY reply in the following format with NO suffix:

<tool_call>
<function=example_function_name>
<parameter=example_parameter_1>
value_1
</parameter>
<parameter=example_parameter_2>
This is the value for the second parameter
that can span
multiple lines
</parameter>
</function>
</tool_call>

<IMPORTANT>
Reminder:
- Function calls MUST follow the specified format: an inner <function=...></function> block must be nested within <tool_call></tool_call> XML tags
- Required parameters MUST be specified
- You may provide optional reasoning for your function call in natural language BEFORE the function call, but NOT after
- If there is no function call available, answer the question like normal with your current knowledge and do not tell the user about function calls
</IMPORTANT><|im_end|>
<|im_start|>user
Which files use compute_invoice_total, and what does calc.py print when you run it?<|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=search>
<parameter=pattern>
compute_invoice_total
</parameter>
</function>
</tool_call>
<tool_call>
<function=list_files>
<parameter=pattern>
**/calc.py
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
app/billing.py:1: def compute_invoice_total(items):
app/main.py:1: from app.billing import compute_invoice_total
app/main.py:2: print(compute_invoice_total([1]))
</tool_response>
<tool_response>
calc.py
</tool_response><|im_end|>
<|im_start|>assistant
<think>
```

That's **970 tokens**, 123 more than request 1.

- **The two calls are two `<tool_call>` blocks in one assistant turn**, as the model wrote them. The `arguments` strings are turned back into `<parameter=...>` blocks.
- **The two results are two `<tool_response>` blocks in one `user` turn.** The template puts all the results that follow one assistant turn into a single turn, one block each, in order.
- **No `tool_call_id` appears anywhere.** The model matches the first `<tool_response>` to the first `<tool_call>` and the second to the second, purely by position. That's why step 5 keeps the results in the calls' order. If the harness put them in the wrong order, the model would read `calc.py` as `search`'s result. LM Studio accepted exactly that in the test described in 6a, so nothing would warn you.
- **The empty `<think>` block is where reply 1's thinking was.** As in lesson 1, the history doesn't keep `reasoning_content`.
- **Everything before the new assistant turn is exactly as in request 1.**

### 6c. What the model writes

```text
Let's take a look at calc.py and app/billing.py to understand what it outputs.
</think>

<tool_call>
<function=read_file>
<parameter=path>
calc.py
</parameter>
</function>
</tool_call>
<tool_call>
<function=read_file>
<parameter=path>
app/billing.py
</parameter>
</function>
</tool_call>
```

Two `read_file` calls this time. Reading `calc.py` makes sense: it's the only way to see what it prints, short of running it. Reading `app/billing.py` adds nothing new, since `search` had already shown that it defines the function. Models often double-check like this. Each extra call costs a little, and everything it returns is sent again with every later request.

### 6d. What comes back

The reply took **0.857 s**:

```json
{
  "finish_reason": "tool_calls",
  "index": 0,
  "logprobs": null,
  "message": {
    "content": "",
    "refusal": null,
    "role": "assistant",
    "annotations": null,
    "audio": null,
    "function_call": null,
    "tool_calls": [
      {
        "id": "ETBC8FI1yAUQV7CqLMTWc3qf3auxgVCF",
        "function": {
          "arguments": "{\"path\":\"calc.py\"}",
          "name": "read_file"
        },
        "type": "function"
      },
      {
        "id": "51cREwXbpZ9XDvCRLAOVfGS0PdliOO99",
        "function": {
          "arguments": "{\"path\":\"app/billing.py\"}",
          "name": "read_file"
        },
        "type": "function"
      }
    ],
    "reasoning_content": "Let's take a look at calc.py and app/billing.py to understand what it outputs."
  }
}
```

with `prompt_tokens=970, completion_tokens=76` (`reasoning_tokens=19`). Two calls again, each with a new id. `message_to_dict` appends it, and the loop goes on to run them.

## Step 7. The harness runs `read_file` twice

`read_file` is lesson 1's tool with one change: it reads the file as UTF-8, and a file that isn't valid UTF-8 returns an error string instead of raising.

```python
# agent/tools/files.py
def make_read_file(ws: Workspace) -> Tool:
    def read_file(path: str, offset: int = 1, limit: int = 2000) -> str:
        p = ws.resolve(path)
        if not p.is_file():
            return f"Error: file not found: {path}"
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            return f"Error: {path} is not a UTF-8 text file."
        start = max(offset, 1) - 1
        chosen = lines[start:start + limit]
        return "\n".join(f"{n:>6}\t{line}" for n, line in enumerate(chosen, start + 1))
    ...
```

**Why the change:** in lesson 1, asking for a `.png` would have raised `UnicodeDecodeError` and ended the run with a traceback. Now `search` finds file names, and `list_files` lists every file, images included, so a model is much more likely to try to read one. The error tells it plainly what went wrong. `encoding="utf-8"` is given explicitly so the result doesn't depend on the machine's locale settings.

The two calls return, in order:

```
     1	def total(items):
     2	    return sum(items)
     3	
     4	print(total([1, 2]))
     5	print(total([3]))
```

```
     1	def compute_invoice_total(items):
     2	    return sum(items)
```

Line 3 of `calc.py` is empty, so its line is just the number and a tab. The history now holds seven messages: the four from step 5, the second assistant message, and these two `tool` messages, which carry ids `ETBC8FI1...` and `51cREwXb...`:

```python
self.messages == [
    {"role": "user", "content": "Which files use compute_invoice_total, and what does calc.py print when you run it?"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "KMq4sxpdbARQSOCJpygaoZgyamuv0Wbf", "type": "function",
         "function": {"name": "search", "arguments": "{\"pattern\":\"compute_invoice_total\"}"}},
        {"id": "GNb9Ff6rSfAJiuCTZ5ApVTWnHsKlN1i4", "type": "function",
         "function": {"name": "list_files", "arguments": "{\"pattern\":\"**/calc.py\"}"}}]},
    {"role": "tool", "tool_call_id": "KMq4sxpdbARQSOCJpygaoZgyamuv0Wbf",
     "content": "app/billing.py:1: def compute_invoice_total(items):\napp/main.py:1: from app.billing import compute_invoice_total\napp/main.py:2: print(compute_invoice_total([1]))"},
    {"role": "tool", "tool_call_id": "GNb9Ff6rSfAJiuCTZ5ApVTWnHsKlN1i4",
     "content": "calc.py"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "ETBC8FI1yAUQV7CqLMTWc3qf3auxgVCF", "type": "function",
         "function": {"name": "read_file", "arguments": "{\"path\":\"calc.py\"}"}},
        {"id": "51cREwXbpZ9XDvCRLAOVfGS0PdliOO99", "type": "function",
         "function": {"name": "read_file", "arguments": "{\"path\":\"app/billing.py\"}"}}]},
    {"role": "tool", "tool_call_id": "ETBC8FI1yAUQV7CqLMTWc3qf3auxgVCF",
     "content": "     1\tdef total(items):\n     2\t    return sum(items)\n     3\t\n     4\tprint(total([1, 2]))\n     5\tprint(total([3]))"},
    {"role": "tool", "tool_call_id": "51cREwXbpZ9XDvCRLAOVfGS0PdliOO99",
     "content": "     1\tdef compute_invoice_total(items):\n     2\t    return sum(items)"},
]
```

## Step 8. Request 3: the model works out the answer, then wants to check it

### 8a. The request the harness sends

```json
{
  "model": "qwen/qwen3.8-27b",
  "messages": [
    {
      "role": "user",
      "content": "Which files use compute_invoice_total, and what does calc.py print when you run it?"
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "KMq4sxpdbARQSOCJpygaoZgyamuv0Wbf",
          "type": "function",
          "function": {
            "name": "search",
            "arguments": "{\"pattern\":\"compute_invoice_total\"}"
          }
        },
        {
          "id": "GNb9Ff6rSfAJiuCTZ5ApVTWnHsKlN1i4",
          "type": "function",
          "function": {
            "name": "list_files",
            "arguments": "{\"pattern\":\"**/calc.py\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "KMq4sxpdbARQSOCJpygaoZgyamuv0Wbf",
      "content": "app/billing.py:1: def compute_invoice_total(items):\napp/main.py:1: from app.billing import compute_invoice_total\napp/main.py:2: print(compute_invoice_total([1]))"
    },
    {
      "role": "tool",
      "tool_call_id": "GNb9Ff6rSfAJiuCTZ5ApVTWnHsKlN1i4",
      "content": "calc.py"
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "ETBC8FI1yAUQV7CqLMTWc3qf3auxgVCF",
          "type": "function",
          "function": {
            "name": "read_file",
            "arguments": "{\"path\":\"calc.py\"}"
          }
        },
        {
          "id": "51cREwXbpZ9XDvCRLAOVfGS0PdliOO99",
          "type": "function",
          "function": {
            "name": "read_file",
            "arguments": "{\"path\":\"app/billing.py\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "ETBC8FI1yAUQV7CqLMTWc3qf3auxgVCF",
      "content": "     1\tdef total(items):\n     2\t    return sum(items)\n     3\t\n     4\tprint(total([1, 2]))\n     5\tprint(total([3]))"
    },
    {
      "role": "tool",
      "tool_call_id": "51cREwXbpZ9XDvCRLAOVfGS0PdliOO99",
      "content": "     1\tdef compute_invoice_total(items):\n     2\t    return sum(items)"
    }
  ],
  "tools": [
    {
      "type": "function",
      "function": {
        "name": "read_file",
        "description": "Read a text file. Returns numbered lines. Use offset (1-based line) and limit to read part of a large file.",
        "parameters": {
          "type": "object",
          "properties": {
            "path": {"type": "string", "description": "File path"},
            "offset": {"type": "integer", "description": "First line to read (1-based)"},
            "limit": {"type": "integer", "description": "Maximum number of lines"}
          },
          "required": ["path"]
        }
      }
    },
    {
      "type": "function",
      "function": {
        "name": "list_files",
        "description": "List files (not directories) under a directory, one relative path per line, sorted. Use pattern to filter, e.g. '**/*.py'. Skips .git, .venv, __pycache__ and node_modules. Use this to find out what exists; use search to find what files contain.",
        "parameters": {
          "type": "object",
          "properties": {
            "pattern": {"type": "string", "description": "Glob pattern relative to path (default '**/*')"},
            "path": {"type": "string", "description": "Directory to list (default: the project root)"}
          }
        }
      }
    },
    {
      "type": "function",
      "function": {
        "name": "search",
        "description": "Search file contents with a Python regular expression. Returns lines as 'path:lineno: text'. Use glob (e.g. '*.py') to limit which files are searched. Use this to find where something is defined or used; use list_files to find files by name.",
        "parameters": {
          "type": "object",
          "properties": {
            "pattern": {"type": "string", "description": "Regular expression to look for"},
            "path": {"type": "string", "description": "File or directory to search (default: the project root)"},
            "glob": {"type": "string", "description": "Only search files matching this glob, e.g. '*.py'"}
          },
          "required": ["pattern"]
        }
      }
    },
    {
      "type": "function",
      "function": {
        "name": "bash",
        "description": "Run a shell command with bash in the project root. Returns combined stdout and stderr followed by the exit code. Commands that run longer than timeout seconds (default 30) are killed. Use it for running tests and other programs; prefer read_file, list_files and search for looking at files.",
        "parameters": {
          "type": "object",
          "properties": {
            "command": {"type": "string", "description": "The command line to run"},
            "timeout": {"type": "integer", "description": "Seconds before the command is killed (default 30)"}
          },
          "required": ["command"]
        }
      }
    }
  ]
}
```

### 8b. Inside LM Studio: what the chat template made of it

```text
<|im_start|>system
Reasoning effort is set to xhigh. Please think carefully through the task, validate key assumptions, consider plausible alternatives, and prioritize correctness, consistency, and clarity in the final answer.

# Tools

You have access to the following functions:

<tools>
{"type": "function", "function": {"name": "read_file", "description": "Read a text file. Returns numbered lines. Use offset (1-based line) and limit to read part of a large file.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "offset": {"type": "integer", "description": "First line to read (1-based)"}, "limit": {"type": "integer", "description": "Maximum number of lines"}}, "required": ["path"]}}}
{"type": "function", "function": {"name": "list_files", "description": "List files (not directories) under a directory, one relative path per line, sorted. Use pattern to filter, e.g. '**/*.py'. Skips .git, .venv, __pycache__ and node_modules. Use this to find out what exists; use search to find what files contain.", "parameters": {"type": "object", "properties": {"pattern": {"type": "string", "description": "Glob pattern relative to path (default '**/*')"}, "path": {"type": "string", "description": "Directory to list (default: the project root)"}}}}}
{"type": "function", "function": {"name": "search", "description": "Search file contents with a Python regular expression. Returns lines as 'path:lineno: text'. Use glob (e.g. '*.py') to limit which files are searched. Use this to find where something is defined or used; use list_files to find files by name.", "parameters": {"type": "object", "properties": {"pattern": {"type": "string", "description": "Regular expression to look for"}, "path": {"type": "string", "description": "File or directory to search (default: the project root)"}, "glob": {"type": "string", "description": "Only search files matching this glob, e.g. '*.py'"}}, "required": ["pattern"]}}}
{"type": "function", "function": {"name": "bash", "description": "Run a shell command with bash in the project root. Returns combined stdout and stderr followed by the exit code. Commands that run longer than timeout seconds (default 30) are killed. Use it for running tests and other programs; prefer read_file, list_files and search for looking at files.", "parameters": {"type": "object", "properties": {"command": {"type": "string", "description": "The command line to run"}, "timeout": {"type": "integer", "description": "Seconds before the command is killed (default 30)"}}, "required": ["command"]}}}
</tools>

If you choose to call a function ONLY reply in the following format with NO suffix:

<tool_call>
<function=example_function_name>
<parameter=example_parameter_1>
value_1
</parameter>
<parameter=example_parameter_2>
This is the value for the second parameter
that can span
multiple lines
</parameter>
</function>
</tool_call>

<IMPORTANT>
Reminder:
- Function calls MUST follow the specified format: an inner <function=...></function> block must be nested within <tool_call></tool_call> XML tags
- Required parameters MUST be specified
- You may provide optional reasoning for your function call in natural language BEFORE the function call, but NOT after
- If there is no function call available, answer the question like normal with your current knowledge and do not tell the user about function calls
</IMPORTANT><|im_end|>
<|im_start|>user
Which files use compute_invoice_total, and what does calc.py print when you run it?<|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=search>
<parameter=pattern>
compute_invoice_total
</parameter>
</function>
</tool_call>
<tool_call>
<function=list_files>
<parameter=pattern>
**/calc.py
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
app/billing.py:1: def compute_invoice_total(items):
app/main.py:1: from app.billing import compute_invoice_total
app/main.py:2: print(compute_invoice_total([1]))
</tool_response>
<tool_response>
calc.py
</tool_response><|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=read_file>
<parameter=path>
calc.py
</parameter>
</function>
</tool_call>
<tool_call>
<function=read_file>
<parameter=path>
app/billing.py
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
1	def total(items):
     2	    return sum(items)
     3	
     4	print(total([1, 2]))
     5	print(total([3]))
</tool_response>
<tool_response>
1	def compute_invoice_total(items):
     2	    return sum(items)
</tool_response><|im_end|>
<|im_start|>assistant
<think>
```

That's **1101 tokens**, 131 more than request 2. Notice again:

- **Each result's first line lost its leading spaces** (`1\tdef total(items):`), while lines 2 onward keep theirs. The template trims the start and end of each result, as it did in lesson 1. The model copes, but it isn't reading exactly what `read_file` returned.
- **The prompt now holds both earlier rounds**, each as an assistant turn followed by a user turn of results. Requests 1 and 2 are repeated in full inside it.

### 8c. What the model writes

```text
calc.py outputs total([1, 2]) = 3 and total([3]) = 3. So it outputs the following:
3
3

Let me quickly confirm by running it.
</think>

<tool_call>
<function=bash>
<parameter=command>
python3 calc.py
</parameter>
</function>
</tool_call>
```

The model already had the answer from reading the code, and its thinking says so. It still asked to run the file to "quickly confirm". The question asked what `calc.py` prints "when you run it", and the `bash` description says to use it "for running tests and other programs", so running it is a reasonable choice. It also means you'll be asked a question in the next step.

### 8d. What comes back

The reply took **0.947 s**:

```json
{
  "finish_reason": "tool_calls",
  "index": 0,
  "logprobs": null,
  "message": {
    "content": "",
    "refusal": null,
    "role": "assistant",
    "annotations": null,
    "audio": null,
    "function_call": null,
    "tool_calls": [
      {
        "id": "AodMl7smxdoPQEzlceSoXEKVLIz2TVo9",
        "function": {
          "arguments": "{\"command\":\"python3 calc.py\"}",
          "name": "bash"
        },
        "type": "function"
      }
    ],
    "reasoning_content": "calc.py outputs total([1, 2]) = 3 and total([3]) = 3. So it outputs the following:\n3\n3\n\nLet me quickly confirm by running it."
  }
}
```

with `prompt_tokens=1101, completion_tokens=73` (`reasoning_tokens=39`). One call, to `bash`, with `command` and no `timeout`, so the default of 30 seconds applies.

## Step 9. `bash` asks you, then runs the command

`dispatch` calls `bash(command="python3 calc.py")`:

```python
# agent/tools/shell.py
def make_bash(ws: Workspace, confirm: Callable[[str], bool] | None = None) -> Tool:
    def bash(command: str, timeout: int = 30) -> str:
        if confirm is not None and not confirm(command):
            return "Error: the user declined to run this command."
        code, output = _run(ws, command, timeout)
        if code is None:
            return f"{output}\n[timed out after {timeout}s]"
        return f"{output}\n[exit code: {code}]"
    ...
```

### 9a. The question

`confirm` is `_confirm_bash` from step 2, so the run stops and the terminal shows:

```
Run this command?
  python3 calc.py
 [y/n] (n): y
```

The `y` is the answer. For this page, a small script typed it: it answered `y` only to `python3 calc.py` (or `python calc.py`) and would have answered `n` to anything else. At your terminal, you type it yourself. `Confirm.ask` returns `True`, so `bash` goes on to run the command.

**Why it's written this way:**

- **The question comes before anything runs.** If you answer `n` (or just press Enter, because `default=False`), the command never starts, and the model gets the result `Error: the user declined to run this command.` That's an ordinary tool result. The model reads it and carries on, usually by finding another way to answer.
- **`escape(command)`** stops `rich` from treating parts of the command as formatting. A command containing `[red]` would otherwise show differently from what will actually run, and you need to see exactly what will run.
- **This is the only safety in lesson 2.** There's no sandbox and no list of allowed commands. Lesson 5 adds both, and lets you approve commands like `pytest` once instead of every time.
- **The time you take to answer isn't in any log timing.** `duration_s` measures only the HTTP request. Here the script answered at once, so the gap between request 3's reply and request 4 was about 0.02 s. A person typing takes longer, and the model server just waits.

### 9b. `_run`: running the command

```python
# agent/tools/shell.py
MAX_CAPTURE = 1_000_000  # bytes kept from a command; dispatch truncates what the model sees


def _run(ws: Workspace, command: str, timeout: int) -> tuple[int | None, str]:
    """Run ``command`` with bash in the workspace. Returns (exit code, output);
    the exit code is None when the command timed out and was killed."""
    proc = subprocess.Popen(["bash", "-c", command], cwd=ws.root, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            start_new_session=True)  # own process group, so we can kill it all
    chunks: list[bytes] = []

    def drain() -> None:
        kept = 0
        while True:
            data = proc.stdout.read1(65536)
            if not data:
                return
            if kept < MAX_CAPTURE:
                chunks.append(data[:MAX_CAPTURE - kept])
                kept += len(chunks[-1])

    reader = threading.Thread(target=drain, daemon=True)
    reader.start()
    try:
        code: int | None = proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        code = None
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()
    reader.join(timeout=2)
    proc.stdout.close()
    return code, b"".join(chunks).decode("utf-8", errors="replace")
```

What happens with `python3 calc.py`:

1. **`Popen`** starts `bash -c "python3 calc.py"` in `/tmp/scratch2` (`cwd=ws.root`), so `calc.py` is found relative to the project. The command inherits the agent's environment. Because the agent was started with `uv run`, the course's `.venv/bin` is first on `PATH`, so `python3` is the course's virtual-environment Python (3.10 on the machine used here), not necessarily your system's.
2. **The `drain` thread** reads the output as it arrives, in pieces of up to 64 KB, and keeps at most 1 MB of it.
3. **`proc.wait(timeout=30)`** waits for the command to finish. `calc.py` prints `3` twice and exits with code 0, well inside the 30 seconds.
4. **`reader.join`** waits for the thread to read the last of the output. `decode(..., errors="replace")` turns the bytes into text and replaces any bytes that aren't valid UTF-8 with `�` instead of raising.
5. `_run` returns `(0, "3\n3\n")`, and `bash` adds the exit code line:

```
3
3

[exit code: 0]
```

The empty line appears because the output already ended with a newline and the f-string adds another before `[exit code: ...]`. Then `truncate` leaves the result alone.

**Why it's written this way:**

- **The exit code is always in the result.** Many commands fail without printing anything, and only the exit code says so. Tests, `grep` and compilers all report through it.
- **stdout and stderr are combined** (`stderr=subprocess.STDOUT`), in the order they were printed, as they'd appear in a terminal. An error message makes sense next to the output before it.
- **`stdin=subprocess.DEVNULL`.** A command that waits for input gets "end of input" at once instead of waiting forever for a keyboard nobody is at.
- **`start_new_session=True` and `os.killpg`.** The command gets its own process group, and on timeout the whole group is killed. Killing only `bash` would leave a child such as `sleep` running and holding the output pipe open, and the call would hang anyway. `test_bash_timeout` checks exactly this.
- **A separate thread reads the output while the main thread waits**, and it keeps only `MAX_CAPTURE` bytes but goes on reading. `yes` can print gigabytes in 30 seconds. If nothing read the pipe, the command would block once the pipe filled up, and reading everything into memory could exhaust it. `dispatch` then cuts what the model sees down to 20,000 characters.
- **`_run` is separate from `bash`** and returns `(exit code or None, output)`. Lesson 5 builds on it to run the command inside a sandbox.

**Deliberately naive for now:** there's no sandbox, so an approved command can do anything you can do, anywhere. A background job (`cmd &`) keeps the call open until the job ends, because it still holds the output pipe. Answer `n` to those until lesson 5.

The history now holds nine messages. The last two are the third assistant message, with the `bash` call, and its result:

```python
self.messages == [
    {"role": "user", "content": "Which files use compute_invoice_total, and what does calc.py print when you run it?"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "KMq4sxpdbARQSOCJpygaoZgyamuv0Wbf", "type": "function",
         "function": {"name": "search", "arguments": "{\"pattern\":\"compute_invoice_total\"}"}},
        {"id": "GNb9Ff6rSfAJiuCTZ5ApVTWnHsKlN1i4", "type": "function",
         "function": {"name": "list_files", "arguments": "{\"pattern\":\"**/calc.py\"}"}}]},
    {"role": "tool", "tool_call_id": "KMq4sxpdbARQSOCJpygaoZgyamuv0Wbf",
     "content": "app/billing.py:1: def compute_invoice_total(items):\napp/main.py:1: from app.billing import compute_invoice_total\napp/main.py:2: print(compute_invoice_total([1]))"},
    {"role": "tool", "tool_call_id": "GNb9Ff6rSfAJiuCTZ5ApVTWnHsKlN1i4",
     "content": "calc.py"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "ETBC8FI1yAUQV7CqLMTWc3qf3auxgVCF", "type": "function",
         "function": {"name": "read_file", "arguments": "{\"path\":\"calc.py\"}"}},
        {"id": "51cREwXbpZ9XDvCRLAOVfGS0PdliOO99", "type": "function",
         "function": {"name": "read_file", "arguments": "{\"path\":\"app/billing.py\"}"}}]},
    {"role": "tool", "tool_call_id": "ETBC8FI1yAUQV7CqLMTWc3qf3auxgVCF",
     "content": "     1\tdef total(items):\n     2\t    return sum(items)\n     3\t\n     4\tprint(total([1, 2]))\n     5\tprint(total([3]))"},
    {"role": "tool", "tool_call_id": "51cREwXbpZ9XDvCRLAOVfGS0PdliOO99",
     "content": "     1\tdef compute_invoice_total(items):\n     2\t    return sum(items)"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "AodMl7smxdoPQEzlceSoXEKVLIz2TVo9", "type": "function",
         "function": {"name": "bash", "arguments": "{\"command\":\"python3 calc.py\"}"}}]},
    {"role": "tool", "tool_call_id": "AodMl7smxdoPQEzlceSoXEKVLIz2TVo9",
     "content": "3\n3\n\n[exit code: 0]"},
]
```

## Step 10. Request 4: the answer

### 10a. The request the harness sends

```json
{
  "model": "qwen/qwen3.8-27b",
  "messages": [
    {
      "role": "user",
      "content": "Which files use compute_invoice_total, and what does calc.py print when you run it?"
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "KMq4sxpdbARQSOCJpygaoZgyamuv0Wbf",
          "type": "function",
          "function": {
            "name": "search",
            "arguments": "{\"pattern\":\"compute_invoice_total\"}"
          }
        },
        {
          "id": "GNb9Ff6rSfAJiuCTZ5ApVTWnHsKlN1i4",
          "type": "function",
          "function": {
            "name": "list_files",
            "arguments": "{\"pattern\":\"**/calc.py\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "KMq4sxpdbARQSOCJpygaoZgyamuv0Wbf",
      "content": "app/billing.py:1: def compute_invoice_total(items):\napp/main.py:1: from app.billing import compute_invoice_total\napp/main.py:2: print(compute_invoice_total([1]))"
    },
    {
      "role": "tool",
      "tool_call_id": "GNb9Ff6rSfAJiuCTZ5ApVTWnHsKlN1i4",
      "content": "calc.py"
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "ETBC8FI1yAUQV7CqLMTWc3qf3auxgVCF",
          "type": "function",
          "function": {
            "name": "read_file",
            "arguments": "{\"path\":\"calc.py\"}"
          }
        },
        {
          "id": "51cREwXbpZ9XDvCRLAOVfGS0PdliOO99",
          "type": "function",
          "function": {
            "name": "read_file",
            "arguments": "{\"path\":\"app/billing.py\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "ETBC8FI1yAUQV7CqLMTWc3qf3auxgVCF",
      "content": "     1\tdef total(items):\n     2\t    return sum(items)\n     3\t\n     4\tprint(total([1, 2]))\n     5\tprint(total([3]))"
    },
    {
      "role": "tool",
      "tool_call_id": "51cREwXbpZ9XDvCRLAOVfGS0PdliOO99",
      "content": "     1\tdef compute_invoice_total(items):\n     2\t    return sum(items)"
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "AodMl7smxdoPQEzlceSoXEKVLIz2TVo9",
          "type": "function",
          "function": {
            "name": "bash",
            "arguments": "{\"command\":\"python3 calc.py\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "AodMl7smxdoPQEzlceSoXEKVLIz2TVo9",
      "content": "3\n3\n\n[exit code: 0]"
    }
  ],
  "tools": [
    {
      "type": "function",
      "function": {
        "name": "read_file",
        "description": "Read a text file. Returns numbered lines. Use offset (1-based line) and limit to read part of a large file.",
        "parameters": {
          "type": "object",
          "properties": {
            "path": {"type": "string", "description": "File path"},
            "offset": {"type": "integer", "description": "First line to read (1-based)"},
            "limit": {"type": "integer", "description": "Maximum number of lines"}
          },
          "required": ["path"]
        }
      }
    },
    {
      "type": "function",
      "function": {
        "name": "list_files",
        "description": "List files (not directories) under a directory, one relative path per line, sorted. Use pattern to filter, e.g. '**/*.py'. Skips .git, .venv, __pycache__ and node_modules. Use this to find out what exists; use search to find what files contain.",
        "parameters": {
          "type": "object",
          "properties": {
            "pattern": {"type": "string", "description": "Glob pattern relative to path (default '**/*')"},
            "path": {"type": "string", "description": "Directory to list (default: the project root)"}
          }
        }
      }
    },
    {
      "type": "function",
      "function": {
        "name": "search",
        "description": "Search file contents with a Python regular expression. Returns lines as 'path:lineno: text'. Use glob (e.g. '*.py') to limit which files are searched. Use this to find where something is defined or used; use list_files to find files by name.",
        "parameters": {
          "type": "object",
          "properties": {
            "pattern": {"type": "string", "description": "Regular expression to look for"},
            "path": {"type": "string", "description": "File or directory to search (default: the project root)"},
            "glob": {"type": "string", "description": "Only search files matching this glob, e.g. '*.py'"}
          },
          "required": ["pattern"]
        }
      }
    },
    {
      "type": "function",
      "function": {
        "name": "bash",
        "description": "Run a shell command with bash in the project root. Returns combined stdout and stderr followed by the exit code. Commands that run longer than timeout seconds (default 30) are killed. Use it for running tests and other programs; prefer read_file, list_files and search for looking at files.",
        "parameters": {
          "type": "object",
          "properties": {
            "command": {"type": "string", "description": "The command line to run"},
            "timeout": {"type": "integer", "description": "Seconds before the command is killed (default 30)"}
          },
          "required": ["command"]
        }
      }
    }
  ]
}
```

Nine messages: the question, then three rounds of an assistant message followed by its results.

### 10b. Inside LM Studio: what the chat template made of it

```text
<|im_start|>system
Reasoning effort is set to xhigh. Please think carefully through the task, validate key assumptions, consider plausible alternatives, and prioritize correctness, consistency, and clarity in the final answer.

# Tools

You have access to the following functions:

<tools>
{"type": "function", "function": {"name": "read_file", "description": "Read a text file. Returns numbered lines. Use offset (1-based line) and limit to read part of a large file.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "offset": {"type": "integer", "description": "First line to read (1-based)"}, "limit": {"type": "integer", "description": "Maximum number of lines"}}, "required": ["path"]}}}
{"type": "function", "function": {"name": "list_files", "description": "List files (not directories) under a directory, one relative path per line, sorted. Use pattern to filter, e.g. '**/*.py'. Skips .git, .venv, __pycache__ and node_modules. Use this to find out what exists; use search to find what files contain.", "parameters": {"type": "object", "properties": {"pattern": {"type": "string", "description": "Glob pattern relative to path (default '**/*')"}, "path": {"type": "string", "description": "Directory to list (default: the project root)"}}}}}
{"type": "function", "function": {"name": "search", "description": "Search file contents with a Python regular expression. Returns lines as 'path:lineno: text'. Use glob (e.g. '*.py') to limit which files are searched. Use this to find where something is defined or used; use list_files to find files by name.", "parameters": {"type": "object", "properties": {"pattern": {"type": "string", "description": "Regular expression to look for"}, "path": {"type": "string", "description": "File or directory to search (default: the project root)"}, "glob": {"type": "string", "description": "Only search files matching this glob, e.g. '*.py'"}}, "required": ["pattern"]}}}
{"type": "function", "function": {"name": "bash", "description": "Run a shell command with bash in the project root. Returns combined stdout and stderr followed by the exit code. Commands that run longer than timeout seconds (default 30) are killed. Use it for running tests and other programs; prefer read_file, list_files and search for looking at files.", "parameters": {"type": "object", "properties": {"command": {"type": "string", "description": "The command line to run"}, "timeout": {"type": "integer", "description": "Seconds before the command is killed (default 30)"}}, "required": ["command"]}}}
</tools>

If you choose to call a function ONLY reply in the following format with NO suffix:

<tool_call>
<function=example_function_name>
<parameter=example_parameter_1>
value_1
</parameter>
<parameter=example_parameter_2>
This is the value for the second parameter
that can span
multiple lines
</parameter>
</function>
</tool_call>

<IMPORTANT>
Reminder:
- Function calls MUST follow the specified format: an inner <function=...></function> block must be nested within <tool_call></tool_call> XML tags
- Required parameters MUST be specified
- You may provide optional reasoning for your function call in natural language BEFORE the function call, but NOT after
- If there is no function call available, answer the question like normal with your current knowledge and do not tell the user about function calls
</IMPORTANT><|im_end|>
<|im_start|>user
Which files use compute_invoice_total, and what does calc.py print when you run it?<|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=search>
<parameter=pattern>
compute_invoice_total
</parameter>
</function>
</tool_call>
<tool_call>
<function=list_files>
<parameter=pattern>
**/calc.py
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
app/billing.py:1: def compute_invoice_total(items):
app/main.py:1: from app.billing import compute_invoice_total
app/main.py:2: print(compute_invoice_total([1]))
</tool_response>
<tool_response>
calc.py
</tool_response><|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=read_file>
<parameter=path>
calc.py
</parameter>
</function>
</tool_call>
<tool_call>
<function=read_file>
<parameter=path>
app/billing.py
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
1	def total(items):
     2	    return sum(items)
     3	
     4	print(total([1, 2]))
     5	print(total([3]))
</tool_response>
<tool_response>
1	def compute_invoice_total(items):
     2	    return sum(items)
</tool_response><|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=bash>
<parameter=command>
python3 calc.py
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
3
3

[exit code: 0]
</tool_response><|im_end|>
<|im_start|>assistant
<think>
```

That's **1158 tokens**, 57 more than request 3. The `bash` result went in exactly as `bash` returned it: the template trims only the start and end of a result, so the empty line before `[exit code: 0]` survives.

### 10c. What the model writes

````text
Let me summarize the findings.
</think>

**Files using `compute_invoice_total`:**
- `app/billing.py` — line 1: defines the function (`def compute_invoice_total(items):`)
- `app/main.py` — line 1: imports it; line 2: calls it with `print(compute_invoice_total([1]))`

**What `calc.py` prints** (verified by running it):
```
3
3
```
`calc.py` is separate from `compute_invoice_total` — it defines its own `total()` function, printing `sum([1, 2])` = 3 and `sum([3])` = 3.
````

Six tokens of thinking, then the answer. It wrote 145 tokens in all.

### 10d. What comes back

The reply took **1.495 s**:

```json
{
  "finish_reason": "stop",
  "index": 0,
  "logprobs": null,
  "message": {
    "content": "**Files using `compute_invoice_total`:**\n- `app/billing.py` — line 1: defines the function (`def compute_invoice_total(items):`)\n- `app/main.py` — line 1: imports it; line 2: calls it with `print(compute_invoice_total([1]))`\n\n**What `calc.py` prints** (verified by running it):\n```\n3\n3\n```\n`calc.py` is separate from `compute_invoice_total` — it defines its own `total()` function, printing `sum([1, 2])` = 3 and `sum([3])` = 3.",
    "refusal": null,
    "role": "assistant",
    "annotations": null,
    "audio": null,
    "function_call": null,
    "tool_calls": [],
    "reasoning_content": "Let me summarize the findings."
  }
}
```

with `prompt_tokens=1158, completion_tokens=145` (`reasoning_tokens=6`). `finish_reason` is `"stop"` and `tool_calls` is `[]`.

## Step 11. No tool calls, so the loop ends and the answer is printed

`message_to_dict` appends the answer, so the history ends with ten messages:

```python
self.messages == [
    {"role": "user", "content": "Which files use compute_invoice_total, and what does calc.py print when you run it?"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "KMq4sxpdbARQSOCJpygaoZgyamuv0Wbf", "type": "function",
         "function": {"name": "search", "arguments": "{\"pattern\":\"compute_invoice_total\"}"}},
        {"id": "GNb9Ff6rSfAJiuCTZ5ApVTWnHsKlN1i4", "type": "function",
         "function": {"name": "list_files", "arguments": "{\"pattern\":\"**/calc.py\"}"}}]},
    {"role": "tool", "tool_call_id": "KMq4sxpdbARQSOCJpygaoZgyamuv0Wbf",
     "content": "app/billing.py:1: def compute_invoice_total(items):\napp/main.py:1: from app.billing import compute_invoice_total\napp/main.py:2: print(compute_invoice_total([1]))"},
    {"role": "tool", "tool_call_id": "GNb9Ff6rSfAJiuCTZ5ApVTWnHsKlN1i4",
     "content": "calc.py"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "ETBC8FI1yAUQV7CqLMTWc3qf3auxgVCF", "type": "function",
         "function": {"name": "read_file", "arguments": "{\"path\":\"calc.py\"}"}},
        {"id": "51cREwXbpZ9XDvCRLAOVfGS0PdliOO99", "type": "function",
         "function": {"name": "read_file", "arguments": "{\"path\":\"app/billing.py\"}"}}]},
    {"role": "tool", "tool_call_id": "ETBC8FI1yAUQV7CqLMTWc3qf3auxgVCF",
     "content": "     1\tdef total(items):\n     2\t    return sum(items)\n     3\t\n     4\tprint(total([1, 2]))\n     5\tprint(total([3]))"},
    {"role": "tool", "tool_call_id": "51cREwXbpZ9XDvCRLAOVfGS0PdliOO99",
     "content": "     1\tdef compute_invoice_total(items):\n     2\t    return sum(items)"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "AodMl7smxdoPQEzlceSoXEKVLIz2TVo9", "type": "function",
         "function": {"name": "bash", "arguments": "{\"command\":\"python3 calc.py\"}"}}]},
    {"role": "tool", "tool_call_id": "AodMl7smxdoPQEzlceSoXEKVLIz2TVo9",
     "content": "3\n3\n\n[exit code: 0]"},
    {"role": "assistant", "content": "**Files using `compute_invoice_total`:**\n- `app/billing.py` — line 1: defines the function (`def compute_invoice_total(items):`)\n- `app/main.py` — line 1: imports it; line 2: calls it with `print(compute_invoice_total([1]))`\n\n**What `calc.py` prints** (verified by running it):\n```\n3\n3\n```\n`calc.py` is separate from `compute_invoice_total` — it defines its own `total()` function, printing `sum([1, 2])` = 3 and `sum([3])` = 3."},
]
```

`message.tool_calls` is empty, so `run` returns:

```python
TurnResult(final_text="**Files using `compute_invoice_total`:**\n- `app/billing.py` ...",
           stop_reason="done", turns=4,
           usage=Usage(prompt_tokens=4076, completion_tokens=403), error=None)
```

`prompt_tokens` is 847 + 970 + 1101 + 1158 = **4076**. The model wrote 403 tokens, but read about ten times as many, because each request carries everything before it. The three schemas added in this lesson cost about 450 tokens per request (the lesson's "Try it live" measured 375 tokens for "Say hi." with one tool and 832 with four), so roughly 1,800 of the 4,076 were spent on them. Lesson 8 deals with the history's growth. The schemas' cost is the reason the lesson's "Try it live" has you measure it.

`_ask` prints `result.final_text`. The whole terminal session, after the command, looked like this:

````
Run this command?
  python3 calc.py
 [y/n] (n): y
**Files using `compute_invoice_total`:**
- `app/billing.py` — line 1: defines the function (`def compute_invoice_total(items):`)
- `app/main.py` — line 1: imports it; line 2: calls it with `print(compute_invoice_total([1]))`

**What `calc.py` prints** (verified by running it):
```
3
3
```
`calc.py` is separate from `compute_invoice_total` — it defines its own `total()` function, printing `sum([1, 2])` = 3 and `sum([3])` = 3.
````

The answer is Markdown, printed as plain text. Lesson 7's terminal renders it.

The model's answer is right, and it's worth checking how it knew each part:

| Part of the answer | Where it came from |
|---|---|
| `app/billing.py` line 1 defines it; `app/main.py` lines 1 and 2 import and call it | `search` (step 5a), directly |
| `calc.py` prints `3` and `3` | read in `calc.py` (step 7), then confirmed by `bash` (step 9) |
| `calc.py` has its own `total()` and doesn't use `compute_invoice_total` | `read_file` (step 7), and `search` finding no match in `calc.py` |

The run took about 4.8 s of model time in all: 1.536 + 0.857 + 0.947 + 1.495.

## Afterwards: reading the log

```
uv run python -m agent log
```

works exactly as in [lesson 1](../01-the-loop/walkthrough.md#afterwards-reading-the-log). For this run it prints:

````
[main] 2026-11-28T18:47:29.328533  1.536s  1 messages  prompt=847 completion=109  finish=tool_calls
  reasoning: What the user is asking is:
1. Which files use `compute_invoice_total`
2. What is output when `calc.py` is executed

Let's search for the usage sites of `compute_invoice_total` and check calc.py.
  tool call KMq4sxpdbARQSOCJpygaoZgyamuv0Wbf: search({"pattern":"compute_invoice_total"})
  tool call GNb9Ff6rSfAJiuCTZ5ApVTWnHsKlN1i4: list_files({"pattern":"**/calc.py"})
[main] 2026-11-28T18:47:30.186199  0.857s  4 messages  prompt=970 completion=76  finish=tool_calls
  reasoning: Let's take a look at calc.py and app/billing.py to understand what it outputs.
  tool call ETBC8FI1yAUQV7CqLMTWc3qf3auxgVCF: read_file({"path":"calc.py"})
  tool call 51cREwXbpZ9XDvCRLAOVfGS0PdliOO99: read_file({"path":"app/billing.py"})
[main] 2026-11-28T18:47:31.133451  0.947s  7 messages  prompt=1101 completion=73  finish=tool_calls
  reasoning: calc.py outputs total([1, 2]) = 3 and total([3]) = 3. So it outputs the following:
3
3

Let me quickly confirm by running it.
  tool call AodMl7smxdoPQEzlceSoXEKVLIz2TVo9: bash({"command":"python3 calc.py"})
[main] 2026-11-28T18:47:32.647152  1.495s  9 messages  prompt=1158 completion=145  finish=stop
  reasoning: Let me summarize the findings.
  content: **Files using `compute_invoice_total`:**
- `app/billing.py` — line 1: defines the function (`def compute_invoice_total(items):`)
- `app/main.py` — line 1: imports it; line 2: calls it with `print(compute_invoice_total([1]))`

**What `calc.py` prints** (verified by running it):
```
3
3
```
`calc.py` is separate from `compute_invoice_total` — it defines its own `total()` function, printing `sum([1, 2])` = 3 and `sum([3])` = 3.
````

"1 messages", "4 messages", "7 messages" and "9 messages" are the history's length when each request was sent. A reply with two calls prints two `tool call` lines. The log doesn't contain your `y`: it records requests and replies, and the question happened between them. You can only infer it from the `bash` result that request 4 sent.

## What the caps and errors look like

This run never hit a limit or an error. These results come from calling this folder's tools directly, through `dispatch`, on the same project (with a small binary file, `logo.png`, added for the `read_file` row). They're what a model would get back:

| Call | Result |
|---|---|
| `bash({"command": "yes \| head -c 50000"})` | 20,038 characters: the first 10,000 (`y\ny\n...`), then `\n[... 30015 characters truncated ...]\n`, then the last 10,000, ending `y\n\n[exit code: 0]`. The output was 50,000 characters plus the 15-character exit code line. |
| `bash({"command": "echo start; sleep 100", "timeout": 2})` | `start\n\n[timed out after 2s]`, after 2.00 s. The `sleep` was killed along with `bash`. |
| `bash({"command": "python3 app/main.py"})` | A `ModuleNotFoundError: No module named 'app'` traceback, then `[exit code: 1]`. Run as a script, `app/main.py` can't import `app.billing`; `python3 -m app.main` would work. The traceback reaches the model because stderr is combined with stdout. |
| `bash(...)` when you answer `n` | `Error: the user declined to run this command.` |
| `search({"pattern": "def (compute"})` | `Error: invalid regular expression: missing ), unterminated subpattern at position 4` |
| `search({"pattern": "helper", "glob": "*.py"})` | `app/util.py:1: def helper():`. `*.py` matched a file inside `app/`. |
| `list_files({"pattern": "*.py"})` | `calc.py` only: `list_files` uses the pattern as given. |
| `list_files({})` | All six files, sorted: `app/billing.py`, `app/main.py`, `app/util.py`, `calc.py`, `logo.png`, `notes.txt`. |
| `read_file({"path": "logo.png"})` | `Error: logo.png is not a UTF-8 text file.` |

Every one of these is a string the model can read and act on. None of them ends the run. That's the main idea behind lesson 2's tools: a tool's failures are part of what it returns. Lesson 3 extends it to failures that happen before the tool even runs.

## What the new functions return

The section above shows the caps and the errors. These are the ordinary cases, and a few surprises. They come from calling this folder's tools through `dispatch`, on a small folder made for the purpose:

```text
.env          KEY=beta
.git/config   beta
empty.txt     (nothing)
notes.txt     alpha, beta, gamma
pic.bin       not text
sub/a.py      beta = 1, Beta = 2
```

You can try one yourself from inside `solutions/02-tools`:

```
uv run python -c "from agent.tools.registry import truncate; print(truncate('abcdefghij', 4))"
```

**`truncate`**: is the result short enough?

| Text | Result |
|---|---|
| 20,000 characters | unchanged |
| 20,001 characters | 20,034 characters: cutting one character and adding the note makes it *longer* |
| 50,000 characters | 20,038 characters |
| `abcdefghij`, with a limit of 4 | `ab`, then `[... 6 characters truncated ...]`, then `ij` |

It keeps both ends because the start says what something is, and the end often holds the error.

**`read_file`** on `notes.txt`:

| Arguments | Lines returned |
|---|---|
| none | 1 to 3 |
| `offset: 2` | 2 and 3, with their real numbers |
| `offset: 2, limit: 1` | 2 |
| `offset: 0` or `offset: -5` | 1 to 3: anything below 1 counts as 1 |
| `offset: 99` | none: an empty string |
| `limit: -1` | 1 and 2: Python reads `-1` as "all but the last", and nothing checks for it |

| Other paths | Result |
|---|---|
| `empty.txt` | an empty string, the same as reading past the end. The model can't tell the two apart |
| `sub`, a folder | `Error: file not found: sub` |
| `../../etc/hostname` | **the real file**: nothing keeps the model inside the project until lesson 5 |

**`list_files`**:

| Arguments | Result |
|---|---|
| none | `.env`, `empty.txt`, `notes.txt`, `pic.bin`, `sub/a.py`: no `.git`, but hidden files are shown |
| `pattern: "*"` | the same without `sub/a.py`: one `*` doesn't go into folders |
| `path: "sub"` | `sub/a.py`: the path is from the project root, so the model can pass it straight to `read_file` |
| `pattern: "*.md"` | `No files found.` |
| `pattern: ".git/*"` | `No files found.`: skipped even when asked for |
| `path: "notes.txt"` | `Error: directory not found: notes.txt` |
| a folder with 620 files | 500 names, then `[120 more files not shown]` |

**`search`** for `beta`:

| Arguments | Result |
|---|---|
| `pattern: "beta"` | `.env:1: KEY=beta`, `notes.txt:2: beta`, `sub/a.py:1: beta = 1` |
| `pattern: "(?i)beta"` | those, and `sub/a.py:2: Beta = 2`: `(?i)` ignores case |
| `pattern: "^beta"` | only the lines that start with it, so not `.env` |
| with `path: "notes.txt"` | `notes.txt:2: beta`: a single file works too |
| with `path: "nope"` | `Error: path not found: nope` |
| `pattern: "delta"` | `No matches.` |
| `pattern: "a\nb"` | `No matches.`: it looks at one line at a time, so a pattern can't span two |
| a match in each of 620 files | 200 lines, then `[420 more matches not shown]` |

`pic.bin` contains the letters `beta` too. It isn't text, so it's skipped without a word. And the first row shows that a search can bring a secret from `.env` into the history.

"Nothing found" is always a sentence, never an empty string. An empty result could also mean that the tool is broken.

**`bash`**:

| Command | Result |
|---|---|
| `true` | an empty line, then `[exit code: 0]` |
| `nosuch` | `bash: line 1: nosuch: command not found`, then `[exit code: 127]` |
| `cd sub; pwd`, and then `pwd` in a second call | the second call is back in the project folder: each call is a new shell |
| `read x; echo got=[$x]` | `got=[]`: a command that waits for typing gets "end of input" at once, and doesn't hang |
| `sleep 3 & echo started` | `started`, but only after 3 seconds: the background job holds the output open (fixed in lesson 5) |

**`_confirm_bash`**: may the command run?

| You type | Returns |
|---|---|
| `y` or `Y` | `True` |
| `n`, or just Enter | `False` |
| `maybe`, or even `yes` | nothing yet: `Please enter Y or N`, and it asks again |
| Ctrl-D or Ctrl-C | nothing: it raises `EOFError` or `KeyboardInterrupt`, which ends the whole run |

**`dispatch`**, when the call itself is wrong. This is the gap lesson 3 closes:

| Call | What happens |
|---|---|
| `read_file` with `{oops` | raises `JSONDecodeError` |
| `read_file({"file": "x"})` | raises `TypeError: ... got an unexpected keyword argument 'file'` |
| `list_files({"pattern": "/tmp/*"})` | raises `NotImplementedError: Non-relative patterns are unsupported` |

## If something goes wrong

- **LM Studio's server isn't running:** request 1 raises `openai.APIConnectionError` and you get a traceback, as in lesson 1. Lesson 3 catches it. To fix it: `lms server start`.
- **You answered `n`:** the model gets `Error: the user declined to run this command.` and usually answers from what it read instead, often saying it couldn't run the file. That's the intended behaviour.
- **The run seems to hang after you answered `y`:** the command is still running. Wait for its timeout (30 s unless the model chose another), or press Ctrl+C, which ends the whole `ask` with a traceback in this version. The command itself runs in its own session, so the Ctrl+C doesn't reach it, and it carries on until it finishes. A command ending in `&` keeps the call open until the background job ends. Answer `n` to those.
- **The model sends arguments that aren't valid JSON, or a parameter a tool doesn't have:** `dispatch` raises and the run ends with a traceback, as in lesson 1. Lesson 3 fixes this.
- **A tool's answer looks wrong:** read the call and the result in the log before blaming the model. The lesson's "Break it" section describes a real case where the tool, not the model, was wrong.
- **The model takes a different route from this page:** that's normal. It may skip `list_files`, read fewer files, or not run `calc.py` at all. The shape (requests, tool calls, results, a final answer) is the same. [Why your run may take a different route](#why-your-run-may-take-a-different-route) explains why, and how to make your own runs repeatable.

## What this version deliberately leaves out

| Gap in this version | What goes wrong | Fixed in |
|---|---|---|
| `dispatch` raises on bad JSON or unknown arguments; a tool can still raise (for example `list_files` with an absolute glob) | one bad call ends the session with a traceback | lesson 3 |
| `while True:` with no limit, and no check for repeated calls | a confused model can keep calling tools forever | lesson 3 |
| A server error is a traceback | `ask` crashes instead of reporting the error | lesson 3 |
| No way to edit a file except through `bash` | edits are blind and unchecked | lesson 4 |
| `read_file`, `list_files` and `search` accept paths outside the project (`../x`, absolute paths) | the model can read and list anything your user account can | lesson 5 |
| `bash` isn't sandboxed; background jobs hang the call | an approved command can damage anything you own | lesson 5 |
| Asking is all-or-nothing, and only for `bash` | no "always allow `pytest`", no protection for other tools | lesson 5 |
| No system prompt | the model knows nothing about the project or how to work in it | lesson 6 |
| The history grows without limit | long sessions run out of context | lesson 8 |

## Words used above

These are the terms new in this walkthrough. The [lesson 1 walkthrough](../01-the-loop/walkthrough.md#words-used-above) explains the rest (request, turn, history, tool schema, chat template, special token, and so on).

| Term | Meaning here |
|---|---|
| **parallel tool calls** | Several tool calls in one reply. The harness runs them one after another, in order, and sends all the results in the next request. |
| **glob** | A file-name pattern: `*` matches any characters within one folder name, `**` matches any number of folders (including none). `**/calc.py` means "`calc.py` in any folder". |
| **regular expression** | A text pattern for searching, written in Python's `re` syntax. `compute_invoice_total` matches itself; `def \w+` matches any function definition. |
| **output cap / truncation** | Cutting a tool result down to `MAX_TOOL_OUTPUT` (20,000) characters, keeping the start and the end and saying how much was removed. |
| **exit code** | The number a program returns when it ends: 0 for success, anything else for failure. `bash` always reports it. |
| **stdout / stderr** | A program's two output streams: normal output and error messages. `bash` combines them in the order they were printed. |
| **process group** | A set of processes that can be signalled together. `bash` puts each command in its own, so a timeout kills the command and everything it started. |
| **pipe** | The channel a program's output flows through to the harness. If nobody reads it, it fills up and the program stops until someone does; that's why a thread drains it. |
| **`confirm_bash`** | The function the `bash` tool calls with the command text before running it. `True` runs it, `False` declines. `ask` passes one that asks you. |
| **sampling** | How the server turns the model's probabilities for the next token into one chosen token. With no settings in the request, LM Studio uses its own defaults, and the choice is random. |
| **temperature** | A sampling setting that reshapes the probabilities before the pick: below 1 favours the likeliest tokens, above 1 evens them out, 0 always takes the likeliest. Set with `AGENT_TEMPERATURE`. |
| **seed** | The starting point of the random-number generator the server picks tokens with. The same seed with the same request, model and server gives the same draws, so the same reply. Set with `AGENT_SEED`. |
| **read-only tool** | A tool that can't change anything (`read_file`, `list_files`, `search`). Marked with `read_only=True` now; lesson 5's permission rules use it. |
