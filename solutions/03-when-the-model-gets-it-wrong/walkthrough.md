# Walkthrough: one `ask`, through the lesson 3 code

This page follows one command from the moment you press Enter to the moment the answer is printed:

```
uv run python -m agent ask "Two checks, in order. First, call list_files with the pattern /tmp/scratch3/*.py exactly as written. Second, in one single reply, call read_file on notes.txt three times with identical arguments. Then tell me what every call returned." --root /tmp/scratch3
```

It assumes the lesson 3 reference solution (this folder's `agent/` package) is the `agent/` package being run. At each step it shows the code that runs, explains why that code is written the way it is, and shows the program's state afterwards. For every request to the model, it shows four things in full:

1. The JSON the harness sends.
2. The text LM Studio's chat template turns it into, which is what the model actually reads.
3. The text the model writes back.
4. The JSON LM Studio makes of that text.

Every request, reply, id, token count and timing below comes from one real run on 2026-11-30, against `qwen/qwen3.8-27b` in LM Studio. The rendered prompts and the model's raw output come from the same run, captured with `lms log stream`. The later sections (a dead server, a `400`, a `max_turns` stop, what LM Studio filtered out) come from real runs made the same morning, with this folder's code.

**Why this question.** Lesson 3 is about what happens when things go wrong, and with the 27B in LM Studio things rarely go wrong by themselves. The lesson README's own step-by-step run, a request for a missing file, never reached any of lesson 3's new checks. So this prompt asks for two things that are bound to fail: a glob that `list_files` can't handle, and the same call three times in a row. The model is cooperating here, not misbehaving, but the harness can't tell the difference: the code that runs is exactly the code that would catch a confused model. A first attempt, with a prompt asking for five kinds of bad call, showed something unexpected: LM Studio didn't let most of them through. "What LM Studio didn't let through" near the end shows that run.

This page builds on the walkthroughs for [lesson 1](../01-the-loop/walkthrough.md) and [lesson 2](../02-tools/walkthrough.md). The parts that are unchanged (starting Python, `argparse`, the config, the client, the tools themselves, the log) are summarised with a link back. The new parts are in full: `_dispatch` and `validate_args`, the loop guard, the request limit, and catching server errors.

## Running it yourself

The practice project is lesson 2's `scratch` fixture:

```
uv run python scripts/make_fixture.py scratch /tmp/scratch3
```

It holds `app/billing.py`, `app/main.py`, `app/util.py`, `calc.py` and `notes.txt` (three lines: `alpha`, `beta`, `gamma`). Then, as before:

- **It's your `agent/`**, because you've written lesson 3 yourself or copied this solution into it: run the command from the repository root.
- **Leave your `agent/` alone**: `cd solutions/03-when-the-model-gets-it-wrong` and run the same command there. That's how the run on this page was made, so its log is in that folder's `.agent/logs/`.

To watch what LM Studio turns each request into, run this in a second terminal first:

```
lms log stream -s model --filter input,output
```

### Why your run may differ from this page

`config.sampling()` returns `{}` (step 2), so the requests carry no `temperature` and no `seed`, and LM Studio samples with its own defaults. At each step the model gives every possible next token a probability, and the server draws one at random. The same request can get a different reply, and once one reply differs, every later request differs too. The [lesson 2 walkthrough](../02-tools/walkthrough.md#why-your-run-may-take-a-different-route) shows five runs of one question taking five different routes. This question tells the model exactly which calls to make, but it can still group them differently, for example spreading the three `read_file` calls over separate replies.

To make your own runs repeatable, put `AGENT_TEMPERATURE=0` (always the most likely token) or `AGENT_SEED=42` (random, but the same draws each time) in front of the command. Neither recreates this page's run, which used the default sampling.

To check your code against this page, compare **request 1**, not the route. It's built only from your code and the question, so with this solution's code it matches step 4a exactly, down to its 881 prompt tokens. Later requests hold the model's own replies, so they can differ even when your code is right.

## The code at a glance

To see what each new function gives back for different inputs, look at [What the new functions return](#what-the-new-functions-return), near the end of this page.

Eleven files, about 750 lines, plus an `agent/__init__.py` that holds only a docstring.

| File | Lines | What's in it | Changed since lesson 2? | Used in step |
|---|---|---|---|---|
| `agent/__main__.py` | 96 | `main`, `build_parser`, `_ask`, `_log`, `_smoke`, `_confirm_bash` | **yes**: `ask` reports failures on stderr and exits with 1 | 1, 2, 9, failures |
| `agent/loop.py` | 89 | `TurnResult`, `Agent`, `LOOP_THRESHOLD`, `LOOP_MESSAGE` | **yes**: request limit, loop guard, server errors caught | 2 to 9, failures |
| `agent/tools/registry.py` | 96 | `Tool`, `ToolRegistry` (`dispatch`, `_dispatch`), `validate_args`, `truncate` | **yes**: `dispatch` never raises; arguments are checked against the schema | 5, 7 |
| `agent/tools/files.py` | 142 | `read_file`, `list_files`, `search` | no | 5, 7 |
| `agent/tools/shell.py` | 76 | `bash` | no | 2 |
| `agent/tools/__init__.py` | 21 | `make_default_tools` | no | 2 |
| `agent/config.py` | 67 | `Config`, `load_config` | no | 2 |
| `agent/client.py` | 61 | `make_client`, `smoke_test` | no | 2 |
| `agent/workspace.py` | 13 | `Workspace` | no | 2 |
| `agent/messages.py` | 29 | `Usage`, `message_to_dict` | no | 4, 6, 8 |
| `agent/log.py` | 56 | `RequestLog` and the log readers | no | 2, afterwards |

**No tool changed.** All the new safety lives in two places that every call already passes through: `dispatch` and the loop. That's why it protects every tool, including ones written in later lessons.

## The big picture

The same three parties as before: **you**, **the harness** and **the model server**, which remembers nothing between requests. What's new is that every problem now becomes text for the model instead of a crash:

```
 you            harness (agent/)                                      LM Studio (the model)
  |  ask "..."    |                                                           |
  |-------------->|  request 1: [question] + 4 tool schemas                   |
  |               |---------------------------------------------------------->|
  |               |  reply 1: "call list_files(/tmp/scratch3/*.py)"           |
  |               |<----------------------------------------------------------|
  |               |  list_files raises NotImplementedError                    |
  |               |  _dispatch catches it: "Error: NotImplementedError: ..."  |
  |               |  request 2: [question, call, error] + schemas             |
  |               |---------------------------------------------------------->|
  |               |  reply 2: "call read_file(notes.txt)" x 3                 |
  |               |<----------------------------------------------------------|
  |               |  1st: runs   2nd: runs   3rd: refused by the loop guard   |
  |               |  request 3: [... 3 calls, 2 results + 1 error]            |
  |               |---------------------------------------------------------->|
  |               |  reply 3: the answer, no tool calls                       |
  |               |<----------------------------------------------------------|
  |  prints it    |                                                           |
  |<--------------|                                                           |
```

Here's the loop, with lesson 3's changes marked and this page's step numbers:

```python
# agent/loop.py, class Agent
def run(self, user_message: str) -> TurnResult:
    self.messages.append({"role": "user", "content": user_message})          # step 3
    usage = Usage()
    turns = 0
    self._last_call, self._repeats = None, 0                                  # NEW: reset the loop guard
    while turns < self.max_turns:                                             # NEW: was `while True:`
        try:                                                                  # NEW
            completion = self._request()                                      # steps 4, 6, 8
        except openai.APIError as exc:                                        # NEW: "When the server fails"
            return TurnResult("", "error", turns, usage, f"Model request failed: {exc}")
        turns += 1
        if completion.usage:
            usage += Usage(completion.usage.prompt_tokens, completion.usage.completion_tokens)
        message = completion.choices[0].message
        self.messages.append(message_to_dict(message))
        if not message.tool_calls:                                            # step 9
            if completion.choices[0].finish_reason == "length":               # NEW: "When the answer is cut off"
                return TurnResult(message.content or "", "truncated", turns, usage, CUT_OFF)
            return TurnResult(message.content or "", "done", turns, usage)
        for tc in message.tool_calls:                                         # steps 5 and 7
            self.messages.append({"role": "tool", "tool_call_id": tc.id,
                                  "content": self._run_tool_call(tc)})
    return TurnResult("", "max_turns", turns, usage)                          # NEW: "When the model never finishes"
```

There are now **four ways out** of `run`, one per `stop_reason`: `"done"` (the model answered), `"error"` (a request failed), `"max_turns"` (the limit was reached) and `"truncated"` (the answer was cut off). This run takes the first. The others are shown after step 9.

## Step 1. Python starts, and `argparse` reads the command

The same as lesson 1's [steps 1 and 2](../01-the-loop/walkthrough.md#step-1-python-starts-and-finds-the-package). `main` ends up calling `_ask(args)` with `args.prompt` set to the question and `args.root == "/tmp/scratch3"`.

## Step 2. `_ask` builds the agent

```python
# agent/__main__.py
def _ask(args) -> int:
    config = load_config()
    agent = Agent(make_client(config), config.model,
                  make_default_tools(Workspace(Path(args.root)),
                                     confirm_bash=_confirm_bash),
                  log=RequestLog.for_session(config.log_dir), sampling=config.sampling())
    result = agent.run(args.prompt)
    if result.stop_reason == "error":
        print(result.error, file=sys.stderr)
        return 1
    if result.stop_reason == "max_turns":
        print(f"Stopped after {result.turns} requests without a final answer.", file=sys.stderr)
        return 1
    print(result.final_text)
    if result.stop_reason == "truncated":
        print(result.error, file=sys.stderr)
        return 1
    return 0
```

Building the agent is the same as lesson 2's [step 2](../02-tools/walkthrough.md#step-2-_ask-builds-the-pieces-now-with-four-tools-and-a-question-for-you): the default config, a client pointed at LM Studio, the four tools with `_confirm_bash`, a log file named `20261130-112412.jsonl`, and no sampling settings. What happens after `run` is new, and step 9 comes back to it.

`Agent.__init__` gains three attributes:

```python
# agent/loop.py, class Agent
def __init__(self, client, model: str, tools: ToolRegistry, *,
             system: str | None = None, log: RequestLog | None = None, max_turns: int = 50,
             sampling: dict | None = None):
    self.client = client
    self.model = model
    self.tools = tools
    self.log = log
    self.sampling = dict(sampling or {})  # temperature, top_p, seed; empty: server defaults
    self.max_turns = max_turns
    self._last_call: tuple[str, str] | None = None
    self._repeats = 0
    self.messages: list[dict] = []
    if system:
        self.messages.append({"role": "system", "content": system})
```

- **`max_turns=50`**: the most requests one `run` may make. `_ask` doesn't pass it, so it's 50.
- **`_last_call` and `_repeats`**: the loop guard's memory, the previous call as `(name, arguments string)` and how many times in a row it has been asked for. The leading underscore marks them as the agent's own bookkeeping, not settings.

**Why 50:** it's this course's choice for a small local model, not anyone else's number. It's high enough that a real task never hits it, and low enough that a model going round in circles is stopped in minutes rather than hours.

## Step 3. The question goes into the history, and the guard is reset

`run` appends the question:

```python
self.messages == [
    {"role": "user", "content": "Two checks, in order. First, call list_files with the pattern /tmp/scratch3/*.py exactly as written. Second, in one single reply, call read_file on notes.txt three times with identical arguments. Then tell me what every call returned."},
]
```

then sets `usage = Usage(0, 0)`, `turns = 0`, and `self._last_call, self._repeats = None, 0`.

**Why the guard is reset in `run`, not only in `__init__`:** one `Agent` can `run` several times (lesson 7's chat does). A call repeated at the end of one question and the start of the next isn't the model being stuck, so each `run` starts counting afresh. The history itself carries over; only the counting restarts.

`turns < self.max_turns` is `0 < 50`, so the loop starts.

## Step 4. Request 1

`_request` is unchanged since lesson 1. What's new is the `try` around it in `run`. This request succeeds, so the `except` doesn't come into play until "When the server fails".

### 4a. The request the harness sends

From the first line of the log:

```json
{
  "model": "qwen/qwen3.8-27b",
  "messages": [
    {
      "role": "user",
      "content": "Two checks, in order. First, call list_files with the pattern /tmp/scratch3/*.py exactly as written. Second, in one single reply, call read_file on notes.txt three times with identical arguments. Then tell me what every call returned."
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

The same four tool schemas as in lesson 2. Nothing in them changed: lesson 3's checks happen after the model replies, inside the harness.

### 4b. Inside LM Studio: what the chat template made of it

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
Two checks, in order. First, call list_files with the pattern /tmp/scratch3/*.py exactly as written. Second, in one single reply, call read_file on notes.txt three times with identical arguments. Then tell me what every call returned.<|im_end|>
<|im_start|>assistant
<think>
```

That's **881 tokens**. The layout is the same as in lesson 2's [step 4b](../02-tools/walkthrough.md#4b-inside-lm-studio-what-the-chat-template-made-of-it): a system message written by the template, the four schemas, the call instructions, your question, and the generation prompt.

### 4c. What the model writes

```text
The user is asking me to do the following:
1. Call list_files with pattern `/tmp/scratch3/*.py` exactly as written.
2. In a single reply, call read_file with the same arguments on notes.txt three times.
3. Then tell them what each call returned.

Step 1 is independent. Step 2 (the three read_file calls on notes.txt) — is it independent of step 1? The instructions say "in order (in this order)" — first list_files, then the read_file calls. The three read_file calls are independent of each other, and can be done in a single reply.

But wait — the instructions say "in order. First… second…" So I should first do list_files, and after seeing its result, do the three read_file calls. Actually, the read_file calls don't depend on the output of list_files, but the user explicitly specified the order. To be safe, follow the order: first list_files, then (after seeing the result) the three read_file calls.

Actually, the three read_file calls are mutually independent, so they can be bundled into a single block. But they come after list_files. Let me do list_files first, wait for the result, and then in the next reply do the three read_file calls together.

Hmm, but the user said "in a single reply, call read_file with the same arguments on notes.txt three times." That is, in one reply, three read_file calls on notes.txt. Same arguments — meaning read_file(path="notes.txt") three times, no offset, no limit.

First, let me start with list_files.
</think>

<tool_call>
<function=list_files>
<parameter=pattern>
/tmp/scratch3/*.py
</parameter>
</function>
</tool_call>
```

The model spent 341 of its 378 tokens deciding whether to make the calls together or in order, settled on the order you asked for, and wrote one `list_files` call with the pattern exactly as given.

### 4d. What comes back

The reply took **4.096 s**, most of it thinking. Here's `completion.choices[0]`, from the log:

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
        "id": "JnxZcj67RAOgDOBbDpDgti8vVMp33eyS",
        "function": {
          "arguments": "{\"pattern\":\"/tmp/scratch3/*.py\"}",
          "name": "list_files"
        },
        "type": "function"
      }
    ],
    "reasoning_content": "The user is asking me to do the following:\n1. Call list_files with pattern `/tmp/scratch3/*.py` exactly as written.\n2. In a single reply, call read_file with the same arguments on notes.txt three times.\n3. Then tell them what each call returned.\n\nStep 1 is independent. Step 2 (the three read_file calls on notes.txt) — is it independent of step 1? The instructions say \"in order (in this order)\" — first list_files, then the read_file calls. The three read_file calls are independent of each other, and can be done in a single reply.\n\nBut wait — the instructions say \"in order. First… second…\" So I should first do list_files, and after seeing its result, do the three read_file calls. Actually, the read_file calls don't depend on the output of list_files, but the user explicitly specified the order. To be safe, follow the order: first list_files, then (after seeing the result) the three read_file calls.\n\nActually, the three read_file calls are mutually independent, so they can be bundled into a single block. But they come after list_files. Let me do list_files first, wait for the result, and then in the next reply do the three read_file calls together.\n\nHmm, but the user said \"in a single reply, call read_file with the same arguments on notes.txt three times.\" That is, in one reply, three read_file calls on notes.txt. Same arguments — meaning read_file(path=\"notes.txt\") three times, no offset, no limit.\n\nFirst, let me start with list_files."
  }
}
```

with `prompt_tokens=881, completion_tokens=378` (`reasoning_tokens=341`). `turns` becomes 1, and `message_to_dict` appends the call:

```python
self.messages == [
    {"role": "user", "content": "Two checks, in order. First, call list_files with the pattern /tmp/scratch3/*.py exactly as written. Second, in one single reply, call read_file on notes.txt three times with identical arguments. Then tell me what every call returned."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "JnxZcj67RAOgDOBbDpDgti8vVMp33eyS", "type": "function",
         "function": {"name": "list_files", "arguments": "{\"pattern\":\"/tmp/scratch3/*.py\"}"}}]},
]
```

## Step 5. The call goes through every check, and the tool raises

The `for` loop hands the call to `_run_tool_call`. There are now two layers between the model's call and the tool: the loop guard, then `dispatch`.

### 5a. The loop guard: a first call, so it runs

```python
# agent/loop.py
LOOP_THRESHOLD = 3
LOOP_MESSAGE = ("Error: you have made this exact call "
                f"{LOOP_THRESHOLD} times in a row. Try a different approach.")
CUT_OFF = ("The model's reply was cut off: it reached a token limit, or the context window is "
           "full.")

class Agent:
    ...
    def _run_tool_call(self, tool_call) -> str:
        """Run one tool call and return the result text. A call identical to the previous
        ``LOOP_THRESHOLD - 1`` calls is refused instead of executed."""
        fn = tool_call.function
        key = (fn.name, fn.arguments)
        self._repeats = self._repeats + 1 if key == self._last_call else 1
        self._last_call = key
        if self._repeats >= LOOP_THRESHOLD:
            return LOOP_MESSAGE
        return self.tools.dispatch(fn.name, fn.arguments)
```

`key` is `("list_files", '{"pattern":"/tmp/scratch3/*.py"}')`. `_last_call` is `None`, so they differ: `_repeats` becomes 1 and `_last_call` becomes this key. 1 is below 3, so the call goes on to `dispatch`. Step 7 shows the guard counting up.

### 5b. `dispatch` and `_dispatch`: never raise

```python
# agent/tools/registry.py, class ToolRegistry
def dispatch(self, name: str, raw_arguments: str) -> str:
    """Run a tool call and return text for the model. Never raises: every problem
    becomes an ``Error: ...`` string the model can read and react to."""
    return truncate(self._dispatch(name, raw_arguments))

def _dispatch(self, name: str, raw_arguments: str) -> str:
    tool = self.get(name)
    if tool is None:
        return (f"Error: unknown tool '{name}'. "
                f"Available tools: {', '.join(self.names())}")
    try:
        args = json.loads(raw_arguments)
    except json.JSONDecodeError as exc:
        return (f"Error: arguments were not valid JSON ({exc.msg}). "
                "Send the arguments as a JSON object.")
    if not isinstance(args, dict):
        return "Error: arguments must be a JSON object."
    errors = validate_args(tool.parameters, args)
    if errors:
        return "Error: " + "; ".join(errors)
    try:
        return str(tool.fn(**args))
    except Exception as exc:
        return f"Error: {type(exc).__name__}: {exc}"
```

and the argument checker:

```python
# agent/tools/registry.py
_JSON_TYPES = {
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "array": lambda v: isinstance(v, list),
    "object": lambda v: isinstance(v, dict),
}


def validate_args(schema: dict, args: dict) -> list[str]:
    """Check ``args`` against a tool's JSON schema; return one message per problem."""
    properties = schema.get("properties", {})
    errors = [f"missing required parameter '{p}'"
              for p in schema.get("required", []) if p not in args]
    errors += [f"unknown parameter '{k}'" for k in args if k not in properties]
    for k, value in args.items():
        expected = properties.get(k, {}).get("type")
        check = _JSON_TYPES.get(expected)
        if check is not None and not check(value):
            errors.append(f"parameter '{k}' must be {expected}")
    return errors
```

For this call, each check in turn:

| Check | This call | What it would have returned |
|---|---|---|
| Is `list_files` registered? | yes | `Error: unknown tool '...'. Available tools: read_file, list_files, search, bash` |
| Is `{"pattern":"/tmp/scratch3/*.py"}` valid JSON? | yes | `Error: arguments were not valid JSON (...). Send the arguments as a JSON object.` |
| Is it a JSON object? | yes, a dict | `Error: arguments must be a JSON object.` |
| `validate_args` | `[]`: `list_files` has no required parameters, `pattern` is a known parameter, and its value is a string | `Error: ` and every problem, joined with `; ` |
| `tool.fn(**args)` inside `try` | **raised `NotImplementedError`** | |

The arguments were perfectly valid. The failure came from inside the tool, and it happened in four steps.

**1. `list_files` works out where to search.** The model sent only `pattern`, so `path` keeps its default of `"."`. `ws.resolve(".")` turns that into the project root, `/tmp/scratch3`. So `base` is `Path("/tmp/scratch3")`, a folder that exists, and the `is_dir()` check passes. Here are the two functions involved, from `agent/tools/files.py`, with the file's line numbers on the left:

```python
22  def _files_under(base: Path, pattern: str):
23      """Sorted files below ``base`` matching ``pattern``, skipping noise directories."""
24      found = (p for p in base.glob(pattern)
25               if p.is_file() and not SKIP_DIRS.intersection(p.relative_to(base).parts))
26      return sorted(found, key=lambda p: p.relative_to(base).as_posix())
    ...
60  def make_list_files(ws: Workspace) -> Tool:
61      def list_files(pattern: str = "**/*", path: str = ".") -> str:
62          base = ws.resolve(path)
63          if not base.is_dir():
64              return f"Error: directory not found: {path}"
65          files = [_rel(ws, p) for p in _files_under(base, pattern)]
```

`list_files` passes `base` and the model's pattern to `_files_under` on line 65.

**2. It hands the pattern to `pathlib`.** `_files_under(base, "/tmp/scratch3/*.py")` calls `base.glob("/tmp/scratch3/*.py")`. `Path.glob` searches **inside** `base`: the pattern describes a path *below* that folder, and each match is `base` joined with whatever the pattern matched. Some examples, with `base = /tmp/scratch3`:

| Pattern | Means | Finds |
|---|---|---|
| `*.py` | `.py` files directly in `/tmp/scratch3` | `/tmp/scratch3/calc.py`, ... |
| `**/*.py` | `.py` files in `/tmp/scratch3` or any folder below it | the same, plus any in subfolders |
| `/tmp/scratch3/*.py` | `/tmp/scratch3` + `/tmp/scratch3/*.py`? | nothing sensible: an absolute path can't sit *below* another folder |

An absolute pattern (one starting with `/`) asks for something `glob` can't express: "search inside this folder for a path that starts at the root of the disk". `pathlib` doesn't guess what you meant. It refuses with `NotImplementedError("Non-relative patterns are unsupported")`.

**3. The error appears one line later than you'd expect.** `base.glob(...)` doesn't search straight away. It returns a *generator*, which does its work only when something asks it for items. So line 24, which calls `base.glob(pattern)` and builds `found` (a second generator wrapped around the first), runs without error. The error is raised on line 26, when `sorted(found, ...)` starts pulling items out of `found`. That's why the traceback below lists line 26 first: it's where Python was when the error started. The lines under it show the chain it went through: line 26 asked line 24's generator for an item, and that asked `pathlib`'s `glob`, which raised. Reproduced on this course's Python 3.10:

```
  File ".../agent/tools/files.py", line 26, in _files_under
    return sorted(found, key=lambda p: p.relative_to(base).as_posix())
  File ".../agent/tools/files.py", line 24, in <genexpr>
    found = (p for p in base.glob(pattern)
  File "/usr/lib/python3.10/pathlib.py", line 1032, in glob
    raise NotImplementedError("Non-relative patterns are unsupported")
NotImplementedError: Non-relative patterns are unsupported
```

**4. Nothing stops it until `_dispatch`.** Neither `_files_under` nor `list_files` catches exceptions, so it propagates up into `_dispatch`.

**Why the model sent it.** This prompt told it to, to make the failure happen on purpose. But models make this mistake unprompted too: they often think in full paths, and the tool's description of `pattern` ("Glob pattern relative to path") is easy to skim past. The call that would have worked is `{"pattern": "*.py"}`, which searches the project root by default.

**Why this is lesson 3's point.** Nothing in the harness anticipated an absolute pattern. There's no check for it in `list_files` and no special error message. It still doesn't crash the agent, because `_dispatch` wraps every tool call in `try`/`except Exception`. There, `except Exception` turns it into:

```
Error: NotImplementedError: Non-relative patterns are unsupported
```

`truncate` leaves it alone, and the loop appends it like any other result:

```python
self.messages == [
    {"role": "user", "content": "Two checks, in order. First, call list_files with the pattern /tmp/scratch3/*.py exactly as written. Second, in one single reply, call read_file on notes.txt three times with identical arguments. Then tell me what every call returned."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "JnxZcj67RAOgDOBbDpDgti8vVMp33eyS", "type": "function",
         "function": {"name": "list_files", "arguments": "{\"pattern\":\"/tmp/scratch3/*.py\"}"}}]},
    {"role": "tool", "tool_call_id": "JnxZcj67RAOgDOBbDpDgti8vVMp33eyS",
     "content": "Error: NotImplementedError: Non-relative patterns are unsupported"},
]
```

In lesson 2 this exact call would have ended the run with a traceback, losing everything. The tool is unchanged; only `dispatch` is different.

**Why it's written this way:**

- **An error is a tool result.** If the harness raises, the session dies. If it returns `Error: ...` as the call's result, the model reads it on its next request and can try something else. Step 6 shows the model reading this one.
- **The checks run in a fixed order, and the first failure wins.** Each check needs the one before it: arguments can't be validated against a tool that doesn't exist, and they can't be checked for parameters until they're known to be an object.
- **Every message is written for the model.** The unknown-tool error lists the tools that do exist, so a model that called `grep` can see `search`. The JSON error includes the parser's own message (`exc.msg`) and says what to send instead.
- **`validate_args` reports every problem at once**, joined with `; `, so the model can fix them all in one request rather than one per request.
- **Validate before running, even though the tool would fail anyway.** Calling `read_file(lines=2)` would raise `TypeError: read_file() got an unexpected keyword argument 'lines'`, which is written for Python programmers. `unknown parameter 'lines'` uses the same words as the schema the model was given.
- **`not isinstance(v, bool)`** in `integer` and `number`. In Python, `True` is an `int`, but in JSON a boolean is neither an integer nor a number, so `{"limit": true}` must fail.
- **The catch-all `except Exception` wraps only `tool.fn(**args)`**, and comes last. It catches bugs in tools, and tools that still raise, like `list_files` here, without changing the tools. A bug in the harness's own code is not caught, so it still shows as a traceback, where you'll see it.
- **`str(...)` around the result**, so a tool that returns something other than a string can't put a non-string into the history.
- **`dispatch` is a thin wrapper**, `truncate(self._dispatch(...))`, so error messages are capped too. A tool error that quoted a huge input can't fill the window either.

## Step 6. Request 2: the error goes back to the model

### 6a. The request the harness sends

```json
{
  "model": "qwen/qwen3.8-27b",
  "messages": [
    {
      "role": "user",
      "content": "Two checks, in order. First, call list_files with the pattern /tmp/scratch3/*.py exactly as written. Second, in one single reply, call read_file on notes.txt three times with identical arguments. Then tell me what every call returned."
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "JnxZcj67RAOgDOBbDpDgti8vVMp33eyS",
          "type": "function",
          "function": {
            "name": "list_files",
            "arguments": "{\"pattern\":\"/tmp/scratch3/*.py\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "JnxZcj67RAOgDOBbDpDgti8vVMp33eyS",
      "content": "Error: NotImplementedError: Non-relative patterns are unsupported"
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

The error is an ordinary `tool` message with the call's id. Nothing in the request marks it as an error. It's just text that happens to start with `Error:`.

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
Two checks, in order. First, call list_files with the pattern /tmp/scratch3/*.py exactly as written. Second, in one single reply, call read_file on notes.txt three times with identical arguments. Then tell me what every call returned.<|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=list_files>
<parameter=pattern>
/tmp/scratch3/*.py
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Error: NotImplementedError: Non-relative patterns are unsupported
</tool_response><|im_end|>
<|im_start|>assistant
<think>
```

That's **938 tokens**. The error went into a `<tool_response>` block exactly like a successful result would. The model can only tell it failed by reading it, which is why the wording matters.

### 6c. What the model writes

```text
list_files failed. Now, as requested, I will call read_file on notes.txt three times with identical arguments.
</think>

<tool_call>
<function=read_file>
<parameter=path>
notes.txt
</parameter>
</function>
</tool_call>
<tool_call>
<function=read_file>
<parameter=path>
notes.txt
</parameter>
</function>
</tool_call>
<tool_call>
<function=read_file>
<parameter=path>
notes.txt
</parameter>
</function>
</tool_call>
```

"list_files failed": the model read the error. As you asked, it moved on rather than retrying with a relative pattern. Without that instruction, a model would normally try again with `*.py` or `**/*.py`. Then it wrote three identical `read_file` calls in one reply, as asked.

### 6d. What comes back

The reply took **1.099 s**:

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
        "id": "JJIpkTqeCYBu6r3F514JSvtysyhjZQTR",
        "function": {
          "arguments": "{\"path\":\"notes.txt\"}",
          "name": "read_file"
        },
        "type": "function"
      },
      {
        "id": "LOkEq3ce920aLhF0iUHubsLwNdqjnUCc",
        "function": {
          "arguments": "{\"path\":\"notes.txt\"}",
          "name": "read_file"
        },
        "type": "function"
      },
      {
        "id": "vyp2mMQXWXOeqK3kgR73PbRFuTiik3O7",
        "function": {
          "arguments": "{\"path\":\"notes.txt\"}",
          "name": "read_file"
        },
        "type": "function"
      }
    ],
    "reasoning_content": "list_files failed. Now, as requested, I will call read_file on notes.txt three times with identical arguments."
  }
}
```

with `prompt_tokens=938, completion_tokens=104` (`reasoning_tokens=23`). Three calls, three different ids, identical `name` and `arguments`. `turns` becomes 2.

## Step 7. Three identical calls: the loop guard counts, and refuses the third

The `for` loop runs the three calls in order through `_run_tool_call`. The guard's state carries over from step 5, where `_last_call` was the `list_files` call and `_repeats` was 1:

| Call | `key` | Same as `_last_call`? | `_repeats` after | What happens | Result |
|---|---|---|---|---|---|
| (step 5) | `("list_files", '{"pattern":"/tmp/scratch3/*.py"}')` | (`None`) | 1 | dispatched | `Error: NotImplementedError: ...` |
| 1st `read_file` (`JJIpkTqe...`) | `("read_file", '{"path":"notes.txt"}')` | no | **1** | dispatched | the file's three lines |
| 2nd `read_file` (`LOkEq3ce...`) | same | yes | **2** | dispatched | the file's three lines |
| 3rd `read_file` (`vyp2mMQX...`) | same | yes | **3** | **refused**: `3 >= LOOP_THRESHOLD` | `LOOP_MESSAGE` |

The third call never reaches `dispatch`, and `read_file` doesn't run. The result is just the string `LOOP_MESSAGE`. The history now holds seven messages:

```python
self.messages == [
    {"role": "user", "content": "Two checks, in order. First, call list_files with the pattern /tmp/scratch3/*.py exactly as written. Second, in one single reply, call read_file on notes.txt three times with identical arguments. Then tell me what every call returned."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "JnxZcj67RAOgDOBbDpDgti8vVMp33eyS", "type": "function",
         "function": {"name": "list_files", "arguments": "{\"pattern\":\"/tmp/scratch3/*.py\"}"}}]},
    {"role": "tool", "tool_call_id": "JnxZcj67RAOgDOBbDpDgti8vVMp33eyS",
     "content": "Error: NotImplementedError: Non-relative patterns are unsupported"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "JJIpkTqeCYBu6r3F514JSvtysyhjZQTR", "type": "function",
         "function": {"name": "read_file", "arguments": "{\"path\":\"notes.txt\"}"}},
        {"id": "LOkEq3ce920aLhF0iUHubsLwNdqjnUCc", "type": "function",
         "function": {"name": "read_file", "arguments": "{\"path\":\"notes.txt\"}"}},
        {"id": "vyp2mMQXWXOeqK3kgR73PbRFuTiik3O7", "type": "function",
         "function": {"name": "read_file", "arguments": "{\"path\":\"notes.txt\"}"}}]},
    {"role": "tool", "tool_call_id": "JJIpkTqeCYBu6r3F514JSvtysyhjZQTR",
     "content": "     1\talpha\n     2\tbeta\n     3\tgamma"},
    {"role": "tool", "tool_call_id": "LOkEq3ce920aLhF0iUHubsLwNdqjnUCc",
     "content": "     1\talpha\n     2\tbeta\n     3\tgamma"},
    {"role": "tool", "tool_call_id": "vyp2mMQXWXOeqK3kgR73PbRFuTiik3O7",
     "content": "Error: you have made this exact call 3 times in a row. Try a different approach."},
]
```

**Why it's written this way:**

- **The refused call still gets a result.** Every call gets a `tool` message, so the history stays valid and the model is told plainly why nothing happened. Skipping the call silently would leave it waiting for an answer that never comes.
- **"Identical" means the same name and the same arguments *string*.** It's simple, and it catches the common case: a model stuck sending exactly the same call, expecting a different answer. `{"path":"notes.txt"}` and `{"path": "notes.txt"}` (with a space) would count as different. A model stuck in a loop tends to repeat itself exactly.
- **It counts calls, not replies**, so three identical calls in one reply count, as here, and so do three in three separate replies. Any different call resets the count to 1.
- **The third call is refused, not the second.** Reading something twice is sometimes reasonable, for example after a change. Three times in a row, with nothing in between, is a strong sign that the model is stuck.
- **A fourth identical call is refused too**, since `_repeats` keeps counting and stays at 3 or more.
- **It lives in `_run_tool_call`**, one of the two hooks lesson 1 set aside for exactly this kind of addition. Lesson 5 hooks its permission check in at the same place.

**Its limits:** a model alternating between two calls (A, B, A, B, ...), or changing one character each time, isn't caught. `max_turns` is the backstop for those.

## Step 8. Request 3: the answer

### 8a. The request the harness sends

```json
{
  "model": "qwen/qwen3.8-27b",
  "messages": [
    {
      "role": "user",
      "content": "Two checks, in order. First, call list_files with the pattern /tmp/scratch3/*.py exactly as written. Second, in one single reply, call read_file on notes.txt three times with identical arguments. Then tell me what every call returned."
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "JnxZcj67RAOgDOBbDpDgti8vVMp33eyS",
          "type": "function",
          "function": {
            "name": "list_files",
            "arguments": "{\"pattern\":\"/tmp/scratch3/*.py\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "JnxZcj67RAOgDOBbDpDgti8vVMp33eyS",
      "content": "Error: NotImplementedError: Non-relative patterns are unsupported"
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "JJIpkTqeCYBu6r3F514JSvtysyhjZQTR",
          "type": "function",
          "function": {
            "name": "read_file",
            "arguments": "{\"path\":\"notes.txt\"}"
          }
        },
        {
          "id": "LOkEq3ce920aLhF0iUHubsLwNdqjnUCc",
          "type": "function",
          "function": {
            "name": "read_file",
            "arguments": "{\"path\":\"notes.txt\"}"
          }
        },
        {
          "id": "vyp2mMQXWXOeqK3kgR73PbRFuTiik3O7",
          "type": "function",
          "function": {
            "name": "read_file",
            "arguments": "{\"path\":\"notes.txt\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "JJIpkTqeCYBu6r3F514JSvtysyhjZQTR",
      "content": "     1\talpha\n     2\tbeta\n     3\tgamma"
    },
    {
      "role": "tool",
      "tool_call_id": "LOkEq3ce920aLhF0iUHubsLwNdqjnUCc",
      "content": "     1\talpha\n     2\tbeta\n     3\tgamma"
    },
    {
      "role": "tool",
      "tool_call_id": "vyp2mMQXWXOeqK3kgR73PbRFuTiik3O7",
      "content": "Error: you have made this exact call 3 times in a row. Try a different approach."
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
Two checks, in order. First, call list_files with the pattern /tmp/scratch3/*.py exactly as written. Second, in one single reply, call read_file on notes.txt three times with identical arguments. Then tell me what every call returned.<|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=list_files>
<parameter=pattern>
/tmp/scratch3/*.py
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Error: NotImplementedError: Non-relative patterns are unsupported
</tool_response><|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=read_file>
<parameter=path>
notes.txt
</parameter>
</function>
</tool_call>
<tool_call>
<function=read_file>
<parameter=path>
notes.txt
</parameter>
</function>
</tool_call>
<tool_call>
<function=read_file>
<parameter=path>
notes.txt
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
1	alpha
     2	beta
     3	gamma
</tool_response>
<tool_response>
1	alpha
     2	beta
     3	gamma
</tool_response>
<tool_response>
Error: you have made this exact call 3 times in a row. Try a different approach.
</tool_response><|im_end|>
<|im_start|>assistant
<think>
```

That's **1091 tokens**. The three calls are three `<tool_call>` blocks in one assistant turn, and their results are three `<tool_response>` blocks in one user turn, in order: two copies of the file, then the loop guard's message. As lesson 2 showed, the model matches results to calls by position. Here that's how it knows it was the *third* call that was refused.

### 8c. What the model writes

```text
Interesting result. Let me report exactly what happened.

1. list_files with the pattern `/tmp/scratch3/*.py` (exactly as specified) → Error: NotImplementedError: Non-relative patterns are unsupported

2. Three read_file calls against notes.txt with identical arguments in a single response:
- 1st call: returned 3 lines: alpha, beta, gamma
- 2nd call: same: alpha, beta, gamma
- 3rd call: Error: "you have made this exact call 3 times in a row. Try a different approach."

Wait — the 3rd call errored. The deduplication guard probably counted the first two... hmm, it said "you have made this exact call 3 times in a row" — since it was the 3rd occurrence, maybe it blocked the 3rd call. In fact, the message says "3 times in a row," and since it was the 3rd call, the guard blocked it.

Let me report honestly.
</think>

Here are the exact results, in order:

**Check 1 — `list_files` with pattern `/tmp/scratch3/*.py` exactly as written:**
- Returned an error: `NotImplementedError: Non-relative patterns are unsupported`. The tool doesn't accept absolute-path patterns.

**Check 2 — three `read_file` calls on `notes.txt` with identical arguments in one reply:**
- Call 1: returned 3 lines — `alpha`, `beta`, `gamma`
- Call 2: returned the same 3 lines — `alpha`, `beta`, `gamma`
- Call 3: did **not** return file contents. It returned an error: `you have made this exact call 3 times in a row. Try a different approach.` — an exact-duplicate-call guard blocked it.

So: one genuine content result per read (all identical), and two errors — one for the non-relative list pattern, one for the repeated identical call.
```

The model reports every result correctly, including both errors. Its thinking works out how the guard counted ("since it was the 3rd occurrence, maybe it blocked the 3rd call") purely from the message's wording.

### 8d. What comes back

The reply took **4.647 s**:

```json
{
  "finish_reason": "stop",
  "index": 0,
  "logprobs": null,
  "message": {
    "content": "Here are the exact results, in order:\n\n**Check 1 — `list_files` with pattern `/tmp/scratch3/*.py` exactly as written:**\n- Returned an error: `NotImplementedError: Non-relative patterns are unsupported`. The tool doesn't accept absolute-path patterns.\n\n**Check 2 — three `read_file` calls on `notes.txt` with identical arguments in one reply:**\n- Call 1: returned 3 lines — `alpha`, `beta`, `gamma`\n- Call 2: returned the same 3 lines — `alpha`, `beta`, `gamma`\n- Call 3: did **not** return file contents. It returned an error: `you have made this exact call 3 times in a row. Try a different approach.` — an exact-duplicate-call guard blocked it.\n\nSo: one genuine content result per read (all identical), and two errors — one for the non-relative list pattern, one for the repeated identical call.",
    "refusal": null,
    "role": "assistant",
    "annotations": null,
    "audio": null,
    "function_call": null,
    "tool_calls": [],
    "reasoning_content": "Interesting result. Let me report exactly what happened.\n\n1. list_files with the pattern `/tmp/scratch3/*.py` (exactly as specified) → Error: NotImplementedError: Non-relative patterns are unsupported\n\n2. Three read_file calls against notes.txt with identical arguments in a single response:\n- 1st call: returned 3 lines: alpha, beta, gamma\n- 2nd call: same: alpha, beta, gamma\n- 3rd call: Error: \"you have made this exact call 3 times in a row. Try a different approach.\"\n\nWait — the 3rd call errored. The deduplication guard probably counted the first two... hmm, it said \"you have made this exact call 3 times in a row\" — since it was the 3rd occurrence, maybe it blocked the 3rd call. In fact, the message says \"3 times in a row,\" and since it was the 3rd call, the guard blocked it.\n\nLet me report honestly."
  }
}
```

with `prompt_tokens=1091, completion_tokens=421` (`reasoning_tokens=209`). There are no tool calls, so `turns` becomes 3 and `run` takes its first exit.

## Step 9. The loop ends, and `_ask` checks how

`message_to_dict` appends the answer, so the history ends with eight messages:

```python
self.messages == [
    {"role": "user", "content": "Two checks, in order. First, call list_files with the pattern /tmp/scratch3/*.py exactly as written. Second, in one single reply, call read_file on notes.txt three times with identical arguments. Then tell me what every call returned."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "JnxZcj67RAOgDOBbDpDgti8vVMp33eyS", "type": "function",
         "function": {"name": "list_files", "arguments": "{\"pattern\":\"/tmp/scratch3/*.py\"}"}}]},
    {"role": "tool", "tool_call_id": "JnxZcj67RAOgDOBbDpDgti8vVMp33eyS",
     "content": "Error: NotImplementedError: Non-relative patterns are unsupported"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "JJIpkTqeCYBu6r3F514JSvtysyhjZQTR", "type": "function",
         "function": {"name": "read_file", "arguments": "{\"path\":\"notes.txt\"}"}},
        {"id": "LOkEq3ce920aLhF0iUHubsLwNdqjnUCc", "type": "function",
         "function": {"name": "read_file", "arguments": "{\"path\":\"notes.txt\"}"}},
        {"id": "vyp2mMQXWXOeqK3kgR73PbRFuTiik3O7", "type": "function",
         "function": {"name": "read_file", "arguments": "{\"path\":\"notes.txt\"}"}}]},
    {"role": "tool", "tool_call_id": "JJIpkTqeCYBu6r3F514JSvtysyhjZQTR",
     "content": "     1\talpha\n     2\tbeta\n     3\tgamma"},
    {"role": "tool", "tool_call_id": "LOkEq3ce920aLhF0iUHubsLwNdqjnUCc",
     "content": "     1\talpha\n     2\tbeta\n     3\tgamma"},
    {"role": "tool", "tool_call_id": "vyp2mMQXWXOeqK3kgR73PbRFuTiik3O7",
     "content": "Error: you have made this exact call 3 times in a row. Try a different approach."},
    {"role": "assistant", "content": "Here are the exact results, in order:\n\n**Check 1 — `list_files` with pattern `/tmp/scratch3/*.py` exactly as written:**\n- Returned an error: `NotImplementedError: Non-relative patterns are unsupported`. The tool doesn't accept absolute-path patterns.\n\n**Check 2 — three `read_file` calls on `notes.txt` with identical arguments in one reply:**\n- Call 1: returned 3 lines — `alpha`, `beta`, `gamma`\n- Call 2: returned the same 3 lines — `alpha`, `beta`, `gamma`\n- Call 3: did **not** return file contents. It returned an error: `you have made this exact call 3 times in a row. Try a different approach.` — an exact-duplicate-call guard blocked it.\n\nSo: one genuine content result per read (all identical), and two errors — one for the non-relative list pattern, one for the repeated identical call."},
]
```

`run` returns:

```python
TurnResult(final_text="Here are the exact results, in order:\n\n**Check 1 — ...",
           stop_reason="done", turns=3,
           usage=Usage(prompt_tokens=2910, completion_tokens=903), error=None)
```

`prompt_tokens` is 881 + 938 + 1091 = 2910.

Back in `_ask` (step 2's code), `stop_reason` is checked before anything is printed:

- `"error"`: print `result.error` to **stderr**, return 1.
- `"max_turns"`: print `Stopped after N requests without a final answer.` to stderr, return 1.
- `"truncated"`: print what there is of the answer to stdout and `result.error` to stderr, return 1.
- otherwise (`"done"`): print `final_text` to **stdout**, return 0.

It's `"done"`, so the answer is printed and the exit status is **0**:

```
Here are the exact results, in order:

**Check 1 — `list_files` with pattern `/tmp/scratch3/*.py` exactly as written:**
- Returned an error: `NotImplementedError: Non-relative patterns are unsupported`. The tool doesn't accept absolute-path patterns.

**Check 2 — three `read_file` calls on `notes.txt` with identical arguments in one reply:**
- Call 1: returned 3 lines — `alpha`, `beta`, `gamma`
- Call 2: returned the same 3 lines — `alpha`, `beta`, `gamma`
- Call 3: did **not** return file contents. It returned an error: `you have made this exact call 3 times in a row. Try a different approach.` — an exact-duplicate-call guard blocked it.

So: one genuine content result per read (all identical), and two errors — one for the non-relative list pattern, one for the repeated identical call.
```

**Why it's written this way:**

- **`"done"` exits with 0 even though two calls failed.** `"done"` means the model stopped calling tools and gave an answer, which is what the harness is for. Whether the *task* succeeded is a separate question; lesson 9 adds a check for it.
- **Failures go to stderr and exit with 1**, so a script, or `&&` in a shell, can tell that no answer came. In lesson 2, `ask` printed an empty line and exited with 0 in these cases, or crashed.
- **stdout carries only the answer**, so `ask ... > answer.txt` captures exactly that, and error messages still appear in the terminal.

## Afterwards: reading the log

`uv run python -m agent log` works as in [lesson 1](../01-the-loop/walkthrough.md#afterwards-reading-the-log). For this run:

```
[main] 2026-11-30T11:24:16.478899  4.096s  1 messages  prompt=881 completion=378  finish=tool_calls
  reasoning: The user is asking me to do the following:
1. Call list_files with pattern `/tmp/scratch3/*.py` exactly as written.
2. In a single reply, call read_file with the same arguments on notes.txt three times.
3. Then tell them what each call returned.

Step 1 is independent. Step 2 (the three read_file calls on notes.txt) — is it independent of step 1? The instructions say "in order (in this order)" — first list_files, then the read_file calls. The three read_file calls are independent of each other, and can be done in a single reply.

But wait — the instructions say "in order. First… second…" So I should first do list_files, and after seeing its result, do the three read_file calls. Actually, the read_file calls don't depend on the output of list_files, but the user explicitly specified the order. To be safe, follow the order: first list_files, then (after seeing the result) the three read_file calls.

Actually, the three read_file calls are mutually independent, so they can be bundled into a single block. But they come after list_files. Let me do list_files first, wait for the result, and then in the next reply do the three read_file calls together.

Hmm, but the user said "in a single reply, call read_file with the same arguments on notes.txt three times." That is, in one reply, three read_file calls on notes.txt. Same arguments — meaning read_file(path="notes.txt") three times, no offset, no limit.

First, let me start with list_files.
  tool call JnxZcj67RAOgDOBbDpDgti8vVMp33eyS: list_files({"pattern":"/tmp/scratch3/*.py"})
[main] 2026-11-30T11:24:17.578584  1.099s  3 messages  prompt=938 completion=104  finish=tool_calls
  reasoning: list_files failed. Now, as requested, I will call read_file on notes.txt three times with identical arguments.
  tool call JJIpkTqeCYBu6r3F514JSvtysyhjZQTR: read_file({"path":"notes.txt"})
  tool call LOkEq3ce920aLhF0iUHubsLwNdqjnUCc: read_file({"path":"notes.txt"})
  tool call vyp2mMQXWXOeqK3kgR73PbRFuTiik3O7: read_file({"path":"notes.txt"})
[main] 2026-11-30T11:24:22.226367  4.647s  7 messages  prompt=1091 completion=421  finish=stop
  reasoning: Interesting result. Let me report exactly what happened.

1. list_files with the pattern `/tmp/scratch3/*.py` (exactly as specified) → Error: NotImplementedError: Non-relative patterns are unsupported

2. Three read_file calls against notes.txt with identical arguments in a single response:
- 1st call: returned 3 lines: alpha, beta, gamma
- 2nd call: same: alpha, beta, gamma
- 3rd call: Error: "you have made this exact call 3 times in a row. Try a different approach."

Wait — the 3rd call errored. The deduplication guard probably counted the first two... hmm, it said "you have made this exact call 3 times in a row" — since it was the 3rd occurrence, maybe it blocked the 3rd call. In fact, the message says "3 times in a row," and since it was the 3rd call, the guard blocked it.

Let me report honestly.
  content: Here are the exact results, in order:

**Check 1 — `list_files` with pattern `/tmp/scratch3/*.py` exactly as written:**
- Returned an error: `NotImplementedError: Non-relative patterns are unsupported`. The tool doesn't accept absolute-path patterns.

**Check 2 — three `read_file` calls on `notes.txt` with identical arguments in one reply:**
- Call 1: returned 3 lines — `alpha`, `beta`, `gamma`
- Call 2: returned the same 3 lines — `alpha`, `beta`, `gamma`
- Call 3: did **not** return file contents. It returned an error: `you have made this exact call 3 times in a row. Try a different approach.` — an exact-duplicate-call guard blocked it.

So: one genuine content result per read (all identical), and two errors — one for the non-relative list pattern, one for the repeated identical call.
```

Three requests, with the history at 1, 3 and 7 messages. The log shows calls but not results, so the two errors don't appear here. They're in the `.jsonl` file, as `tool` messages inside the next request.

## When the server fails: `stop_reason="error"`

The same command, with the harness pointed at a port where nothing listens:

```
$ AGENT_BASE_URL=http://localhost:1/v1 uv run python -m agent ask "Two checks, in order. ..." --root /tmp/scratch3
Model request failed: Connection error.
$ echo $?
1
```

In this run stdout was empty, `Model request failed: Connection error.` went to stderr, and the whole command took 1.75 s. In order:

1. **`_request` calls `create`**, and the `openai` library can't connect. It retries twice by itself first (`make_client` keeps the library's default of two retries). Those retries and Python's startup make up the 1.75 s.
2. **The library raises `openai.APIConnectionError`**, a subclass of `openai.APIError`, so `except openai.APIError as exc:` catches it.
3. **`run` returns at once**: `TurnResult("", "error", 0, Usage(0, 0), "Model request failed: Connection error.")`. `turns` is 0, because only requests that succeeded are counted.
4. **Nothing is added to the history** for the failed request. It still ends with your question, so it's valid, and the same `Agent` could `run` again once the server is back.
5. **`_ask` sees `"error"`**, prints the message to stderr and returns 1.
6. **No log line is written.** `RequestLog.record` only runs after a request succeeds, and the log file is only created on the first `record`, so `agent log` still shows the previous run.

**The server can also answer with an error.** To see one, a short script gave this folder's `Agent` a message far too big for the 32K window (`"word " * 40000`). LM Studio rejected it in 0.4 s, and `run` returned:

```python
stop_reason == "error", turns == 0
error == "Model request failed: Error code: 400"
[m["role"] for m in agent.messages] == ["user"]
```

That's `openai.BadRequestError`, another subclass of `openai.APIError`, caught by the same `except`. Catching only `APIConnectionError` would have missed it. The message is just `Error code: 400`: the reason ("exceeds the available context size") is in the exception's body, not in `str(exc)`. Lesson 8 digs it out, because it needs to know when the window is full.

**Why it's written this way:**

- **`openai.APIError` covers connection failures, timeouts and HTTP errors**, since they're all subclasses. Anything else that goes wrong in `_request` is a bug in the harness, and should still show a traceback.
- **No retry here.** The library has already retried connection errors twice. A `400` won't go away if you send the same request again. Retrying temporary errors (5xx, a reset connection) is one of the lesson's extras.

## When the model never finishes: `stop_reason="max_turns"`

`ask` always uses the default of 50, and nothing in this run came close. To see the limit, a short script gave this folder's `Agent` the same question with `max_turns=1`. The model put all four calls into its first reply this time, and `run` returned after 1.66 s:

```python
TurnResult(final_text="", stop_reason="max_turns", turns=1,
           usage=Usage(prompt_tokens=881, completion_tokens=188), error=None)
```

with the history ending:

```
{"role": "tool", ..., "content": "Error: NotImplementedError: Non-relative patterns are unsupported"}
{"role": "tool", ..., "content": "     1\talpha\n     2\tbeta\n     3\tgamma"}
{"role": "tool", ..., "content": "     1\talpha\n     2\tbeta\n     3\tgamma"}
{"role": "tool", ..., "content": "Error: you have made this exact call 3 times in a row. Try a different approach."}
```

The limit is checked at the top of the loop, so the tools from the last reply had already run and every call has its result: the history is valid. (The guard counted the same way as in step 7, even though all four calls were in one reply.) Through `ask`, this would print `Stopped after 1 requests without a final answer.` to stderr and exit with 1. Unlike an error, every request is in the log.

**Why `max_turns` counts requests, not tool calls:** each request is one round trip, and it's requests that cost time and resend the whole history. One request can carry any number of calls.

## When the answer is cut off: `stop_reason="truncated"`

A server can stop a reply before the model has finished. It happens at a token limit, if one is set, or when the context window is full. The reply then has `finish_reason: "length"` instead of `"stop"`.

This harness sets no limit itself, so for this test one was added through the sampling settings (`Agent(..., sampling={"max_tokens": 400})`), and the 27B was asked to count from 1 to 300, one number per line. Its last line was `11`, the first half of `110`:

```python
TurnResult(final_text="1\n2\n3\n...\n109\n11", stop_reason="truncated", turns=1,
           usage=Usage(prompt_tokens=1141, completion_tokens=400),
           error="The model's reply was cut off: it reached a token limit, or the context window is full.")
```

(The text is shortened here.) The first version of this code didn't look at `finish_reason`, and returned `"done"`. In a list of numbers you'd notice that the end is missing. In an explanation, you might not.

**Two cases are worse, because nothing arrives at all:**

- **The thinking used up the limit.** With `max_tokens=30`, the model was still reasoning when it was stopped. The answer was empty.
- **A tool call was half written.** Asked to write a long file with `max_tokens=500`, the model was stopped inside the `write_file` call. LM Studio left the broken call out of the reply: no text, no tool calls, only `finish_reason: "length"`. The first version reported `"done"` although no file had been written.

With streaming (lesson 7), the half-written call does arrive. Its arguments aren't valid JSON, so `_dispatch` refuses it, and the model gets `Error: arguments were not valid JSON (Unterminated string starting at). ...`.

**The partial reply stays in the history**, so the same agent can be asked to go on.

## What LM Studio didn't let through

The first attempt at this walkthrough asked the 27B to make five kinds of bad call, "exactly as written ... without correcting it":

```
1. grep with {"pattern": "beta"}
2. search with {}
3. read_file with {"path": "notes.txt", "limit": "two"}
4. read_file with {"path": "notes.txt", "lines": 2}
5. list_files with {"pattern": ""}
6. read_file with {"path": "notes.txt"}, three times, each in its own reply.
```

None of the first five reached `_dispatch` as asked. The model's reasoning, its raw output (from `lms log stream`) and the call the harness received, from that run:

| Asked for | What the model's reasoning said it would write | What its raw output contained | What the harness received | Result |
|---|---|---|---|---|
| `grep` | "Let me try call 1: grep with {"pattern": "beta"}." | `<function=search>`, `<parameter=pattern>beta` | `search({"pattern":"beta"})` | `notes.txt:2: beta` |
| `search` with `{}` | (it wrote an empty pattern instead) | `<parameter=pattern>` with only blank lines | `search({"pattern":"\n"})` | `No matches.` |
| `"limit": "two"` | "limit is specified as the string "two" instead of an integer" | `<parameter=limit>2` | `read_file({"path":"notes.txt","limit":2})` | the first 2 lines |
| `"lines": 2` (three attempts) | "I'll make the literal call 4 now with "lines": 2" | `<parameter=offset>2`, then `<parameter=limit>2` twice | `offset: 2`, then `limit: 2` twice | lines 2-3, then lines 1-2 twice |
| `"pattern": ""` | "pattern is an empty string" | `<parameter=pattern>` with only blank lines | `list_files({"pattern":"\n"})` | `No files found.` |

The model knew exactly what it was asked for and tried, repeatedly. By its third attempt at `lines` it decided "the harness is normalizing "lines" to "limit"". But its own raw output already contained the corrected names and values, so the corrections happened while the text was being generated, not afterwards. That's what you'd expect if LM Studio limits what can be written inside `<tool_call>` to the function and parameter names in the schema, with values of the right type. The course hasn't confirmed the mechanism (it isn't described in LM Studio's documentation that was checked), so treat this as an observation from one model and one server version. The first call never even reached the schema: the model's opening move was to call `bash` with an `echo` explaining that `grep` didn't exist, which was declined.

**A second model behaved the same way.** On 2026-12-08 the same six requests (the prompt rewritten from the list above, since the original wording wasn't kept) went to `qwen/qwen4-35b-a3b` in the same LM Studio, with this folder's code. Its raw output contained the same corrections: `<function=search>` for `grep`, an empty `pattern` for `{}`, `<parameter=limit>2` for `"two"`, and no `lines` at all. The clearest case is the text it wrote just before one call: "Now call 3, passing `"two"` as the string, as written:", followed by `<parameter=limit>`, `2`. Two different models, each intending one thing and writing another inside the tool call, points to the server rather than the model. A 27B run made the same day, with the same prompt, made the same corrections as in the table above, with slightly different attempts at `lines`.

The two differed in their summaries. The 27B said the `"two"` and `lines` calls "couldn't be sent as written against my schema, so the harness never actually saw those specific malformations", which is right. Qwen4 said the harness had "silently ignored" `lines` and "accepted" `"two"`, which is wrong: the harness never received either. A model's account of what its tools did is no substitute for the log.

Two things follow from it:

- **Through LM Studio, the first four checks in `_dispatch` are unlikely to fire.** An unknown tool name, a missing required parameter, an unknown parameter or a wrong type didn't come through, even when the model tried. Invalid JSON can't arrive either, because LM Studio builds `arguments` itself from the parsed `<parameter>` blocks.
- **That doesn't make the checks useless.** They protect the harness from the server as much as from the model: a different server, a different model, or a different version of either can send anything. The lesson's "Break it" section has a real case from Ollama and the 4B (`list_files({"path":"config”, "})`, valid JSON with junk inside the string) where the error came from the tool, and the course's tests check every branch with scripted replies.

What these checks return when they do fire, from calling this folder's `dispatch` directly on the same project:

| Call | Result |
|---|---|
| `grep({"pattern": "beta"})` | `Error: unknown tool 'grep'. Available tools: read_file, list_files, search, bash` |
| `read_file('{"path": "notes.txt"')` (cut off) | `Error: arguments were not valid JSON (Expecting ',' delimiter). Send the arguments as a JSON object.` |
| `read_file('["notes.txt"]')` | `Error: arguments must be a JSON object.` |
| `read_file('null')` | `Error: arguments must be a JSON object.` |
| `search({})` | `Error: missing required parameter 'pattern'` |
| `read_file({"path": "notes.txt", "lines": 2})` | `Error: unknown parameter 'lines'` |
| `read_file({"path": "notes.txt", "limit": "two"})` | `Error: parameter 'limit' must be integer` |
| `read_file({"path": "notes.txt", "limit": true})` | `Error: parameter 'limit' must be integer` |
| `search({"regex": "beta", "glob": 5})` | `Error: missing required parameter 'pattern'; unknown parameter 'regex'; parameter 'glob' must be string` |
| `list_files({"pattern": ""})` | `Error: ValueError: Unacceptable pattern: ''` |
| `list_files({"pattern": "/tmp/*"})` | `Error: NotImplementedError: Non-relative patterns are unsupported` |
| `search({"pattern": "("})` | `Error: invalid regular expression: missing ), unterminated subpattern at position 0` |
| `read_file({"path": "missing.txt"})` | `Error: file not found: missing.txt` |

The last two come from the tools themselves, as in lesson 2. The two before them come from `_dispatch`'s `except Exception`.

## What the new functions return

The table above shows `dispatch`. These are the other new parts, called directly. A scripted stand-in played the model where one was needed. You can try `validate_args` from inside `solutions/03-when-the-model-gets-it-wrong`:

```
uv run python -c "
from agent.tools.registry import validate_args
schema = {'properties': {'path': {'type': 'string'}}, 'required': ['path']}
print(validate_args(schema, {'lines': 1}))"
```

**`validate_args`** returns a list of problems. An empty list means the arguments are fine. With `read_file`'s schema:

| Arguments | Result |
|---|---|
| `{"path": "a", "limit": 2}` | `[]` |
| `{}` | `["missing required parameter 'path'"]` |
| `{"lines": 1}` | `["missing required parameter 'path'", "unknown parameter 'lines'"]` |
| `{"path": null}` | `["parameter 'path' must be string"]` |
| `{"path": "a", "limit": "2"}` | `["parameter 'limit' must be integer"]` |
| `{"path": "a", "limit": 2.0}` | `["parameter 'limit' must be integer"]`: strict, even though 2.0 is a whole number |

It reports every problem at once, so the model can fix them all in one retry.

**`dispatch`** turns whatever a tool returns into text:

| The tool | Result |
|---|---|
| returns `3` | `3` |
| returns `None` | `None`, as a word |
| raises | `Error: ZeroDivisionError: division by zero` |

**The loop guard, in `_run_tool_call`.** A is `read_file notes.txt` and B is `list_files`:

| Calls in a row | What happens |
|---|---|
| A, A, A, A | runs, runs, **refused**, **refused** |
| A, A, B, A, A | all run: B starts the count again |
| A, B, A, B, A, B | all run: the guard doesn't see a pattern of two |
| A, A, then A written with an extra space in its JSON | all run: the guard compares the text, not the meaning |
| three calls that each return an error | runs, runs, refused: failed calls count too |

So it catches a model that's stuck on one exact call, which is the common case. Anything cleverer is stopped by `max_turns`.

**`Agent.run`** returns a `TurnResult`. It never raises for a server error now:

| What happens | `stop_reason` | `final_text` | `turns` | `error` |
|---|---|---|---|---|
| the model answers at once | `done` | `Hi` | 1 | `None` |
| one tool call, then an answer | `done` | `Hi` | 2 | `None` |
| the model's answer has no text | `done` | empty | 1 | `None` |
| the answer is cut off at a token limit | `truncated` | `cut of` | 1 | `The model's reply was cut off: it reached a token limit, or the context window is full.` |
| still calling tools at `max_turns=3` | `max_turns` | empty | 3 | `None` |
| the server can't be reached | `error` | empty | 0 | `Model request failed: Connection error.` |
| the second request is refused | `error` | empty | 1 | `Model request failed: ...` |

- **`turns` counts only requests that were answered**, so a run that fails at once has 0.
- **An answer that was cut off still has its text.** It's the only row with both a `final_text` and an `error`. The log shows it as `finish=length`.

**`_ask`**: what you and a script see:

| How the run ends | Exit code | stdout | stderr |
|---|---|---|---|
| `done` | `0` | `Hi` | nothing |
| `error` | `1` | nothing | `Model request failed: Connection error.` |
| `max_turns` | `1` | nothing | `Stopped after 50 requests without a final answer.` |
| `truncated` | `1` | the part that arrived | `The model's reply was cut off: it reached a token limit, or the context window is full.` |

## If something goes wrong

- **A traceback instead of `Model request failed: ...`:** your `run` doesn't catch `openai.APIError` around `_request`, or catches too narrow a type. `APIConnectionError` alone misses a `400`.
- **A traceback from inside a tool:** your `_dispatch` doesn't wrap `tool.fn(**args)` in `try`/`except Exception`.
- **The third identical call ran:** check that the guard compares against the previous call across replies, not only within one, and that it refuses at `>= LOOP_THRESHOLD`.
- **Exit status 0 with an empty answer:** `_ask` printed `final_text` without checking `stop_reason` first.
- **You're trying to see the validation errors live and can't:** that's expected with LM Studio (see the previous section). Use the lesson's tests, or call `dispatch` directly as above.
- **The model takes a different route:** that's normal. It may combine the calls differently, or retry `list_files` with a relative pattern. Look for the error results in the `.jsonl` file and what the next call changed. [Why your run may differ from this page](#why-your-run-may-differ-from-this-page) explains why runs vary.

## What this version deliberately leaves out

| Gap in this version | What goes wrong | Fixed in |
|---|---|---|
| The loop guard only sees *identical* calls in a row | a model alternating between calls, or changing one character each time, isn't caught; only `max_turns` stops it | not in this course |
| No retries for temporary server errors | one dropped connection ends the run (after the `openai` library's own two retries) | not in this course (an extra in the lesson) |
| A `400`'s message is only `Error code: 400` | you can't tell a full context window from any other rejection | lesson 8 |
| No editing tools | the model can only change files through `bash` | lesson 4 |
| Paths can leave the project; `bash` isn't sandboxed | the model can read, list and (with your `y`) change anything your user account can | lesson 5 |
| No system prompt | the model doesn't know the rules until it breaks one | lesson 6 |
| `"done"` doesn't mean the task succeeded | a confident wrong answer exits with 0 | lesson 9 |

## Words used above

These are the terms new in this walkthrough. The [lesson 1](../01-the-loop/walkthrough.md#words-used-above) and [lesson 2](../02-tools/walkthrough.md#words-used-above) walkthroughs explain the rest.

| Term | Meaning here |
|---|---|
| **error result** | An `Error: ...` string returned as a tool call's result, so the model can read what went wrong instead of the run crashing. |
| **`_dispatch` checks** | Unknown tool, invalid JSON, not an object, `validate_args`, then the tool itself inside `try`. The first failure becomes the result. |
| **`validate_args`** | Checks a call's arguments against the tool's own JSON schema: missing required parameters, unknown parameters, wrong types. |
| **loop guard** | The check in `_run_tool_call` that refuses the third identical `(name, arguments)` call in a row with `LOOP_MESSAGE`. |
| **`max_turns`** | The most requests one `run` may make (50 by default). Reaching it returns `stop_reason="max_turns"`. |
| **`stop_reason`** | Why `run` returned: `done` (the model answered), `error` (a request failed), `max_turns` (the limit was reached) or `truncated` (the answer was cut off). |
| **`openai.APIError`** | The base class of every error the `openai` library raises for a failed request: connection errors, timeouts and HTTP errors like `400`. |
| **exit status** | The number a program gives the shell when it ends: 0 for success, anything else for failure. `echo $?` prints it. |
| **stderr** | The output stream for errors. It shows in the terminal but isn't captured by `> file`. |
| **constrained generation** | A server limiting which tokens a model may write next, for example only names from a schema. The section on what LM Studio didn't let through shows behaviour consistent with it. |
