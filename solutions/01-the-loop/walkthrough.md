# Walkthrough: one `ask`, through the lesson 1 code

This page follows one command from the moment you press Enter to the moment the answer is printed:

```
uv run python -m agent ask "Read notes.txt and tell me the second line." --root /tmp/scratch1
```

It assumes the lesson 1 reference solution (this folder's `agent/` package) is the `agent/` package being run. At each step it shows the code that runs, explains why that code is written the way it is, and shows what the program's state is afterwards. It combines the lesson's [step-by-step walkthrough](../../lessons/01-the-loop/README.md#what-happens-when-you-run-ask-step-by-step) with this folder's [file-by-file explanation](README.md) into one story.

Every request, reply, id, token count and timing below comes from one real run on 2026-11-28, against `qwen/qwen3.8-27b` in LM Studio. The rendered prompts and the model's raw output come from the same run, captured with `lms log stream`. Your own run will have a different tool-call id, slightly different wording and different timings, but the same shape. [Why your run may differ from this page](#why-your-run-may-differ-from-this-page) explains why.

## Running it yourself

The practice project is a folder with a three-line `notes.txt`:

```
uv run python scripts/make_fixture.py scratch /tmp/scratch1
```

(or `mkdir -p /tmp/scratch1 && printf 'alpha\nbeta\ngamma\n' > /tmp/scratch1/notes.txt`). Then there are two ways to run this code:

- **It's your `agent/`**, because you've written lesson 1 yourself or copied this solution into it: run the command from the repository root.
- **Leave your `agent/` alone**: `cd solutions/01-the-loop` and run the same command there. `python -m agent` imports the `agent` package from the folder you're in, so this folder's package runs instead of yours. That's how the run on this page was made. The only difference is where the log goes: `.agent/logs/` inside the folder you ran from.

To watch what LM Studio turns each request into, run this in a second terminal first:

```
lms log stream -s model --filter input,output
```

### Why your run may differ from this page

`config.sampling()` returns `{}` (step 3f), so the requests carry no `temperature` and no `seed`, and LM Studio samples with its own defaults. At each step the model gives every possible next token a probability, and the server draws one at random. The same request can get a different reply, and once one reply differs, every later request differs too. The [lesson 2 walkthrough](../02-tools/walkthrough.md#why-your-run-may-take-a-different-route) shows five runs of one question taking five different routes. Here the route is short, so most of the difference is in the wording and how long the model thinks, but the calls can change too.

To make your own runs repeatable, put `AGENT_TEMPERATURE=0` (always the most likely token) or `AGENT_SEED=42` (random, but the same draws each time) in front of the command. Neither recreates this page's run, which used the default sampling.

To check your code against this page, compare **request 1**, not the route. It's built only from your code and the question, so with this solution's code it matches step 5 exactly, down to its 382 prompt tokens. Later requests hold the model's own replies, so they can differ even when your code is right.

## The code at a glance

Ten files, about 460 lines, plus an `agent/__init__.py` that holds only a docstring. The table says which step of this walkthrough uses each one.

| File | Lines | What's in it | Used in step |
|---|---|---|---|
| `agent/__main__.py` | 79 | the command line: `main`, `build_parser`, `_ask`, `_log` (and lesson 0's `_smoke`) | 1, 2, 3, 10, afterwards |
| `agent/config.py` | 67 | `Config`, `load_config`: server address, model, log folder, sampling | 3 |
| `agent/client.py` | 61 | `make_client` (and lesson 0's `smoke_test`) | 3 |
| `agent/workspace.py` | 13 | `Workspace`: the folder the agent works in | 3, 7 |
| `agent/tools/__init__.py` | 14 | `make_default_tools`: which tools the agent gets | 3 |
| `agent/tools/files.py` | 33 | `make_read_file`: the `read_file` tool | 3, 7 |
| `agent/tools/registry.py` | 42 | `Tool`, `ToolRegistry`: what a tool is, and running one by name | 3, 5, 7 |
| `agent/loop.py` | 64 | `TurnResult`, `Agent`: the loop | 3 to 9 |
| `agent/messages.py` | 29 | `Usage`, `message_to_dict`: token counts, and what goes into the history | 4, 6, 9 |
| `agent/log.py` | 56 | `RequestLog`, `read_log`, `latest_log`, `format_entry`: the request log | 3, 5, 8, afterwards |

`config.py` and `client.py` are unchanged from lesson 0. Everything else is new in lesson 1, except `__main__.py`, which gains the `ask` and `log` commands.

## The big picture

Three parties are involved. It helps to keep them apart:

- **You**, at the terminal. You type one command and later see one line of output.
- **The harness**: the Python code in `agent/`. It holds the conversation, runs tools and talks to the server. It's the only party that can touch files.
- **The model server**: LM Studio, at `http://localhost:1234/v1`. It receives a conversation, runs the model over it, and returns the model's next message. It **remembers nothing between requests**. Each request must carry the whole conversation so far.

The model can't read `notes.txt`. All it can do is reply "please call `read_file` with `{"path": "notes.txt"}`". So answering this one question takes **two requests**:

```
 you          harness (agent/)                             LM Studio (the model)
  |  ask "..."   |                                                  |
  |------------->|  request 1: [your question] + the tool list      |
  |              |------------------------------------------------->|
  |              |  reply 1: "call read_file(notes.txt)"            |
  |              |<-------------------------------------------------|
  |              |  runs read_file itself, gets the file's text     |
  |              |  request 2: [question, call, file text] + tools  |
  |              |------------------------------------------------->|
  |              |  reply 2: "The second line ... is beta."         |
  |              |<-------------------------------------------------|
  |  prints it   |                                                  |
  |<-------------|                                                  |
```

That repetition (send, run any tools the model asked for, send again) is **the loop**. Here it is, the heart of the lesson, from `agent/loop.py`, with the step numbers used below:

```python
# agent/loop.py, class Agent
def run(self, user_message: str) -> TurnResult:
    self.messages.append({"role": "user", "content": user_message})          # step 4
    usage = Usage()
    turns = 0
    while True:
        completion = self._request()                                          # steps 5 and 8
        turns += 1
        if completion.usage:
            usage += Usage(completion.usage.prompt_tokens, completion.usage.completion_tokens)
        message = completion.choices[0].message
        self.messages.append(message_to_dict(message))                       # step 6
        if not message.tool_calls:                                            # step 9: no calls, done
            return TurnResult(message.content or "", "done", turns, usage)
        for tc in message.tool_calls:                                         # step 7
            self.messages.append({"role": "tool", "tool_call_id": tc.id,
                                  "content": self._run_tool_call(tc)})
```

Keep one variable in mind throughout: **`self.messages`**, the conversation history. It's a plain Python list of dicts, and the whole run is that list growing from one message to four.

## Step 1. Python starts and finds the package

- **`uv run`** makes sure the project's virtual environment (`.venv`, with `openai` and `rich` installed) exists and is up to date, then runs the rest of the command with that environment's Python.
- **`python -m agent`** means "run the package `agent` as a program". Python looks for a folder called `agent/` in the current directory, which is why you run from the repository root (or from this folder, to run this copy), and runs `agent/__main__.py`.
- At the bottom of that file:

```python
# agent/__main__.py
def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
```

`main()` returns a number, and `SystemExit` makes it the process's exit code (0 means success).

**Why `main` takes `argv` as a parameter:** with `None`, `argparse` reads the real command line. A test can call `main(["ask", "..."])` directly, without starting a new process.

## Step 2. `argparse` works out what you asked for

```python
# agent/__main__.py
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="agent")
    sub = parser.add_subparsers(dest="command", required=True)
    smoke = sub.add_parser("smoke", help="check the model server and tool calling")
    smoke.set_defaults(func=_smoke)
    ask = sub.add_parser("ask", help="send one prompt and print the final answer")
    ask.add_argument("prompt")
    ask.add_argument("--root", default=".", help="directory the agent works in")
    ask.set_defaults(func=_ask)
    log = sub.add_parser("log", help="print a request log")
    log.add_argument("path", nargs="?", help="log file (default: the latest)")
    log.set_defaults(func=_log)
    return parser
```

The parser gets the words after `agent`:

```
["ask", "Read notes.txt and tell me the second line.", "--root", "/tmp/scratch1"]
```

The shell has already removed the quotes, so the question arrives as **one** word. The parser matches `ask` and produces:

```python
args.command == "ask"
args.prompt  == "Read notes.txt and tell me the second line."
args.root    == "/tmp/scratch1"         # "." if you leave --root out
args.func    == _ask                    # from ask.set_defaults(func=_ask)
```

`main()` then calls `args.func(args)`, which is `_ask(args)`.

**Why it's written this way:** each subcommand stores the function that handles it (`set_defaults(func=...)`), so `main` never needs an `if command == "ask"` chain. Lesson 0 had only `smoke`; lesson 1 adds `ask` and `log`; later lessons add `chat`, `run` and `eval` the same way, without touching `main`. `required=True` makes a bare `python -m agent` print usage instead of doing nothing.

## Step 3. `_ask` builds the pieces and connects them

```python
# agent/__main__.py
def _ask(args) -> int:
    config = load_config()
    agent = Agent(make_client(config), config.model,
                  make_default_tools(Workspace(Path(args.root))),
                  log=RequestLog.for_session(config.log_dir), sampling=config.sampling())
    result = agent.run(args.prompt)
    print(result.final_text)
    return 0
```

The second statement builds six objects. Read it inside out.

### 3a. `load_config()`: where the server is, and which model

```python
# agent/config.py
@dataclass(frozen=True)
class Config:
    base_url: str = "http://localhost:1234/v1"
    model: str = "qwen/qwen3.8-27b"
    api_key: str = "lm-studio"
    context_window: int = 32768
    log_dir: Path = Path(".agent/logs")
    # Sampling. None means "send nothing and use the server's default".
    temperature: float | None = None
    top_p: float | None = None
    seed: int | None = None

def load_config(env: Mapping[str, str] | None = None, file: Path | None = None) -> Config:
    env = os.environ if env is None else env
    file = Path("agent.json") if file is None else Path(file)
    values: dict = {}
    if file.is_file():
        ...                                  # take known keys from agent.json
    for name, var in _ENV.items():           # AGENT_BASE_URL, AGENT_MODEL, ...
        if var in env:
            values[name] = _coerce(name, env[var])
    return Config(**values)
```

Three layers, each overriding the one before: the defaults in `Config`, then `agent.json` in the current folder if there is one, then `AGENT_*` environment variables (`_coerce` turns `"16384"` into `16384`). `Config(**values)` passes each setting that was found as a keyword argument, so `{"model": "qwen3:4b"}` becomes `Config(model="qwen3:4b")`; [step 3d](#what--means-kwargs-fnargs-and-configvalues) explains `**`. With nothing set, you get the defaults: `base_url="http://localhost:1234/v1"`, `model="qwen/qwen3.8-27b"`, `log_dir=Path(".agent/logs")`.

**Why:** the defaults match the course's setup, so there's nothing to configure. Switching to another model or server is a setting, not a code change. `frozen=True` means nothing can change the settings halfway through a run. `env` and `file` can be passed in, so the tests check every layer without touching your real environment. This file is lesson 0's, unchanged.

### 3b. `make_client(config)`: the OpenAI library, pointed at LM Studio

```python
# agent/client.py
def make_client(config: Config) -> openai.OpenAI:
    return openai.OpenAI(base_url=config.base_url, api_key=config.api_key)
```

This is the official `openai` library, aimed at `http://localhost:1234/v1` instead of OpenAI's servers. LM Studio speaks the same API. **Creating the client sends nothing.** It only stores where to send requests later. LM Studio ignores the key, but the library insists on having one.

### 3c. `Workspace(Path("/tmp/scratch1"))`: the folder the agent works in

```python
# agent/workspace.py
class Workspace:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()

    def resolve(self, path: str) -> Path:
        """Relative paths are taken relative to the root; absolute paths are kept."""
        return self.root / path
```

`ws.root` becomes the absolute path `/tmp/scratch1`, and `ws.resolve("notes.txt")` will return `/tmp/scratch1/notes.txt`. This is how a relative path from the model becomes a real file.

**Why a class for two lines:** every file tool needs the same root, and later lessons hang more state on it: the read tracker (lesson 4), the sandbox settings and the "stay inside the project" check (lesson 5), the to-do list (lesson 9). Passing one `Workspace` around now means those changes never touch the tools' signatures.

**Deliberately naive for now:** nothing stops `../something` or an absolute path from leaving the folder. `Path("/tmp/scratch1") / "/etc/passwd"` is `/etc/passwd`. Lesson 5 makes `resolve` refuse them.

### 3d. `make_default_tools(ws)`: the tools, and what a tool is

```python
# agent/tools/__init__.py
def make_default_tools(ws: Workspace, **kwargs) -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(make_read_file(ws))
    return registry
```

A tool has two halves, side by side in one dataclass: what the **model** sees (`name`, `description`, `parameters`) and what the **harness** runs (`fn`):

```python
# agent/tools/registry.py
@dataclass
class Tool:
    name: str
    description: str
    parameters: dict  # JSON schema
    fn: Callable[..., str]
    read_only: bool = False

class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool
```

and the one tool, `read_file`:

```python
# agent/tools/files.py
def make_read_file(ws: Workspace) -> Tool:
    def read_file(path: str, offset: int = 1, limit: int = 2000) -> str:
        p = ws.resolve(path)
        if not p.is_file():
            return f"Error: file not found: {path}"
        lines = p.read_text().splitlines()
        start = max(offset, 1) - 1
        chosen = lines[start:start + limit]
        return "\n".join(f"{n:>6}\t{line}" for n, line in enumerate(chosen, start + 1))

    return Tool(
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

Nothing is read yet. This only builds the registry: `{"read_file": Tool(...)}`.

**Why it's written this way:**

- **`read_file` is a closure.** It's defined inside `make_read_file(ws)`, so it remembers `ws` without being passed it. The model sends only `path`; it never has to know, or choose, the project folder.
- **A registry, not a bare function.** The loop doesn't need to know which tools exist. Lesson 2 adds three more and the loop doesn't change at all.
- **The description is all the model learns about the tool.** So it says what comes back (numbered lines) and how to read part of a large file. Lesson 0's `smoke` still uses its own simpler schema, with only `path`.
- **`**kwargs` is accepted and ignored**, so later lessons can add options (`confirm_bash` in lesson 2, `client` and `model` for subagents in lesson 10) without breaking callers. The next section explains what `**kwargs` means.
- **`read_only=True`** isn't used yet. Lesson 5's permission policy uses it to let reading tools run without asking you.

#### What `**` means: `**kwargs`, `fn(**args)` and `Config(**values)`

Python's `**` does two opposite jobs, and the lesson 1 code uses both.

- **In a `def`, `**` collects.** `def make_default_tools(ws: Workspace, **kwargs)` accepts `ws` plus *any* keyword arguments (`name=value`), and puts the extras in a dict called `kwargs`. The name is short for "keyword arguments". It's only a convention: `**options` would work the same. The `**` is what does the work.
- **In a call, `**` spreads.** `f(**d)` takes a dict `d` and passes each key as a keyword argument. So `tool.fn(**{"path": "notes.txt"})` is the same call as `read_file(path="notes.txt")`. That's how step 7 turns the model's JSON into a Python call without knowing which tool it is.
- **Inside a dict literal, `**` copies another dict in.** `{"model": m, **self.sampling}` is a new dict with `model` plus every key of `self.sampling` (step 5).

In step 5, `kwargs` is also the name of an ordinary variable in `_request`, which holds the request's arguments as a dict. It has no `**` in front where it's built, so it's just a dict. `create(**kwargs)` then spreads it into keyword arguments, using the second job above.

Here is what each form does, run against this folder's code with a three-line `notes.txt`:

| Code | Result | Where it's used |
|---|---|---|
| `def probe(ws, **kwargs): return kwargs`, then `probe(ws)` | `{}`: no extras, so an empty dict | |
| `probe(ws, confirm_bash=print)` | `{'confirm_bash': <built-in function print>}` | |
| `make_default_tools(ws, confirm_bash=print)` | a registry with just `read_file`: the extra is collected and ignored | lesson 2 passes `confirm_bash` |
| `make_default_tools(ws, "x")` | `TypeError: make_default_tools() takes 1 positional argument but 2 were given`. `**` only collects keyword arguments | |
| `tool.fn(**{"path": "notes.txt"})` | `'     1\talpha\n     2\tbeta\n     3\tgamma'` | step 7 |
| `tool.fn(**{"path": "notes.txt", "offset": 2, "limit": 1})` | `'     2\tbeta'` | step 7 |
| `tool.fn(**{"path": "notes.txt", "mode": "r"})` | `TypeError: make_read_file.<locals>.read_file() got an unexpected keyword argument 'mode'`. Spreading a key the function doesn't accept fails | step 7's "deliberately naive" |
| `Config(**{"model": "qwen3:4b"}).model` | `'qwen3:4b'` | step 3a |
| `Config(**{}) == Config()` | `True`: spreading an empty dict passes nothing, so every default stays | step 3a, with nothing set |
| `{"model": "m", **{"seed": 42}}` | `{'model': 'm', 'seed': 42}` | step 5, with `AGENT_SEED=42` |
| `{"model": "m", **{}}` | `{'model': 'm'}` | step 5, this run: `sampling()` is `{}` |

The `mode` row is why lesson 3 changes `dispatch`. The model chooses the argument names, and one that `read_file` doesn't accept ends the run with a traceback.

### 3e. `RequestLog.for_session(config.log_dir)`: the request log

```python
# agent/log.py
class RequestLog:
    def __init__(self, path: Path, agent: str = "main"):
        self.path = Path(path)
        self.agent = agent

    @classmethod
    def for_session(cls, log_dir: Path) -> "RequestLog":
        log_dir = Path(log_dir)
        log_dir.mkdir(parents=True, exist_ok=True)
        return cls(log_dir / f"{datetime.now():%Y%m%d-%H%M%S}.jsonl")
```

It creates `.agent/logs/` if needed and picks a file name from the current time. In this run: `20261128-171759.jsonl`. **Nothing is written yet.** The path is relative to the folder you ran the command from, not to `--root`, so logs collect in the course repository and the scratch project stays clean.

### 3f. `config.sampling()`: sampling settings, if any

```python
# agent/config.py, class Config
def sampling(self) -> dict:
    """The sampling settings that are set, as request keyword arguments."""
    return {name: value for name, value in (
        ("temperature", self.temperature), ("top_p", self.top_p), ("seed", self.seed),
    ) if value is not None}
```

None are set, so this returns `{}`. An empty dict adds nothing to the requests, and LM Studio uses its own defaults.

### 3g. `Agent(...)`: store everything, start an empty history

```python
# agent/loop.py
class Agent:
    def __init__(self, client, model: str, tools: ToolRegistry, *,
                 system: str | None = None, log: RequestLog | None = None,
                 sampling: dict | None = None):
        self.client = client
        self.model = model
        self.tools = tools
        self.log = log
        self.sampling = dict(sampling or {})  # temperature, top_p, seed; empty: server defaults
        self.messages: list[dict] = []
        if system:
            self.messages.append({"role": "system", "content": system})
```

It just stores what it's given. No `system` was passed (lesson 6 builds the system prompt), so the history starts empty:

```python
self.messages == []
```

**Why `self.messages` belongs to the `Agent`, not to `run`:** the history outlives one call to `run`, so a second `run` would continue the same conversation. That's what lets lesson 7 build an interactive chat on the same class. `dict(sampling or {})` copies the settings, so the caller's dict can't be changed through the agent.

## Step 4. The question goes into the history

`_ask` calls `agent.run("Read notes.txt and tell me the second line.")`. The first line of `run` appends the question:

```python
self.messages == [
    {"role": "user", "content": "Read notes.txt and tell me the second line."},
]
```

`usage` starts at zero and `turns` at 0. `Usage` is a small frozen dataclass that can be added:

```python
# agent/messages.py
@dataclass(frozen=True)
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(self.prompt_tokens + other.prompt_tokens,
                     self.completion_tokens + other.completion_tokens)
```

so the loop can write `usage += Usage(...)`. Then the `while True:` loop starts.

## Step 5. Request 1: the harness asks the model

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

The `tools` list comes from the registry:

```python
# agent/tools/registry.py, class ToolRegistry
def schemas(self) -> list[dict]:
    return [{"type": "function",
             "function": {"name": t.name, "description": t.description,
                          "parameters": t.parameters}}
            for t in self._tools.values()]
```

`create(**kwargs)` turns the arguments into JSON and sends an HTTP `POST` to `http://localhost:1234/v1/chat/completions`. This is the request body, from the log:

```json
{
  "model": "qwen/qwen3.8-27b",
  "messages": [
    {"role": "user", "content": "Read notes.txt and tell me the second line."}
  ],
  "tools": [
    {"type": "function",
     "function": {
       "name": "read_file",
       "description": "Read a text file. Returns numbered lines. Use offset (1-based line) and limit to read part of a large file.",
       "parameters": {
         "type": "object",
         "properties": {
           "path":   {"type": "string",  "description": "File path"},
           "offset": {"type": "integer", "description": "First line to read (1-based)"},
           "limit":  {"type": "integer", "description": "Maximum number of lines"}
         },
         "required": ["path"]}}}
  ]
}
```

The `tools` list is a *description* of the tool, not the tool itself. The model only ever sees this description. The Python function stays on your machine.

The call **blocks** (waits) until the reply is complete. This one took **0.594 s**.

### Inside LM Studio: the chat template

A model doesn't read "messages" or "tools". It reads one long sequence of tokens and predicts what comes next. So before anything is generated, LM Studio turns your JSON into text, laid out *exactly* the way the model saw during training. The model's makers ship that layout as a small program called the **chat template**, written in Jinja (a templating language). It's stored in the model file itself: for this model, the `tokenizer.chat_template` entry in `Qwen3.8-27B-Q4_K_M.gguf`, 173 lines long. Ollama and vLLM run the same kind of template.

This is the text the template made of request 1, from `lms log stream`, with nothing removed:

```text
<|im_start|>system
Reasoning effort is set to xhigh. Please think carefully through the task, validate key assumptions, consider plausible alternatives, and prioritize correctness, consistency, and clarity in the final answer.

# Tools

You have access to the following functions:

<tools>
{"type": "function", "function": {"name": "read_file", "description": "Read a text file. Returns numbered lines. Use offset (1-based line) and limit to read part of a large file.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "offset": {"type": "integer", "description": "First line to read (1-based)"}, "limit": {"type": "integer", "description": "Maximum number of lines"}}, "required": ["path"]}}}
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
Read notes.txt and tell me the second line.<|im_end|>
<|im_start|>assistant
<think>
```

Reading it from the top:

- **`<|im_start|>` and `<|im_end|>`** are *special tokens*: single tokens the model learned as "a message starts here" and "a message ends here". The word after `<|im_start|>` is the role.
- **There's a system message you never sent.** The template wrote one anyway. Its first line comes from a template setting, `reasoning_effort`, which defaults to `xhigh` when the request doesn't set it.
- **Your `tools` list went into the system message**, inside `<tools>...</tools>`, followed by about 20 lines of instructions on how to call a function. Together these are most of the prompt's **382 tokens**; your question is about a dozen. Every tool you add in lesson 2 is sent again on every request.
- **The call format isn't JSON.** The model is told to write `<tool_call><function=read_file><parameter=path>...`. That's the format this model family was trained on.
- **The prompt ends halfway through a message**, with `<|im_start|>assistant` and `<think>`. This is the *generation prompt*: the model continues the text from there, so it starts by thinking.

The model then wrote this, one token at a time (its raw output, from the same log):

```text
The user is asking me to read notes.txt and tell them the second line. Let's read the file.
</think>

<tool_call>
<function=read_file>
<parameter=path>
notes.txt
</parameter>
</function>
</tool_call>
```

LM Studio **parses** that text back into JSON. The part before `</think>` becomes `reasoning_content`. The `<tool_call>` block becomes an entry in `tool_calls`, with the parameters turned into an `arguments` JSON string and a random `id` that LM Studio makes up. What's left over becomes `content`, which is why `content` is `""` below.

If a server doesn't know a model's call format, this parsing fails: the call arrives as plain text in `content`, and `tool_calls` is empty. This loop would then take that text as the final answer and stop. Nothing in the course repairs that, because the fix depends on the model; use a model and server that support tool calling together.

### What comes back

The library turns the JSON reply into a Python object, `completion`. The part that matters is `completion.choices[0]`, shown here in full, from the log:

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
      {"id": "NjEGrSVpJI62A3prAUEKetjto8EcAjJj",
       "function": {"arguments": "{\"path\":\"notes.txt\"}", "name": "read_file"},
       "type": "function"}
    ],
    "reasoning_content": "The user is asking me to read notes.txt and tell them the second line. Let's read the file."
  }
}
```

and `completion.usage` has `prompt_tokens=382, completion_tokens=51`, of which `reasoning_tokens=22`. Points to notice:

- **`finish_reason: "tool_calls"`**: the model stopped because it wants a tool run.
- **`content` is `""`**: there's no text for you yet.
- **`arguments` is a string**, `"{\"path\":\"notes.txt\"}"`: JSON text inside JSON, not a dict. The harness must parse it.
- **The `id`** is a random string LM Studio made up. The harness must quote it back with the result.
- **`reasoning_content`** is the model's thinking. It's useful to read, but it won't go into the history.
- **Most of the fields are empty** (`refusal`, `annotations`, `audio`, `function_call`). Step 6 leaves them out.

(The reply also carries a `stats` field outside `choices`, with counts of "draft tokens". That's LM Studio reporting on speculative decoding, a speed-up where a small model guesses tokens for the big one to check. It doesn't change the answer, and it isn't part of the standard API.)

### The first log line

Before returning, `_request` calls `RequestLog.record`:

```python
# agent/log.py, class RequestLog
def record(self, request: dict, response: dict, duration_s: float) -> None:
    entry = {"ts": datetime.now().isoformat(), "agent": self.agent,
             "duration_s": round(duration_s, 3), "request": request, "response": response}
    self.path.parent.mkdir(parents=True, exist_ok=True)
    with self.path.open("a") as f:
        f.write(json.dumps(entry, default=str) + "\n")
```

It appends one line of JSON: the time (`2026-11-28T17:18:00.279386`), the agent's name (`main`), the duration (`0.594`), exactly what was sent, and the whole reply as plain dicts (`completion.model_dump()`), reasoning included.

**Why:**

- **Your program is the only place the full conversation exists.** The server keeps nothing. When a run goes wrong, the log answers "what did the model see, and what did it say?"
- **The full reply goes in the log**, not just what the history keeps. The reasoning that step 6 drops is exactly what you want to read when working out why the model did something.
- **JSON Lines** (one object per line) can be appended to without reading the file, and survives a crash halfway through a run.
- **`default=str`** turns anything that isn't plain JSON (a `Path`, say) into text instead of failing.

## Step 6. The model's reply goes into the history

Back in `run`: `turns` becomes 1, and `usage` becomes `Usage(382, 51)`. Then the reply is converted:

```python
# agent/messages.py
def message_to_dict(msg) -> dict:
    """Turn an SDK assistant message into a plain dict for the history.

    ``reasoning_content`` is deliberately not kept.
    """
    out: dict = {"role": "assistant", "content": msg.content}
    if msg.tool_calls:
        out["tool_calls"] = [
            {"id": tc.id, "type": "function",
             "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
            for tc in msg.tool_calls
        ]
    return out
```

The history now holds two messages:

```python
self.messages == [
    {"role": "user", "content": "Read notes.txt and tell me the second line."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "NjEGrSVpJI62A3prAUEKetjto8EcAjJj", "type": "function",
         "function": {"name": "read_file", "arguments": "{\"path\":\"notes.txt\"}"}}]},
]
```

**Why it's written this way:**

- **The reasoning is left out on purpose.** Sending it back would cost prompt tokens on every later request, in a 32K window. The Qwen3 model card advises leaving it out. It isn't lost: the log has it.
- **Only `role`, `content` and `tool_calls`.** The library's object carries many mostly empty fields. Copying only what the API needs keeps the history small and easy to read, and it can be turned into JSON for the log and the tests.
- **`content` stays exactly as sent** (`""` here, `None` on some servers). The history should record what the server said.
- **`tool_calls` is added only when there are some**, so a plain answer looks like any other assistant message: `{"role": "assistant", "content": "..."}`.
- **Plain dicts, not the library's objects**, because the history is sent back to the server on every request and written to logs. Dicts make that, and testing, simple.

`message.tool_calls` isn't empty, so `if not message.tool_calls` is false and the loop does **not** return.

## Step 7. The harness runs the tool

For each tool call (there's one), the loop calls `_run_tool_call`:

```python
# agent/loop.py, class Agent
def _run_tool_call(self, tool_call) -> str:
    """Run one tool call and return the result text."""
    fn = tool_call.function
    return self.tools.dispatch(fn.name, fn.arguments)
```

which hands the name and the arguments string to the registry:

```python
# agent/tools/registry.py, class ToolRegistry
def get(self, name: str) -> Tool | None:
    return self._tools.get(name)

def dispatch(self, name: str, raw_arguments: str) -> str:
    tool = self.get(name)
    if tool is None:
        return f"Error: unknown tool: {name}"
    args = json.loads(raw_arguments)
    return tool.fn(**args)
```

So `dispatch("read_file", '{"path":"notes.txt"}')` does three things:

1. `self.get("read_file")` finds the `Tool`.
2. `json.loads('{"path":"notes.txt"}')` turns the string into the dict `{"path": "notes.txt"}`.
3. `tool.fn(**args)` calls the function with those keyword arguments, exactly `read_file(path="notes.txt")`. `offset` and `limit` keep their defaults, 1 and 2000.

Inside `read_file` (step 3d's code), `ws.resolve("notes.txt")` gives `/tmp/scratch1/notes.txt`. The file exists, so it's read and split into lines, `["alpha", "beta", "gamma"]`. Each line gets a right-aligned number and a tab (`f"{n:>6}\t{line}"`), and the lines are joined with newlines:

```
     1	alpha
     2	beta
     3	gamma
```

The loop wraps that in a `tool` message carrying **the same id** as the call, and appends it:

```python
self.messages == [
    {"role": "user", "content": "Read notes.txt and tell me the second line."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "NjEGrSVpJI62A3prAUEKetjto8EcAjJj", "type": "function",
         "function": {"name": "read_file", "arguments": "{\"path\":\"notes.txt\"}"}}]},
    {"role": "tool", "tool_call_id": "NjEGrSVpJI62A3prAUEKetjto8EcAjJj",
     "content": "     1\talpha\n     2\tbeta\n     3\tgamma"},
]
```

**Why it's written this way:**

- **Every call in a reply is run, in order**, and each gets its own `tool` message with its own `tool_call_id`. A model can ask for several tools at once; the id is how the API pairs each result with its call. Send a request whose history ends on a call with no result after it, and LM Studio rejects it with a `400` (`Cannot continue an assistant message that contains tool calls.`).
- **Line numbers** let the model say "line 2", and later, in lesson 4, point at exactly what to edit.
- **`offset` and `limit`** let a large file be read in pieces. Every result is sent again on every later request, so a whole large file costs tokens over and over.
- **A missing file returns a string, not an exception.** The model reads `Error: file not found: ...` and can try another path. Lesson 3 makes this the rule for every error.
- **`_run_tool_call` is its own method** (as `_request` is), because later lessons hook in exactly there: the repeated-call guard in lesson 3, the permission check in lesson 5.

**Deliberately naive for now:** `dispatch` trusts the model. Arguments that aren't valid JSON, or a parameter `read_file` doesn't accept, raise an exception that ends the whole run with a traceback. Only an unknown tool name already gets an error string. Lesson 3 makes `dispatch` never raise. `read_file` has no limit on output size (lesson 2 adds one).

The `for` loop ends, and the `while True:` loop goes round again.

## Step 8. Request 2: same question, more history

`_request` (step 5's code) runs again, unchanged. What's different is `self.messages`: it now holds the three messages built in steps 4, 6 and 7. The server kept nothing from request 1, so everything the model needs has to be in this request: the question, the fact that it asked for `read_file`, and what `read_file` returned.

This step follows request 2 all the way through, in four stages:

1. **8a.** The JSON the harness sends.
2. **8b.** The text LM Studio's chat template turns it into, which is what the model actually reads.
3. **8c.** The text the model writes back.
4. **8d.** The JSON LM Studio makes of that text.

### 8a. The request the harness sends

`create(**kwargs)` sends another `POST` to `http://localhost:1234/v1/chat/completions`. Here's the whole body, copied from the second line of the log:

```json
{
  "model": "qwen/qwen3.8-27b",
  "messages": [
    {
      "role": "user",
      "content": "Read notes.txt and tell me the second line."
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "NjEGrSVpJI62A3prAUEKetjto8EcAjJj",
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
      "tool_call_id": "NjEGrSVpJI62A3prAUEKetjto8EcAjJj",
      "content": "     1\talpha\n     2\tbeta\n     3\tgamma"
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
            "path":   {"type": "string",  "description": "File path"},
            "offset": {"type": "integer", "description": "First line to read (1-based)"},
            "limit":  {"type": "integer", "description": "Maximum number of lines"}
          },
          "required": ["path"]
        }
      }
    }
  ]
}
```

Where each part comes from:

| Part of the body | Where it came from |
|---|---|
| `messages[0]`, the `user` message | Step 4: your question, unchanged. |
| `messages[1]`, the `assistant` message | Step 6: request 1's reply, cut down to `role`, `content` and `tool_calls`. Its `reasoning_content` isn't here. |
| `messages[2]`, the `tool` message | Step 7: `read_file`'s output, with the call's `id` repeated as `tool_call_id`. |
| `tools` | `self.tools.schemas()` again. It's identical to request 1, and it's sent on every request. |
| `model` | `config.model`, the same as before. |

Compared with request 1, two messages were added at the end and nothing else changed. The history only grows by appending, which matters in 8b.

### 8b. Inside LM Studio: what the chat template made of it

As in step 5, LM Studio runs the model's chat template over this JSON and gives the model the resulting text. Here's that text, from `lms log stream`, with nothing removed:

```text
<|im_start|>system
Reasoning effort is set to xhigh. Please think carefully through the task, validate key assumptions, consider plausible alternatives, and prioritize correctness, consistency, and clarity in the final answer.

# Tools

You have access to the following functions:

<tools>
{"type": "function", "function": {"name": "read_file", "description": "Read a text file. Returns numbered lines. Use offset (1-based line) and limit to read part of a large file.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "offset": {"type": "integer", "description": "First line to read (1-based)"}, "limit": {"type": "integer", "description": "Maximum number of lines"}}, "required": ["path"]}}}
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
Read notes.txt and tell me the second line.<|im_end|>
<|im_start|>assistant
<think>

</think>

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
</tool_response><|im_end|>
<|im_start|>assistant
<think>
```

That's **439 tokens**. The system message and your question are exactly as in request 1. Here's how each JSON message turned into text:

| JSON message | Text the model reads |
|---|---|
| (none) | The `system` message, written by the template: the reasoning-effort line, the `tools` list and the call instructions. The same as in request 1. |
| `messages[0]`, `user` | `<\|im_start\|>user`, your question, `<\|im_end\|>`. The same as in request 1. |
| `messages[1]`, `assistant` | `<\|im_start\|>assistant`, an empty `<think></think>` block, then a `<tool_call>` block, then `<\|im_end\|>`. `content` was `""`, so it adds no text. |
| `messages[2]`, `tool` | `<\|im_start\|>user` (not `tool`), then the result between `<tool_response>` and `</tool_response>`, then `<\|im_end\|>`. |
| (none) | `<\|im_start\|>assistant` and `<think>`: the generation prompt again, so the model's next turn starts with thinking. |

Things to notice:

- **Request 1's prompt is still all here.** The text up to `<|im_start|>assistant` is the same, character for character. Only the end changed: request 1 ended with `<think>` and a blank line, and this request carries on from there with the call. So the model processes the first request's tokens a second time. That's where step 9's total of 821 prompt tokens comes from. (Because only the end changed, a server can keep its work on the shared start and skip recomputing it. This is called *prefix caching*. Whether LM Studio did so here isn't shown in the log. Either way, it only works if the start stays the same, so anything that rewrites earlier messages or changes the system prompt between requests rules it out.)
- **Request 1's thinking isn't here.** The assistant turn has an empty `<think>` block because the history doesn't keep `reasoning_content` (step 6). This template *would* write the thinking back if you sent it, because its `preserve_thinking` setting is on by default. So leaving it out is the harness's choice. Here that saved about 20 tokens; over a long session it saves thousands.
- **Your `arguments` string was turned back into the model's own format.** The template parsed `"{\"path\":\"notes.txt\"}"` and wrote each key as a `<parameter=path>` block, as the model wrote it in step 5.
- **The tool result became a `user` message** wrapped in `<tool_response>`, and **`tool_call_id` appears nowhere.** The model matches a result to its call by position: results follow the calls, in order. The id belongs to the HTTP API, and the model never reads it. LM Studio doesn't even check it: in a test, it accepted a made-up `tool_call_id`. Its only check is step 7's `400`, for a call with no result after it at all. OpenAI's own API is stricter. Either way, getting the pairing right is the harness's job.
- **The first line lost its leading spaces.** `read_file` returned `"     1\talpha\n..."`, but the template trims the start and end of each message, so it became `1\talpha`. Lines 2 and 3 keep theirs, because the trimming only touches the very start and end. It doesn't matter here. Just remember that the model doesn't always read exactly what you sent.
- **Everything the model knows is in this text.** There's no hidden state anywhere. If you want to know why the model answered as it did, this text and its settings are the whole explanation, which is why `lms log stream` is worth running whenever a model does something odd.

### 8c. What the model writes

The model continues from `<think>`, one token at a time. Its raw output, from the same log:

```text
The file has three lines:
1. alpha
2. beta
3. gamma

The second line is "beta".
</think>

The second line of notes.txt is: **beta**
```

It wrote 41 tokens, 23 of them thinking, and then stopped by writing the end-of-message token `<|im_end|>`. That token isn't shown in the output, but it's how LM Studio knows the model is done.

### 8d. What comes back

LM Studio parses the text as in step 5:

- The part before `</think>` becomes `reasoning_content`.
- There's no `<tool_call>` block, so `tool_calls` is an empty list.
- What's left, with the blank lines trimmed, becomes `content`.
- The model stopped by writing `<|im_end|>`, not to call a tool, so `finish_reason` is `"stop"`.

The reply took **0.588 s**. Here's `completion.choices[0]` in full, from the log:

```json
{
  "finish_reason": "stop",
  "index": 0,
  "logprobs": null,
  "message": {
    "content": "The second line of notes.txt is: **beta**",
    "refusal": null,
    "role": "assistant",
    "annotations": null,
    "audio": null,
    "function_call": null,
    "tool_calls": [],
    "reasoning_content": "The file has three lines:\n1. alpha\n2. beta\n3. gamma\n\nThe second line is \"beta\"."
  }
}
```

and `completion.usage`:

```json
{
  "prompt_tokens": 439,
  "completion_tokens": 41,
  "total_tokens": 480,
  "completion_tokens_details": {"reasoning_tokens": 23, ...}
}
```

Compared with request 1's reply:

- **`finish_reason` is `"stop"`**, not `"tool_calls"`: the model finished on its own.
- **`content` holds the answer**, where request 1's was `""`.
- **`tool_calls` is `[]`.** Another server might send `None` instead. Step 9's test, `if not message.tool_calls`, treats both as "no calls".
- **`prompt_tokens` went from 382 to 439.** The 57 extra tokens are the assistant turn with its `<tool_call>` block and the `<tool_response>` turn from 8b.

Before returning, `_request` appends the second log line: time `2026-11-28T17:18:00.867562`, agent `main`, duration `0.588`, and the request and reply above.

## Step 9. No tool calls, so the loop ends

`turns` becomes 2, `usage` becomes `Usage(821, 92)`, and the reply goes into the history, which now holds its final four messages:

```python
self.messages == [
    {"role": "user", "content": "Read notes.txt and tell me the second line."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "NjEGrSVpJI62A3prAUEKetjto8EcAjJj", "type": "function",
         "function": {"name": "read_file", "arguments": "{\"path\":\"notes.txt\"}"}}]},
    {"role": "tool", "tool_call_id": "NjEGrSVpJI62A3prAUEKetjto8EcAjJj",
     "content": "     1\talpha\n     2\tbeta\n     3\tgamma"},
    {"role": "assistant", "content": "The second line of notes.txt is: **beta**"},
]
```

This time `message.tool_calls` is empty, so `run` returns a `TurnResult`:

```python
# agent/loop.py
@dataclass
class TurnResult:
    final_text: str
    stop_reason: str  # "done" in lesson 1
    turns: int
    usage: Usage
    error: str | None = None
```

```python
TurnResult(final_text="The second line of notes.txt is: **beta**",
           stop_reason="done", turns=2,
           usage=Usage(prompt_tokens=821, completion_tokens=92), error=None)
```

`prompt_tokens` is 382 + 439 = 821: the first request's text was processed twice, once on its own and again inside the second request. That's the price of a server that remembers nothing, and it grows with every turn of a long session. Lesson 8 deals with it.

**Why it's written this way:**

- **The stop condition is "no tool calls", not `finish_reason == "stop"`.** A reply with tool calls always needs its tools run, whatever else it says. Checking the calls is the simplest rule that's always right.
- **`message.content or ""`**, because a final reply's content can be `None` on some servers. `final_text` is always a string.
- **Fields that aren't used yet:** `stop_reason` is always `"done"` and `error` always `None`. Lesson 3 adds `"max_turns"`, `"error"` and `"truncated"`. They exist now so later lessons can fill them in without changing every caller and test.

## Step 10. The answer is printed and the program ends

`_ask` prints `result.final_text`:

```
The second line of notes.txt is: **beta**
```

The `**` is Markdown bold. The model writes Markdown, and `ask` prints the raw text, so you see the asterisks. `_ask` returns 0, `main()` returns it, and `SystemExit(0)` ends the process with exit code 0.

When the process ends, the `Agent` and its history are gone. **Only the log file remains.** Every `ask` starts a fresh conversation. (Lesson 7's `chat` keeps one `Agent` alive between questions.)

**Deliberately naive for now:** `_ask` always returns 0. If the server is down, `create` raises and you get a traceback. Lesson 3 catches it, reports `stop_reason="error"`, and exits with 1.

## Afterwards: reading the log

```
uv run python -m agent log
```

runs `_log`:

```python
# agent/__main__.py
def _log(args) -> int:
    path = Path(args.path) if args.path else latest_log(load_config().log_dir)
    if path is None or not path.is_file():
        print("No log found.")
        return 1
    console = Console()
    for entry in read_log(path):
        console.print(format_entry(entry), markup=False, highlight=False, soft_wrap=True)
    return 0
```

with three helpers from `agent/log.py`:

```python
def read_log(path: Path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def latest_log(log_dir: Path) -> Path | None:
    files = sorted(Path(log_dir).glob("*.jsonl")) if Path(log_dir).is_dir() else []
    return files[-1] if files else None


def format_entry(entry: dict) -> str:
    request, response = entry["request"], entry["response"]
    usage = response.get("usage") or {}
    choice = (response.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    lines = [f"[{entry['agent']}] {entry['ts']}  {entry['duration_s']}s  "
             f"{len(request.get('messages', []))} messages  "
             f"prompt={usage.get('prompt_tokens')} completion={usage.get('completion_tokens')}  "
             f"finish={choice.get('finish_reason')}"]
    if message.get("reasoning_content"):
        lines.append(f"  reasoning: {message['reasoning_content']}")
    if message.get("content"):
        lines.append(f"  content: {message['content']}")
    for tc in message.get("tool_calls") or []:
        fn = tc["function"]
        lines.append(f"  tool call {tc['id']}: {fn['name']}({fn['arguments']})")
    return "\n".join(lines)
```

`latest_log` works because the file names are timestamps: sorted as text, the last one is the newest. For this run it prints:

```
[main] 2026-11-28T17:18:00.279386  0.594s  1 messages  prompt=382 completion=51  finish=tool_calls
  reasoning: The user is asking me to read notes.txt and tell them the second line. Let's read the file.
  tool call NjEGrSVpJI62A3prAUEKetjto8EcAjJj: read_file({"path":"notes.txt"})
[main] 2026-11-28T17:18:00.867562  0.588s  3 messages  prompt=439 completion=41  finish=stop
  reasoning: The file has three lines:
1. alpha
2. beta
3. gamma

The second line is "beta".
  content: The second line of notes.txt is: **beta**
```

Each block is one request. "1 messages" and "3 messages" are how long the history was when that request was sent. The reasoning shows up here, though it was never sent back to the model: the log is the only place it's kept.

**Why `markup=False`:** `rich` treats text in square brackets as formatting. Without it, `[main]`, or a model that writes `[bold]`, would be swallowed instead of printed. Every field is read with `.get`, so a log line from a server that leaves something out still prints.

## If something goes wrong

- **LM Studio's server isn't running:** step 5's `create` raises `openai.APIConnectionError`. Nothing in lesson 1 catches it, so you see a traceback. Lesson 3 turns it into `stop_reason="error"` with a readable message. To fix it: `lms server start`, or the Developer tab in LM Studio.
- **The model asks for a file that doesn't exist:** `read_file` returns the *string* `Error: file not found: <path>` as the tool result. The model reads it and usually says so in its answer.
- **The model asks for only part of the file:** `{"path": "notes.txt", "offset": 2, "limit": 1}` is valid, and the result is just `     2\tbeta`. The 4B model did this in testing.
- **The model sends arguments that aren't valid JSON:** `json.loads` in `dispatch` raises, and the run ends with a traceback. Lesson 3 fixes this.

## What this version deliberately leaves out

The lesson 1 solution is the smallest loop that works. Each gap is left so that a later lesson can fix it on its own:

| Gap in this version | What goes wrong | Fixed in |
|---|---|---|
| Only one tool | the model can't list files, search, or run anything | lesson 2 |
| No cap on tool output | one huge file fills the context window | lesson 2 |
| `dispatch` raises on bad arguments | one malformed call ends the session with a traceback | lesson 3 |
| `while True:` with no limit | a model that keeps calling tools keeps the loop going forever | lesson 3 |
| A server error is a traceback | `ask` crashes instead of reporting the error | lesson 3 |
| No way to change files | the model can read but not fix anything | lesson 4 |
| Paths can leave the project; no permissions | the model can read anything your user account can | lesson 5 |
| No system prompt | the model knows nothing about its job or the project | lesson 6 |
| The history grows without limit | long sessions run out of context | lesson 8 |

## Words used above

| Term | Meaning here |
|---|---|
| **request / reply** | One HTTP call to LM Studio and its answer. One `ask` can make several. |
| **turn** | One request plus its reply. This run had 2. |
| **history** (`self.messages`) | The list of messages so far, sent in full with every request. |
| **tool schema** | The JSON description of a tool (name, description, parameters) sent to the model so it knows the tool exists. |
| **tool call** | The model's request to run a tool: a name, an arguments string and an id. |
| **tool result** | The `role: "tool"` message the harness sends back, with the call's id. |
| **registry** | The `ToolRegistry`: tools by name, their schemas, and `dispatch` to run one. |
| **closure** | A function that remembers variables from where it was defined. `read_file` remembers `ws`. |
| **`**kwargs` / `**`** | In a `def`, `**kwargs` collects any extra keyword arguments into a dict. In a call, `f(**d)` passes each key of the dict `d` as a keyword argument. See step 3d. |
| **chat template** | The model's own recipe for turning messages and tools into one prompt text. A Jinja program stored in the model file; `lms log stream -s model --filter input,output` shows its output. |
| **special token** | A token with a fixed meaning, such as `<\|im_start\|>` (a message starts) or `<\|im_end\|>` (it ends). |
| **generation prompt** | The `<\|im_start\|>assistant` (and `<think>`) at the end of the prompt, so the model's next words are its reply. |
| **token** | The unit models read and write; very roughly ¾ of a word. **Prompt tokens** are what the model read; **completion tokens** are what it wrote, reasoning included. |
| **`finish_reason`** | Why the model stopped: `tool_calls` (wants a tool), `stop` (finished), `length` (ran out of room). |
| **`model_dump()`** | A method on the library's reply object that converts it into plain dicts and lists, so it can be saved as JSON. |
| **JSON Lines** | A file with one JSON object per line, like the request log. |
