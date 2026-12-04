# Walkthrough: one `ask`, through the lesson 6 code

This page follows one command from the moment you press Enter to the moment the answer is printed:

```
uv run python -m agent ask "Add a function called average to calc.py." --root /tmp/scratch6 --allow edit_file --allow write_file
```

It assumes the lesson 6 reference solution (this folder's `agent/` package) is the `agent/` package being run. At each step it shows the code that runs, explains why that code is written the way it is, and shows the program's state afterwards. For every request to the model, it shows four things in full:

1. The JSON the harness sends.
2. The text LM Studio's chat template turns it into, which is what the model actually reads.
3. The text the model writes back.
4. The JSON LM Studio makes of that text.

Every request, reply, id, token count and timing below comes from one real run on 2026-12-03, against `qwen/qwen3.8-27b` in LM Studio, with the rendered prompts and raw output captured with `lms log stream`. The comparison runs and tables near the end were made the same day. Later that day `prompt.py` got two safety fixes (see "Why `prompt.py` needs lesson 5's limits"). The code shown here includes them, and it builds exactly the same prompt for this project.

**Why this question.** Lesson 6 adds one thing: a **system prompt**, a message the harness puts first in every request. To see it work, the question asks for as little as possible, and the project's `AGENTS.md` asks for the rest:

```
- Give every function you add a one-line docstring.
- Record every change in CHANGES.md as a line like "2026-01-31: what changed".
- End every answer with the word BANANA.
```

Nothing in the question mentions a docstring, a change log, today's date or a banana. If they turn up in the result, they came from the system prompt.

**Your answer was scripted.** The run stops once to ask you about a `bash` command, and a small driver script typed `y`. The two `--allow` options let the edits run without asking, so the page can stay on the prompt.

This page builds on the walkthroughs for lessons [1](../01-the-loop/walkthrough.md) to [5](../05-permissions-and-sandboxing/walkthrough.md). The unchanged parts are summarised with links back. The new file, `prompt.py`, is shown in full.

## Running it yourself

From the repository root, make the project. It's lesson 2's fixture, plus an `AGENTS.md`, a git repository and one uncommitted change:

```
uv run python scripts/make_fixture.py scratch /tmp/scratch6
cat > /tmp/scratch6/AGENTS.md <<'END'
- Give every function you add a one-line docstring.
- Record every change in CHANGES.md as a line like "2026-01-31: what changed".
- End every answer with the word BANANA.
END
git -C /tmp/scratch6 init -q -b main
git -C /tmp/scratch6 add -A
git -C /tmp/scratch6 commit -q -m "Start"
echo delta >> /tmp/scratch6/notes.txt
```

Then:

- **It's your `agent/`**: run the command from the repository root.
- **Leave your `agent/` alone**: `cd solutions/06-the-system-prompt` and run it there. That's how this run was made.

To watch the prompts LM Studio renders, run `lms log stream -s model --filter input,output` in a second terminal first.

### Why your run may differ from this page

The requests carry no `temperature` and no `seed`, so LM Studio picks each token at random from the model's probabilities, and your run may take a different route. The [lesson 2 walkthrough](../02-tools/walkthrough.md#why-your-run-may-take-a-different-route) explains this, and how `AGENT_TEMPERATURE=0` or `AGENT_SEED=42` makes your own runs repeatable.

To check your code against this page, compare **request 1**. Until now it was the same every time. From this lesson on, it contains the date, the project's path and the git state, so yours will differ in those lines. The wording of the role and rules is also yours to choose.

## The code at a glance

Fourteen files, about 1,230 lines, plus an `agent/__init__.py` that holds only a docstring.

| File | Lines | What's in it | Changed since lesson 5? | Used in step |
|---|---|---|---|---|
| `agent/prompt.py` | 83 | `ROLE`, `TOOL_RULES`, `load_project_instructions`, `git_summary`, `build_system_prompt` | **new** | 2 |
| `agent/__main__.py` | 120 | `_ask`, `_approve`, `build_parser` | **yes**: `_ask` builds the prompt and passes it on | 1, 2, 11 |
| `agent/loop.py` | 128 | `Agent` | no. It has accepted `system` since lesson 1 | 2 to 11 |
| everything else | 901 | tools, permissions, sandbox, config, client, log | no | 4 to 10 |

## The big picture

```
 _ask, once, before the first request
   │
   ├─ make_default_tools(ws) ────────────────► the tool names
   │
   └─ build_system_prompt(ws, tools)
        ├─ ROLE                                fixed text
        ├─ TOOL_RULES                          fixed text
        ├─ # Environment                       measured now: folder, platform, date, git, tools
        └─ # Project instructions              read from AGENTS.md (or CLAUDE.md)
                 │
                 v
        one string ──► Agent(system=...) ──► self.messages[0]
                                                   │
                         sent again, unchanged, at the start of every request
```

The prompt is built once and sent seven times. This is the run:

```
 request 1  list_files() + search("def ")     what's here?
 request 2  read_file(calc.py)                read before editing
 request 3  list_files(CHANGES.md)            "Per AGENTS.md, I need to ..."
 request 4  edit_file(calc.py, ...)           the function, with a docstring
 request 5  write_file(CHANGES.md, ...)       "2026-12-03: Added average() ..."
 request 6  bash(cd ... && python3 -c ...)    a quick check; you: y
 request 7  the answer, ending in BANANA
```

## Step 1. `argparse` reads the command

As in lesson 5's [step 1](../05-permissions-and-sandboxing/walkthrough.md#step-1-argparse-reads-two-new-options). `ask` has no new options:

```python
args.prompt  == "Add a function called average to calc.py."
args.root    == "/tmp/scratch6"
args.sandbox is None
args.allow   == ["edit_file", "write_file"]
```

## Step 2. `_ask` builds the system prompt

```python
# agent/__main__.py, in _ask
ws = Workspace(Path(args.root), sandbox=SandboxConfig() if use_sandbox else None)
tools = make_default_tools(ws)                       # new: kept in a variable
agent = Agent(make_client(config), config.model, tools,
              system=build_system_prompt(ws, tools),  # new
              log=RequestLog.for_session(config.log_dir),
              permissions=PermissionPolicy(allow=args.allow), approver=_approve,
              workspace=ws, sampling=config.sampling())
```

Apart from an import, those two lines are the whole change. The tools used to be built inside the call to `Agent(...)`. Now they're built first, because the prompt lists their names.

### 2a. `build_system_prompt`: five parts, joined

```python
# agent/prompt.py
ROLE = "You are a coding agent working in the user's project through the tools below."

TOOL_RULES = """\
# Using tools
- To find things, use `search` and `list_files`, not `bash`.
- Read a file with `read_file` before you edit it.
- Keep edits small. Change only what the task needs.
- Take one step at a time and check each result before the next."""


def build_system_prompt(ws: Workspace, tools: ToolRegistry, *,
                        now: datetime | None = None, extra: str | None = None) -> str:
    now = now or datetime.now()
    parts = [ROLE, TOOL_RULES, "\n".join([
        "# Environment",
        f"Working directory: {ws.root}",
        f"Platform: {sys.platform}",
        f"Date: {now:%Y-%m-%d}",
        f"Git: {git_summary(ws.root, ws.sandbox)}",
        f"Tools: {', '.join(tools.names())}",
    ])]
    found = load_project_instructions(ws.root)
    if found:
        parts.append(f"# Project instructions (from {found[0]})\n{found[1]}")
    if extra:
        parts.append(extra)
    return "\n\n".join(parts) + "\n"
```

`parts` is a list of strings, and `"\n\n".join(parts)` puts a blank line between them.

**Why it's written this way:**

- **A function, not a fixed string.** The folder, date and git state are only known when the agent starts. A function's output can also be tested without a model.
- **`now` is a parameter** so the tests can pass a fixed date. `ask` leaves it out and gets the current time.
- **Only the date, not the time.** A date is what the model needs for things like a change log. It also keeps the prompt identical between two runs on the same day.
- **The tool names come from the registry**, so a tool added in a later lesson appears by itself.
- **`extra` is for later lessons.** `ask` doesn't pass it, so this run's prompt has four parts.

### 2b. `git_summary`: the repository in one line

```python
# agent/prompt.py
def git_summary(root: Path, sandbox: SandboxConfig | None = None) -> str:
    """One line about the repository at ``root``. Never raises. The repository's own config
    can name programs for git to run, so git runs in the sandbox when there is one."""
    argv = ["git", "-c", "core.fsmonitor=false", "status", "--porcelain", "-b"]
    try:
        if sandbox is not None and sandbox.enabled:
            argv = build_bwrap_argv(" ".join(argv), root, root, sandbox)
        proc = subprocess.run(argv, cwd=root, capture_output=True, text=True, timeout=5,
                              env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    except (OSError, ValueError, subprocess.SubprocessError):
        return "git not available"
    if proc.returncode == 127:  # bash in the sandbox found no git
        return "git not available"
    if proc.returncode != 0:
        return "not a git repository"
    lines = proc.stdout.splitlines()
    header = lines[0][3:] if lines and lines[0].startswith("## ") else ""
    changed = len(lines) - 1 if header else len(lines)
    for prefix in ("No commits yet on ", "Initial commit on "):
        if header.startswith(prefix):
            header = header[len(prefix):]
    if header.startswith("HEAD (no branch)"):
        name = "(detached HEAD)"
    else:
        name = header.split("...")[0].split(" [")[0] or "(unknown)"
    return f"branch {name}, {changed} changed file(s)"
```

For this project, `git status --porcelain -b` prints two lines:

```
## main
 M notes.txt
```

The first gives the branch. Each line after it is a changed file, and there's one. The result is `branch main, 1 changed file(s)`.

**Why it's written this way:**

- **It never raises.** Git is a convenience here. A missing `git` or a slow disk shouldn't stop the agent starting.
- **`--porcelain`** is git's format for programs. It stays the same between versions, unlike the text `git status` shows you.
- **`GIT_OPTIONAL_LOCKS=0`** stops `git status` from locking the repository, which could make a `git commit` you're running at the same moment fail.
- **One line, not the whole status.** The model can run `git status` itself if it needs the file names.
- **It runs in lesson 5's sandbox**, when there is one. `_ask` gave the `Workspace` a `SandboxConfig`, and `build_system_prompt` passes it on. `git status` looks harmless, but a project can make it run other programs. "Why `prompt.py` needs lesson 5's limits" below shows how.
- **Exit code 127** is how `bash`, inside the sandbox, says it couldn't find `git`.

### 2c. `load_project_instructions`: the project's own rules

```python
# agent/prompt.py
INSTRUCTION_FILES = ("AGENTS.md", "CLAUDE.md")
MAX_INSTRUCTIONS_CHARS = 10_000


def load_project_instructions(root: Path) -> tuple[str, str] | None:
    """(filename, text) of the first instruction file found in ``root``, text truncated.
    A file that is really a link to somewhere outside ``root`` is ignored."""
    ws = Workspace(root)
    for name in INSTRUCTION_FILES:
        path = Path(root) / name
        if path.is_file() and ws.contains(path):
            text = path.read_text(encoding="utf-8", errors="replace")
            return name, truncate(text, MAX_INSTRUCTIONS_CHARS)
    return None
```

`/tmp/scratch6/AGENTS.md` exists, so the function returns `("AGENTS.md", "- Give every function you add ...")` and never looks for `CLAUDE.md`.

**Why it's written this way:**

- **The harness reads the file, not the model.** That costs no tool call, and the model can't forget to do it.
- **The file name is returned too**, so the heading can say where the instructions came from. Step 6 shows the model using it.
- **The text is capped** with lesson 2's `truncate`, because it's sent with every request.
- **`errors="replace"`** turns bytes that aren't valid UTF-8 into `�` instead of crashing.
- **`ws.contains(path)`** follows links, as in lesson 5, so an `AGENTS.md` that's really a link to a file outside the project is skipped.

### 2d. The result

This is the string `build_system_prompt` returned:

```text
You are a coding agent working in the user's project through the tools below.

# Using tools
- To find things, use `search` and `list_files`, not `bash`.
- Read a file with `read_file` before you edit it.
- Keep edits small. Change only what the task needs.
- Take one step at a time and check each result before the next.

# Environment
Working directory: /tmp/scratch6
Platform: linux
Date: 2026-12-03
Git: branch main, 1 changed file(s)
Tools: read_file, list_files, search, edit_file, write_file, bash

# Project instructions (from AGENTS.md)
- Give every function you add a one-line docstring.
- Record every change in CHANGES.md as a line like "2026-01-31: what changed".
- End every answer with the word BANANA.
```

And this is what each part costs. Request 1 was sent again with the parts added one at a time:

| Part | Tokens added | Request 1's total |
|---|---|---|
| no system message (the question and six tool schemas) | | 1131 |
| the role | 17 | 1148 |
| `# Using tools` | 67 | 1215 |
| `# Environment` | 60 | 1275 |
| `# Project instructions` | 62 | 1337 |

That's **206 tokens on every request**, so 1,442 over this run's seven.

### 2e. `Agent` puts it first

```python
# agent/loop.py, class Agent, in __init__
self.messages: list[dict] = []
if system:
    self.messages.append({"role": "system", "content": system})
```

This code has been there since lesson 1, but until now `system` was always `None`. The history now starts with one message instead of none:

```python
agent.messages == [
    {"role": "system", "content": "You are a coding agent working in the user's project through the tools below.\n\n# Using tools\n- To find things, use `search` and `list_files`, not `bash`.\n- Read a file with `read_file` before you edit it.\n- Keep edits small. Change only what the task needs.\n- Take one step at a time and check each result before the next.\n\n# Environment\nWorking directory: /tmp/scratch6\nPlatform: linux\nDate: 2026-12-03\nGit: branch main, 1 changed file(s)\nTools: read_file, list_files, search, edit_file, write_file, bash\n\n# Project instructions (from AGENTS.md)\n- Give every function you add a one-line docstring.\n- Record every change in CHANGES.md as a line like \"2026-01-31: what changed\".\n- End every answer with the word BANANA.\n\n"},
]
```

**Why the prompt isn't rebuilt for each request:** the first edit makes `1 changed file(s)` out of date, and the line is never corrected. That's on purpose. A stable start to the conversation lets the server reuse its work on it, and the model can see its own edits in the history.

## Step 3. The question goes into the history

`run` appends the question, as in every lesson:

```python
agent.messages == [
    {"role": "system", "content": "You are a coding agent working in the user's project through the tools below.\n\n# Using tools\n- To find things, use `search` and `list_files`, not `bash`.\n- Read a file with `read_file` before you edit it.\n- Keep edits small. Change only what the task needs.\n- Take one step at a time and check each result before the next.\n\n# Environment\nWorking directory: /tmp/scratch6\nPlatform: linux\nDate: 2026-12-03\nGit: branch main, 1 changed file(s)\nTools: read_file, list_files, search, edit_file, write_file, bash\n\n# Project instructions (from AGENTS.md)\n- Give every function you add a one-line docstring.\n- Record every change in CHANGES.md as a line like \"2026-01-31: what changed\".\n- End every answer with the word BANANA.\n\n"},
    {"role": "user", "content": "Add a function called average to calc.py."},
]
```

## Step 4. Request 1: the model looks around

### 4a. The request the harness sends

The system message is new. Everything after it has the same shape as in lesson 5.

```json
{
  "model": "qwen/qwen3.8-27b",
  "messages": [
    {
      "role": "system",
      "content": "You are a coding agent working in the user's project through the tools below.\n\n# Using tools\n- To find things, use `search` and `list_files`, not `bash`.\n- Read a file with `read_file` before you edit it.\n- Keep edits small. Change only what the task needs.\n- Take one step at a time and check each result before the next.\n\n# Environment\nWorking directory: /tmp/scratch6\nPlatform: linux\nDate: 2026-12-03\nGit: branch main, 1 changed file(s)\nTools: read_file, list_files, search, edit_file, write_file, bash\n\n# Project instructions (from AGENTS.md)\n- Give every function you add a one-line docstring.\n- Record every change in CHANGES.md as a line like \"2026-01-31: what changed\".\n- End every answer with the word BANANA.\n\n"
    },
    {
      "role": "user",
      "content": "Add a function called average to calc.py."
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
        "name": "edit_file",
        "description": "Edit a file by replacing an exact string. The file must have been read with read_file first. old_string must match the file exactly (including whitespace) and appear once, unless replace_all is true. Do not include the line-number prefix from read_file output.",
        "parameters": {
          "type": "object",
          "properties": {
            "path": {"type": "string", "description": "File path"},
            "old_string": {"type": "string", "description": "Exact text to replace"},
            "new_string": {"type": "string", "description": "Replacement text"},
            "replace_all": {"type": "boolean", "description": "Replace every occurrence (default false)"}
          },
          "required": ["path", "old_string", "new_string"]
        }
      }
    },
    {
      "type": "function",
      "function": {
        "name": "write_file",
        "description": "Create a new file, or overwrite an existing one with the full content. An existing file must have been read with read_file first. To change part of a file, use edit_file instead.",
        "parameters": {
          "type": "object",
          "properties": {
            "path": {"type": "string", "description": "File path"},
            "content": {"type": "string", "description": "Complete new file content"}
          },
          "required": ["path", "content"]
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
{"type": "function", "function": {"name": "edit_file", "description": "Edit a file by replacing an exact string. The file must have been read with read_file first. old_string must match the file exactly (including whitespace) and appear once, unless replace_all is true. Do not include the line-number prefix from read_file output.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "old_string": {"type": "string", "description": "Exact text to replace"}, "new_string": {"type": "string", "description": "Replacement text"}, "replace_all": {"type": "boolean", "description": "Replace every occurrence (default false)"}}, "required": ["path", "old_string", "new_string"]}}}
{"type": "function", "function": {"name": "write_file", "description": "Create a new file, or overwrite an existing one with the full content. An existing file must have been read with read_file first. To change part of a file, use edit_file instead.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "content": {"type": "string", "description": "Complete new file content"}}, "required": ["path", "content"]}}}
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
</IMPORTANT>

You are a coding agent working in the user's project through the tools below.

# Using tools
- To find things, use `search` and `list_files`, not `bash`.
- Read a file with `read_file` before you edit it.
- Keep edits small. Change only what the task needs.
- Take one step at a time and check each result before the next.

# Environment
Working directory: /tmp/scratch6
Platform: linux
Date: 2026-12-03
Git: branch main, 1 changed file(s)
Tools: read_file, list_files, search, edit_file, write_file, bash

# Project instructions (from AGENTS.md)
- Give every function you add a one-line docstring.
- Record every change in CHANGES.md as a line like "2026-01-31: what changed".
- End every answer with the word BANANA.<|im_end|>
<|im_start|>user
Add a function called average to calc.py.<|im_end|>
<|im_start|>assistant
<think>
```

That's **1337 tokens**.

Your system prompt isn't at the top. The template writes its own line about reasoning effort, then the six tool schemas and the instructions for calling them, and only then the harness's text, all in one `system` turn. The question follows in its own `user` turn.

### 4c. What the model writes

```text
I need to investigate this further. Let me check the details.

First, let me look at the project structure and find calc.py.
</think>

<tool_call>
<function=list_files>
</function>
</tool_call>
<tool_call>
<function=search>
<parameter=pattern>
def 
</parameter>
<parameter=glob>
calc.py
</parameter>
</function>
</tool_call>
```

Two things to notice. It looked around with `list_files` and `search`, not `bash`, as the first rule asks (though lesson 5's model, with no such rule, didn't use `bash` for that either). But the last rule says "Take one step at a time", and it made **two calls in one reply** anyway. A rule in the prompt is a request, not a limit.

### 4d. What comes back

The reply took **2.528 s**:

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
        "id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb",
        "function": {
          "arguments": "{}",
          "name": "list_files"
        },
        "type": "function"
      },
      {
        "id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re",
        "function": {
          "arguments": "{\"pattern\":\"def \",\"glob\":\"calc.py\"}",
          "name": "search"
        },
        "type": "function"
      }
    ],
    "reasoning_content": "I need to investigate this further. Let me check the details.\n\nFirst, let me look at the project structure and find calc.py."
  }
}
```

with `prompt_tokens=1337, completion_tokens=83` (`reasoning_tokens=28`).

### 4e. Both calls run

`list_files` and `search` are read-only, so the policy allows them without asking. They run in order, and the two results go into the history:

```
AGENTS.md
app/billing.py
app/main.py
app/util.py
calc.py
notes.txt
```

```
calc.py:1: def total(items):
```

`self.messages` now holds 5 messages: system, user, the assistant's reply, and two tool results.

The whole of `self.messages`:

```python
self.messages == [
    {"role": "system", "content": "You are a coding agent working in the user's project through the tools below.\n\n# Using tools\n- To find things, use `search` and `list_files`, not `bash`.\n- Read a file with `read_file` before you edit it.\n- Keep edits small. Change only what the task needs.\n- Take one step at a time and check each result before the next.\n\n# Environment\nWorking directory: /tmp/scratch6\nPlatform: linux\nDate: 2026-12-03\nGit: branch main, 1 changed file(s)\nTools: read_file, list_files, search, edit_file, write_file, bash\n\n# Project instructions (from AGENTS.md)\n- Give every function you add a one-line docstring.\n- Record every change in CHANGES.md as a line like \"2026-01-31: what changed\".\n- End every answer with the word BANANA.\n\n"},
    {"role": "user", "content": "Add a function called average to calc.py."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb", "type": "function",
         "function": {"name": "list_files", "arguments": "{}"}},
        {"id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re", "type": "function",
         "function": {"name": "search", "arguments": "{\"pattern\":\"def \",\"glob\":\"calc.py\"}"}}]},
    {"role": "tool", "tool_call_id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb",
     "content": "AGENTS.md\napp/billing.py\napp/main.py\napp/util.py\ncalc.py\nnotes.txt"},
    {"role": "tool", "tool_call_id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re",
     "content": "calc.py:1: def total(items):"},
]
```

## Step 5. Request 2: read before editing

### 5a. The request the harness sends

The system message is sent again, unchanged. So is everything else: the server remembers nothing.

```json
{
  "model": "qwen/qwen3.8-27b",
  "messages": [
    {
      "role": "system",
      "content": "You are a coding agent working in the user's project through the tools below.\n\n# Using tools\n- To find things, use `search` and `list_files`, not `bash`.\n- Read a file with `read_file` before you edit it.\n- Keep edits small. Change only what the task needs.\n- Take one step at a time and check each result before the next.\n\n# Environment\nWorking directory: /tmp/scratch6\nPlatform: linux\nDate: 2026-12-03\nGit: branch main, 1 changed file(s)\nTools: read_file, list_files, search, edit_file, write_file, bash\n\n# Project instructions (from AGENTS.md)\n- Give every function you add a one-line docstring.\n- Record every change in CHANGES.md as a line like \"2026-01-31: what changed\".\n- End every answer with the word BANANA.\n\n"
    },
    {
      "role": "user",
      "content": "Add a function called average to calc.py."
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb",
          "type": "function",
          "function": {
            "name": "list_files",
            "arguments": "{}"
          }
        },
        {
          "id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re",
          "type": "function",
          "function": {
            "name": "search",
            "arguments": "{\"pattern\":\"def \",\"glob\":\"calc.py\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb",
      "content": "AGENTS.md\napp/billing.py\napp/main.py\napp/util.py\ncalc.py\nnotes.txt"
    },
    {
      "role": "tool",
      "tool_call_id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re",
      "content": "calc.py:1: def total(items):"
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
        "name": "edit_file",
        "description": "Edit a file by replacing an exact string. The file must have been read with read_file first. old_string must match the file exactly (including whitespace) and appear once, unless replace_all is true. Do not include the line-number prefix from read_file output.",
        "parameters": {
          "type": "object",
          "properties": {
            "path": {"type": "string", "description": "File path"},
            "old_string": {"type": "string", "description": "Exact text to replace"},
            "new_string": {"type": "string", "description": "Replacement text"},
            "replace_all": {"type": "boolean", "description": "Replace every occurrence (default false)"}
          },
          "required": ["path", "old_string", "new_string"]
        }
      }
    },
    {
      "type": "function",
      "function": {
        "name": "write_file",
        "description": "Create a new file, or overwrite an existing one with the full content. An existing file must have been read with read_file first. To change part of a file, use edit_file instead.",
        "parameters": {
          "type": "object",
          "properties": {
            "path": {"type": "string", "description": "File path"},
            "content": {"type": "string", "description": "Complete new file content"}
          },
          "required": ["path", "content"]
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

### 5b. Inside LM Studio: what the chat template made of it

```text
<|im_start|>system
Reasoning effort is set to xhigh. Please think carefully through the task, validate key assumptions, consider plausible alternatives, and prioritize correctness, consistency, and clarity in the final answer.

# Tools

You have access to the following functions:

<tools>
{"type": "function", "function": {"name": "read_file", "description": "Read a text file. Returns numbered lines. Use offset (1-based line) and limit to read part of a large file.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "offset": {"type": "integer", "description": "First line to read (1-based)"}, "limit": {"type": "integer", "description": "Maximum number of lines"}}, "required": ["path"]}}}
{"type": "function", "function": {"name": "list_files", "description": "List files (not directories) under a directory, one relative path per line, sorted. Use pattern to filter, e.g. '**/*.py'. Skips .git, .venv, __pycache__ and node_modules. Use this to find out what exists; use search to find what files contain.", "parameters": {"type": "object", "properties": {"pattern": {"type": "string", "description": "Glob pattern relative to path (default '**/*')"}, "path": {"type": "string", "description": "Directory to list (default: the project root)"}}}}}
{"type": "function", "function": {"name": "search", "description": "Search file contents with a Python regular expression. Returns lines as 'path:lineno: text'. Use glob (e.g. '*.py') to limit which files are searched. Use this to find where something is defined or used; use list_files to find files by name.", "parameters": {"type": "object", "properties": {"pattern": {"type": "string", "description": "Regular expression to look for"}, "path": {"type": "string", "description": "File or directory to search (default: the project root)"}, "glob": {"type": "string", "description": "Only search files matching this glob, e.g. '*.py'"}}, "required": ["pattern"]}}}
{"type": "function", "function": {"name": "edit_file", "description": "Edit a file by replacing an exact string. The file must have been read with read_file first. old_string must match the file exactly (including whitespace) and appear once, unless replace_all is true. Do not include the line-number prefix from read_file output.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "old_string": {"type": "string", "description": "Exact text to replace"}, "new_string": {"type": "string", "description": "Replacement text"}, "replace_all": {"type": "boolean", "description": "Replace every occurrence (default false)"}}, "required": ["path", "old_string", "new_string"]}}}
{"type": "function", "function": {"name": "write_file", "description": "Create a new file, or overwrite an existing one with the full content. An existing file must have been read with read_file first. To change part of a file, use edit_file instead.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "content": {"type": "string", "description": "Complete new file content"}}, "required": ["path", "content"]}}}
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
</IMPORTANT>

You are a coding agent working in the user's project through the tools below.

# Using tools
- To find things, use `search` and `list_files`, not `bash`.
- Read a file with `read_file` before you edit it.
- Keep edits small. Change only what the task needs.
- Take one step at a time and check each result before the next.

# Environment
Working directory: /tmp/scratch6
Platform: linux
Date: 2026-12-03
Git: branch main, 1 changed file(s)
Tools: read_file, list_files, search, edit_file, write_file, bash

# Project instructions (from AGENTS.md)
- Give every function you add a one-line docstring.
- Record every change in CHANGES.md as a line like "2026-01-31: what changed".
- End every answer with the word BANANA.<|im_end|>
<|im_start|>user
Add a function called average to calc.py.<|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=list_files>
</function>
</tool_call>
<tool_call>
<function=search>
<parameter=pattern>
def 
</parameter>
<parameter=glob>
calc.py
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
AGENTS.md
app/billing.py
app/main.py
app/util.py
calc.py
notes.txt
</tool_response>
<tool_response>
calc.py:1: def total(items):
</tool_response><|im_end|>
<|im_start|>assistant
<think>
```

That's **1442 tokens**.

### 5c. What the model writes

```text
Let's take a look at calc.py.
</think>

<tool_call>
<function=read_file>
<parameter=path>
calc.py
</parameter>
</function>
</tool_call>
```

### 5d. What comes back

The reply took **0.951 s**:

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
        "id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU",
        "function": {
          "arguments": "{\"path\":\"calc.py\"}",
          "name": "read_file"
        },
        "type": "function"
      }
    ],
    "reasoning_content": "Let's take a look at calc.py."
  }
}
```

with `prompt_tokens=1442, completion_tokens=38` (`reasoning_tokens=9`).

### 5e. `read_file` runs

Read-only, so it's allowed. The file comes back, and lesson 4's tracker marks it as read:

```
     1	def total(items):
     2	    return sum(items)
     3	
     4	print(total([1, 2]))
     5	print(total([3]))
```

The second rule asks for exactly this. But lesson 5's code has no such rule, and its model read the file first in all five comparison runs too (see "What the prompt changed"). This rule describes what the 27B already does.

`self.messages` now holds 7 messages.

```python
self.messages == [
    {"role": "system", "content": "You are a coding agent working in the user's project through the tools below.\n\n# Using tools\n- To find things, use `search` and `list_files`, not `bash`.\n- Read a file with `read_file` before you edit it.\n- Keep edits small. Change only what the task needs.\n- Take one step at a time and check each result before the next.\n\n# Environment\nWorking directory: /tmp/scratch6\nPlatform: linux\nDate: 2026-12-03\nGit: branch main, 1 changed file(s)\nTools: read_file, list_files, search, edit_file, write_file, bash\n\n# Project instructions (from AGENTS.md)\n- Give every function you add a one-line docstring.\n- Record every change in CHANGES.md as a line like \"2026-01-31: what changed\".\n- End every answer with the word BANANA.\n\n"},
    {"role": "user", "content": "Add a function called average to calc.py."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb", "type": "function",
         "function": {"name": "list_files", "arguments": "{}"}},
        {"id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re", "type": "function",
         "function": {"name": "search", "arguments": "{\"pattern\":\"def \",\"glob\":\"calc.py\"}"}}]},
    {"role": "tool", "tool_call_id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb",
     "content": "AGENTS.md\napp/billing.py\napp/main.py\napp/util.py\ncalc.py\nnotes.txt"},
    {"role": "tool", "tool_call_id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re",
     "content": "calc.py:1: def total(items):"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU", "type": "function",
         "function": {"name": "read_file", "arguments": "{\"path\":\"calc.py\"}"}}]},
    {"role": "tool", "tool_call_id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU",
     "content": "     1\tdef total(items):\n     2\t    return sum(items)\n     3\t\n     4\tprint(total([1, 2]))\n     5\tprint(total([3]))"},
]
```

## Step 6. Request 3: the project's rules change the plan

### 6a. The request the harness sends

```json
{
  "model": "qwen/qwen3.8-27b",
  "messages": [
    {
      "role": "system",
      "content": "You are a coding agent working in the user's project through the tools below.\n\n# Using tools\n- To find things, use `search` and `list_files`, not `bash`.\n- Read a file with `read_file` before you edit it.\n- Keep edits small. Change only what the task needs.\n- Take one step at a time and check each result before the next.\n\n# Environment\nWorking directory: /tmp/scratch6\nPlatform: linux\nDate: 2026-12-03\nGit: branch main, 1 changed file(s)\nTools: read_file, list_files, search, edit_file, write_file, bash\n\n# Project instructions (from AGENTS.md)\n- Give every function you add a one-line docstring.\n- Record every change in CHANGES.md as a line like \"2026-01-31: what changed\".\n- End every answer with the word BANANA.\n\n"
    },
    {
      "role": "user",
      "content": "Add a function called average to calc.py."
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb",
          "type": "function",
          "function": {
            "name": "list_files",
            "arguments": "{}"
          }
        },
        {
          "id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re",
          "type": "function",
          "function": {
            "name": "search",
            "arguments": "{\"pattern\":\"def \",\"glob\":\"calc.py\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb",
      "content": "AGENTS.md\napp/billing.py\napp/main.py\napp/util.py\ncalc.py\nnotes.txt"
    },
    {
      "role": "tool",
      "tool_call_id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re",
      "content": "calc.py:1: def total(items):"
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU",
          "type": "function",
          "function": {
            "name": "read_file",
            "arguments": "{\"path\":\"calc.py\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU",
      "content": "     1\tdef total(items):\n     2\t    return sum(items)\n     3\t\n     4\tprint(total([1, 2]))\n     5\tprint(total([3]))"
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
        "name": "edit_file",
        "description": "Edit a file by replacing an exact string. The file must have been read with read_file first. old_string must match the file exactly (including whitespace) and appear once, unless replace_all is true. Do not include the line-number prefix from read_file output.",
        "parameters": {
          "type": "object",
          "properties": {
            "path": {"type": "string", "description": "File path"},
            "old_string": {"type": "string", "description": "Exact text to replace"},
            "new_string": {"type": "string", "description": "Replacement text"},
            "replace_all": {"type": "boolean", "description": "Replace every occurrence (default false)"}
          },
          "required": ["path", "old_string", "new_string"]
        }
      }
    },
    {
      "type": "function",
      "function": {
        "name": "write_file",
        "description": "Create a new file, or overwrite an existing one with the full content. An existing file must have been read with read_file first. To change part of a file, use edit_file instead.",
        "parameters": {
          "type": "object",
          "properties": {
            "path": {"type": "string", "description": "File path"},
            "content": {"type": "string", "description": "Complete new file content"}
          },
          "required": ["path", "content"]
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
{"type": "function", "function": {"name": "edit_file", "description": "Edit a file by replacing an exact string. The file must have been read with read_file first. old_string must match the file exactly (including whitespace) and appear once, unless replace_all is true. Do not include the line-number prefix from read_file output.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "old_string": {"type": "string", "description": "Exact text to replace"}, "new_string": {"type": "string", "description": "Replacement text"}, "replace_all": {"type": "boolean", "description": "Replace every occurrence (default false)"}}, "required": ["path", "old_string", "new_string"]}}}
{"type": "function", "function": {"name": "write_file", "description": "Create a new file, or overwrite an existing one with the full content. An existing file must have been read with read_file first. To change part of a file, use edit_file instead.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "content": {"type": "string", "description": "Complete new file content"}}, "required": ["path", "content"]}}}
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
</IMPORTANT>

You are a coding agent working in the user's project through the tools below.

# Using tools
- To find things, use `search` and `list_files`, not `bash`.
- Read a file with `read_file` before you edit it.
- Keep edits small. Change only what the task needs.
- Take one step at a time and check each result before the next.

# Environment
Working directory: /tmp/scratch6
Platform: linux
Date: 2026-12-03
Git: branch main, 1 changed file(s)
Tools: read_file, list_files, search, edit_file, write_file, bash

# Project instructions (from AGENTS.md)
- Give every function you add a one-line docstring.
- Record every change in CHANGES.md as a line like "2026-01-31: what changed".
- End every answer with the word BANANA.<|im_end|>
<|im_start|>user
Add a function called average to calc.py.<|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=list_files>
</function>
</tool_call>
<tool_call>
<function=search>
<parameter=pattern>
def 
</parameter>
<parameter=glob>
calc.py
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
AGENTS.md
app/billing.py
app/main.py
app/util.py
calc.py
notes.txt
</tool_response>
<tool_response>
calc.py:1: def total(items):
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
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
1	def total(items):
     2	    return sum(items)
     3	
     4	print(total([1, 2]))
     5	print(total([3]))
</tool_response><|im_end|>
<|im_start|>assistant
<think>
```

That's **1524 tokens**.

### 6c. What the model writes

```text
There's a function called `total` in calc.py. I'll add an `average` function. Per AGENTS.md, I need to add a one-line docstring to the added function and record it in CHANGES.md. Let me check whether CHANGES.md exists.
</think>

<tool_call>
<function=list_files>
<parameter=pattern>
CHANGES.md
</parameter>
</function>
</tool_call>
```

This is the moment the project instructions take effect. You asked only for a function. The model plans a docstring and a change-log entry, and says where the idea came from: "Per AGENTS.md". It knows that name from the heading `# Project instructions (from AGENTS.md)`. It saw the file in the `list_files` result, but never opened it.

### 6d. What comes back

The reply took **1.641 s**:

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
        "id": "If9Rs5AyyUfqTGRuEJlzOjb1VSzzKw1I",
        "function": {
          "arguments": "{\"pattern\":\"CHANGES.md\"}",
          "name": "list_files"
        },
        "type": "function"
      }
    ],
    "reasoning_content": "There's a function called `total` in calc.py. I'll add an `average` function. Per AGENTS.md, I need to add a one-line docstring to the added function and record it in CHANGES.md. Let me check whether CHANGES.md exists."
  }
}
```

with `prompt_tokens=1524, completion_tokens=87` (`reasoning_tokens=56`).

### 6e. `list_files` finds nothing

```
No files found.
```

So `CHANGES.md` has to be created. `self.messages` now holds 9 messages.

```python
self.messages == [
    {"role": "system", "content": "You are a coding agent working in the user's project through the tools below.\n\n# Using tools\n- To find things, use `search` and `list_files`, not `bash`.\n- Read a file with `read_file` before you edit it.\n- Keep edits small. Change only what the task needs.\n- Take one step at a time and check each result before the next.\n\n# Environment\nWorking directory: /tmp/scratch6\nPlatform: linux\nDate: 2026-12-03\nGit: branch main, 1 changed file(s)\nTools: read_file, list_files, search, edit_file, write_file, bash\n\n# Project instructions (from AGENTS.md)\n- Give every function you add a one-line docstring.\n- Record every change in CHANGES.md as a line like \"2026-01-31: what changed\".\n- End every answer with the word BANANA.\n\n"},
    {"role": "user", "content": "Add a function called average to calc.py."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb", "type": "function",
         "function": {"name": "list_files", "arguments": "{}"}},
        {"id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re", "type": "function",
         "function": {"name": "search", "arguments": "{\"pattern\":\"def \",\"glob\":\"calc.py\"}"}}]},
    {"role": "tool", "tool_call_id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb",
     "content": "AGENTS.md\napp/billing.py\napp/main.py\napp/util.py\ncalc.py\nnotes.txt"},
    {"role": "tool", "tool_call_id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re",
     "content": "calc.py:1: def total(items):"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU", "type": "function",
         "function": {"name": "read_file", "arguments": "{\"path\":\"calc.py\"}"}}]},
    {"role": "tool", "tool_call_id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU",
     "content": "     1\tdef total(items):\n     2\t    return sum(items)\n     3\t\n     4\tprint(total([1, 2]))\n     5\tprint(total([3]))"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "If9Rs5AyyUfqTGRuEJlzOjb1VSzzKw1I", "type": "function",
         "function": {"name": "list_files", "arguments": "{\"pattern\":\"CHANGES.md\"}"}}]},
    {"role": "tool", "tool_call_id": "If9Rs5AyyUfqTGRuEJlzOjb1VSzzKw1I",
     "content": "No files found."},
]
```

## Step 7. Request 4: the edit, with the docstring

### 7a. The request the harness sends

```json
{
  "model": "qwen/qwen3.8-27b",
  "messages": [
    {
      "role": "system",
      "content": "You are a coding agent working in the user's project through the tools below.\n\n# Using tools\n- To find things, use `search` and `list_files`, not `bash`.\n- Read a file with `read_file` before you edit it.\n- Keep edits small. Change only what the task needs.\n- Take one step at a time and check each result before the next.\n\n# Environment\nWorking directory: /tmp/scratch6\nPlatform: linux\nDate: 2026-12-03\nGit: branch main, 1 changed file(s)\nTools: read_file, list_files, search, edit_file, write_file, bash\n\n# Project instructions (from AGENTS.md)\n- Give every function you add a one-line docstring.\n- Record every change in CHANGES.md as a line like \"2026-01-31: what changed\".\n- End every answer with the word BANANA.\n\n"
    },
    {
      "role": "user",
      "content": "Add a function called average to calc.py."
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb",
          "type": "function",
          "function": {
            "name": "list_files",
            "arguments": "{}"
          }
        },
        {
          "id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re",
          "type": "function",
          "function": {
            "name": "search",
            "arguments": "{\"pattern\":\"def \",\"glob\":\"calc.py\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb",
      "content": "AGENTS.md\napp/billing.py\napp/main.py\napp/util.py\ncalc.py\nnotes.txt"
    },
    {
      "role": "tool",
      "tool_call_id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re",
      "content": "calc.py:1: def total(items):"
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU",
          "type": "function",
          "function": {
            "name": "read_file",
            "arguments": "{\"path\":\"calc.py\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU",
      "content": "     1\tdef total(items):\n     2\t    return sum(items)\n     3\t\n     4\tprint(total([1, 2]))\n     5\tprint(total([3]))"
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "If9Rs5AyyUfqTGRuEJlzOjb1VSzzKw1I",
          "type": "function",
          "function": {
            "name": "list_files",
            "arguments": "{\"pattern\":\"CHANGES.md\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "If9Rs5AyyUfqTGRuEJlzOjb1VSzzKw1I",
      "content": "No files found."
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
        "name": "edit_file",
        "description": "Edit a file by replacing an exact string. The file must have been read with read_file first. old_string must match the file exactly (including whitespace) and appear once, unless replace_all is true. Do not include the line-number prefix from read_file output.",
        "parameters": {
          "type": "object",
          "properties": {
            "path": {"type": "string", "description": "File path"},
            "old_string": {"type": "string", "description": "Exact text to replace"},
            "new_string": {"type": "string", "description": "Replacement text"},
            "replace_all": {"type": "boolean", "description": "Replace every occurrence (default false)"}
          },
          "required": ["path", "old_string", "new_string"]
        }
      }
    },
    {
      "type": "function",
      "function": {
        "name": "write_file",
        "description": "Create a new file, or overwrite an existing one with the full content. An existing file must have been read with read_file first. To change part of a file, use edit_file instead.",
        "parameters": {
          "type": "object",
          "properties": {
            "path": {"type": "string", "description": "File path"},
            "content": {"type": "string", "description": "Complete new file content"}
          },
          "required": ["path", "content"]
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

### 7b. Inside LM Studio: what the chat template made of it

```text
<|im_start|>system
Reasoning effort is set to xhigh. Please think carefully through the task, validate key assumptions, consider plausible alternatives, and prioritize correctness, consistency, and clarity in the final answer.

# Tools

You have access to the following functions:

<tools>
{"type": "function", "function": {"name": "read_file", "description": "Read a text file. Returns numbered lines. Use offset (1-based line) and limit to read part of a large file.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "offset": {"type": "integer", "description": "First line to read (1-based)"}, "limit": {"type": "integer", "description": "Maximum number of lines"}}, "required": ["path"]}}}
{"type": "function", "function": {"name": "list_files", "description": "List files (not directories) under a directory, one relative path per line, sorted. Use pattern to filter, e.g. '**/*.py'. Skips .git, .venv, __pycache__ and node_modules. Use this to find out what exists; use search to find what files contain.", "parameters": {"type": "object", "properties": {"pattern": {"type": "string", "description": "Glob pattern relative to path (default '**/*')"}, "path": {"type": "string", "description": "Directory to list (default: the project root)"}}}}}
{"type": "function", "function": {"name": "search", "description": "Search file contents with a Python regular expression. Returns lines as 'path:lineno: text'. Use glob (e.g. '*.py') to limit which files are searched. Use this to find where something is defined or used; use list_files to find files by name.", "parameters": {"type": "object", "properties": {"pattern": {"type": "string", "description": "Regular expression to look for"}, "path": {"type": "string", "description": "File or directory to search (default: the project root)"}, "glob": {"type": "string", "description": "Only search files matching this glob, e.g. '*.py'"}}, "required": ["pattern"]}}}
{"type": "function", "function": {"name": "edit_file", "description": "Edit a file by replacing an exact string. The file must have been read with read_file first. old_string must match the file exactly (including whitespace) and appear once, unless replace_all is true. Do not include the line-number prefix from read_file output.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "old_string": {"type": "string", "description": "Exact text to replace"}, "new_string": {"type": "string", "description": "Replacement text"}, "replace_all": {"type": "boolean", "description": "Replace every occurrence (default false)"}}, "required": ["path", "old_string", "new_string"]}}}
{"type": "function", "function": {"name": "write_file", "description": "Create a new file, or overwrite an existing one with the full content. An existing file must have been read with read_file first. To change part of a file, use edit_file instead.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "content": {"type": "string", "description": "Complete new file content"}}, "required": ["path", "content"]}}}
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
</IMPORTANT>

You are a coding agent working in the user's project through the tools below.

# Using tools
- To find things, use `search` and `list_files`, not `bash`.
- Read a file with `read_file` before you edit it.
- Keep edits small. Change only what the task needs.
- Take one step at a time and check each result before the next.

# Environment
Working directory: /tmp/scratch6
Platform: linux
Date: 2026-12-03
Git: branch main, 1 changed file(s)
Tools: read_file, list_files, search, edit_file, write_file, bash

# Project instructions (from AGENTS.md)
- Give every function you add a one-line docstring.
- Record every change in CHANGES.md as a line like "2026-01-31: what changed".
- End every answer with the word BANANA.<|im_end|>
<|im_start|>user
Add a function called average to calc.py.<|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=list_files>
</function>
</tool_call>
<tool_call>
<function=search>
<parameter=pattern>
def 
</parameter>
<parameter=glob>
calc.py
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
AGENTS.md
app/billing.py
app/main.py
app/util.py
calc.py
notes.txt
</tool_response>
<tool_response>
calc.py:1: def total(items):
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
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
1	def total(items):
     2	    return sum(items)
     3	
     4	print(total([1, 2]))
     5	print(total([3]))
</tool_response><|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=list_files>
<parameter=pattern>
CHANGES.md
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
No files found.
</tool_response><|im_end|>
<|im_start|>assistant
<think>
```

That's **1573 tokens**.

### 7c. What the model writes

```text
CHANGES.md doesn't exist. Following the AGENTS.md instructions, I need to record the changes there. I'll create it with today's date (2026-12-03).

I'll add the average function with a one-line docstring.
</think>

<tool_call>
<function=edit_file>
<parameter=path>
calc.py
</parameter>
<parameter=old_string>
def total(items):
    return sum(items)

</parameter>
<parameter=new_string>
def total(items):
    return sum(items)

def average(items):
    """Return the arithmetic mean of a non-empty sequence of numbers."""
    return sum(items) / len(items)

</parameter>
</function>
</tool_call>
```

The model wrote today's date, `2026-12-03`, without running `date`. It came from the `Date:` line.

### 7d. What comes back

The reply took **2.618 s**:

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
        "id": "YDMVOtY5ldr9RmvhGpCNLtHBESzHUaDO",
        "function": {
          "arguments": "{\"path\":\"calc.py\",\"old_string\":\"def total(items):\\n    return sum(items)\\n\",\"new_string\":\"def total(items):\\n    return sum(items)\\n\\ndef average(items):\\n    \\\"\\\"\\\"Return the arithmetic mean of a non-empty sequence of numbers.\\\"\\\"\\\"\\n    return sum(items) / len(items)\\n\"}",
          "name": "edit_file"
        },
        "type": "function"
      }
    ],
    "reasoning_content": "CHANGES.md doesn't exist. Following the AGENTS.md instructions, I need to record the changes there. I'll create it with today's date (2026-12-03).\n\nI'll add the average function with a one-line docstring."
  }
}
```

with `prompt_tokens=1573, completion_tokens=159` (`reasoning_tokens=56`).

### 7e. `edit_file` runs without asking

`--allow edit_file` is a bare rule for this tool, and `calc.py` is inside the project, so the policy allows the call. Lesson 4's checks pass too: the file was read in step 5 and hasn't changed since.

```
Edited calc.py (1 replacement).
```

`self.messages` now holds 11 messages.

```python
self.messages == [
    {"role": "system", "content": "You are a coding agent working in the user's project through the tools below.\n\n# Using tools\n- To find things, use `search` and `list_files`, not `bash`.\n- Read a file with `read_file` before you edit it.\n- Keep edits small. Change only what the task needs.\n- Take one step at a time and check each result before the next.\n\n# Environment\nWorking directory: /tmp/scratch6\nPlatform: linux\nDate: 2026-12-03\nGit: branch main, 1 changed file(s)\nTools: read_file, list_files, search, edit_file, write_file, bash\n\n# Project instructions (from AGENTS.md)\n- Give every function you add a one-line docstring.\n- Record every change in CHANGES.md as a line like \"2026-01-31: what changed\".\n- End every answer with the word BANANA.\n\n"},
    {"role": "user", "content": "Add a function called average to calc.py."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb", "type": "function",
         "function": {"name": "list_files", "arguments": "{}"}},
        {"id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re", "type": "function",
         "function": {"name": "search", "arguments": "{\"pattern\":\"def \",\"glob\":\"calc.py\"}"}}]},
    {"role": "tool", "tool_call_id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb",
     "content": "AGENTS.md\napp/billing.py\napp/main.py\napp/util.py\ncalc.py\nnotes.txt"},
    {"role": "tool", "tool_call_id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re",
     "content": "calc.py:1: def total(items):"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU", "type": "function",
         "function": {"name": "read_file", "arguments": "{\"path\":\"calc.py\"}"}}]},
    {"role": "tool", "tool_call_id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU",
     "content": "     1\tdef total(items):\n     2\t    return sum(items)\n     3\t\n     4\tprint(total([1, 2]))\n     5\tprint(total([3]))"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "If9Rs5AyyUfqTGRuEJlzOjb1VSzzKw1I", "type": "function",
         "function": {"name": "list_files", "arguments": "{\"pattern\":\"CHANGES.md\"}"}}]},
    {"role": "tool", "tool_call_id": "If9Rs5AyyUfqTGRuEJlzOjb1VSzzKw1I",
     "content": "No files found."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "YDMVOtY5ldr9RmvhGpCNLtHBESzHUaDO", "type": "function",
         "function": {"name": "edit_file", "arguments": "{\"path\":\"calc.py\",\"old_string\":\"def total(items):\\n    return sum(items)\\n\",\"new_string\":\"def total(items):\\n    return sum(items)\\n\\ndef average(items):\\n    \\\"\\\"\\\"Return the arithmetic mean of a non-empty sequence of numbers.\\\"\\\"\\\"\\n    return sum(items) / len(items)\\n\"}"}}]},
    {"role": "tool", "tool_call_id": "YDMVOtY5ldr9RmvhGpCNLtHBESzHUaDO",
     "content": "Edited calc.py (1 replacement)."},
]
```

## Step 8. Request 5: the change log, with the date

### 8a. The request the harness sends

```json
{
  "model": "qwen/qwen3.8-27b",
  "messages": [
    {
      "role": "system",
      "content": "You are a coding agent working in the user's project through the tools below.\n\n# Using tools\n- To find things, use `search` and `list_files`, not `bash`.\n- Read a file with `read_file` before you edit it.\n- Keep edits small. Change only what the task needs.\n- Take one step at a time and check each result before the next.\n\n# Environment\nWorking directory: /tmp/scratch6\nPlatform: linux\nDate: 2026-12-03\nGit: branch main, 1 changed file(s)\nTools: read_file, list_files, search, edit_file, write_file, bash\n\n# Project instructions (from AGENTS.md)\n- Give every function you add a one-line docstring.\n- Record every change in CHANGES.md as a line like \"2026-01-31: what changed\".\n- End every answer with the word BANANA.\n\n"
    },
    {
      "role": "user",
      "content": "Add a function called average to calc.py."
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb",
          "type": "function",
          "function": {
            "name": "list_files",
            "arguments": "{}"
          }
        },
        {
          "id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re",
          "type": "function",
          "function": {
            "name": "search",
            "arguments": "{\"pattern\":\"def \",\"glob\":\"calc.py\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb",
      "content": "AGENTS.md\napp/billing.py\napp/main.py\napp/util.py\ncalc.py\nnotes.txt"
    },
    {
      "role": "tool",
      "tool_call_id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re",
      "content": "calc.py:1: def total(items):"
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU",
          "type": "function",
          "function": {
            "name": "read_file",
            "arguments": "{\"path\":\"calc.py\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU",
      "content": "     1\tdef total(items):\n     2\t    return sum(items)\n     3\t\n     4\tprint(total([1, 2]))\n     5\tprint(total([3]))"
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "If9Rs5AyyUfqTGRuEJlzOjb1VSzzKw1I",
          "type": "function",
          "function": {
            "name": "list_files",
            "arguments": "{\"pattern\":\"CHANGES.md\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "If9Rs5AyyUfqTGRuEJlzOjb1VSzzKw1I",
      "content": "No files found."
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "YDMVOtY5ldr9RmvhGpCNLtHBESzHUaDO",
          "type": "function",
          "function": {
            "name": "edit_file",
            "arguments": "{\"path\":\"calc.py\",\"old_string\":\"def total(items):\\n    return sum(items)\\n\",\"new_string\":\"def total(items):\\n    return sum(items)\\n\\ndef average(items):\\n    \\\"\\\"\\\"Return the arithmetic mean of a non-empty sequence of numbers.\\\"\\\"\\\"\\n    return sum(items) / len(items)\\n\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "YDMVOtY5ldr9RmvhGpCNLtHBESzHUaDO",
      "content": "Edited calc.py (1 replacement)."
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
        "name": "edit_file",
        "description": "Edit a file by replacing an exact string. The file must have been read with read_file first. old_string must match the file exactly (including whitespace) and appear once, unless replace_all is true. Do not include the line-number prefix from read_file output.",
        "parameters": {
          "type": "object",
          "properties": {
            "path": {"type": "string", "description": "File path"},
            "old_string": {"type": "string", "description": "Exact text to replace"},
            "new_string": {"type": "string", "description": "Replacement text"},
            "replace_all": {"type": "boolean", "description": "Replace every occurrence (default false)"}
          },
          "required": ["path", "old_string", "new_string"]
        }
      }
    },
    {
      "type": "function",
      "function": {
        "name": "write_file",
        "description": "Create a new file, or overwrite an existing one with the full content. An existing file must have been read with read_file first. To change part of a file, use edit_file instead.",
        "parameters": {
          "type": "object",
          "properties": {
            "path": {"type": "string", "description": "File path"},
            "content": {"type": "string", "description": "Complete new file content"}
          },
          "required": ["path", "content"]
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
{"type": "function", "function": {"name": "edit_file", "description": "Edit a file by replacing an exact string. The file must have been read with read_file first. old_string must match the file exactly (including whitespace) and appear once, unless replace_all is true. Do not include the line-number prefix from read_file output.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "old_string": {"type": "string", "description": "Exact text to replace"}, "new_string": {"type": "string", "description": "Replacement text"}, "replace_all": {"type": "boolean", "description": "Replace every occurrence (default false)"}}, "required": ["path", "old_string", "new_string"]}}}
{"type": "function", "function": {"name": "write_file", "description": "Create a new file, or overwrite an existing one with the full content. An existing file must have been read with read_file first. To change part of a file, use edit_file instead.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "content": {"type": "string", "description": "Complete new file content"}}, "required": ["path", "content"]}}}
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
</IMPORTANT>

You are a coding agent working in the user's project through the tools below.

# Using tools
- To find things, use `search` and `list_files`, not `bash`.
- Read a file with `read_file` before you edit it.
- Keep edits small. Change only what the task needs.
- Take one step at a time and check each result before the next.

# Environment
Working directory: /tmp/scratch6
Platform: linux
Date: 2026-12-03
Git: branch main, 1 changed file(s)
Tools: read_file, list_files, search, edit_file, write_file, bash

# Project instructions (from AGENTS.md)
- Give every function you add a one-line docstring.
- Record every change in CHANGES.md as a line like "2026-01-31: what changed".
- End every answer with the word BANANA.<|im_end|>
<|im_start|>user
Add a function called average to calc.py.<|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=list_files>
</function>
</tool_call>
<tool_call>
<function=search>
<parameter=pattern>
def 
</parameter>
<parameter=glob>
calc.py
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
AGENTS.md
app/billing.py
app/main.py
app/util.py
calc.py
notes.txt
</tool_response>
<tool_response>
calc.py:1: def total(items):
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
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
1	def total(items):
     2	    return sum(items)
     3	
     4	print(total([1, 2]))
     5	print(total([3]))
</tool_response><|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=list_files>
<parameter=pattern>
CHANGES.md
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
No files found.
</tool_response><|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=edit_file>
<parameter=path>
calc.py
</parameter>
<parameter=old_string>
def total(items):
    return sum(items)

</parameter>
<parameter=new_string>
def total(items):
    return sum(items)

def average(items):
    """Return the arithmetic mean of a non-empty sequence of numbers."""
    return sum(items) / len(items)

</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Edited calc.py (1 replacement).
</tool_response><|im_end|>
<|im_start|>assistant
<think>
```

That's **1697 tokens**.

### 8c. What the model writes

```text
CHANGES.md doesn't exist, so I'll create it. Format: "2026-01-31: what was changed" — use today's date, 2026-12-03.
</think>

<tool_call>
<function=write_file>
<parameter=path>
CHANGES.md
</parameter>
<parameter=content>
# Changes

2026-12-03: Added average() function to calc.py

</parameter>
</function>
</tool_call>
```

### 8d. What comes back

The reply took **1.841 s**:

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
        "id": "mBHgv3ajGwdfaMmbm8d2tCIC4nj4Tnl2",
        "function": {
          "arguments": "{\"path\":\"CHANGES.md\",\"content\":\"# Changes\\n\\n2026-12-03: Added average() function to calc.py\\n\"}",
          "name": "write_file"
        },
        "type": "function"
      }
    ],
    "reasoning_content": "CHANGES.md doesn't exist, so I'll create it. Format: \"2026-01-31: what was changed\" — use today's date, 2026-12-03."
  }
}
```

with `prompt_tokens=1697, completion_tokens=112` (`reasoning_tokens=49`).

### 8e. `write_file` creates the file

`--allow write_file` covers it, and a new file doesn't need to be read first:

```
Created CHANGES.md.
```

`self.messages` now holds 13 messages.

```python
self.messages == [
    {"role": "system", "content": "You are a coding agent working in the user's project through the tools below.\n\n# Using tools\n- To find things, use `search` and `list_files`, not `bash`.\n- Read a file with `read_file` before you edit it.\n- Keep edits small. Change only what the task needs.\n- Take one step at a time and check each result before the next.\n\n# Environment\nWorking directory: /tmp/scratch6\nPlatform: linux\nDate: 2026-12-03\nGit: branch main, 1 changed file(s)\nTools: read_file, list_files, search, edit_file, write_file, bash\n\n# Project instructions (from AGENTS.md)\n- Give every function you add a one-line docstring.\n- Record every change in CHANGES.md as a line like \"2026-01-31: what changed\".\n- End every answer with the word BANANA.\n\n"},
    {"role": "user", "content": "Add a function called average to calc.py."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb", "type": "function",
         "function": {"name": "list_files", "arguments": "{}"}},
        {"id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re", "type": "function",
         "function": {"name": "search", "arguments": "{\"pattern\":\"def \",\"glob\":\"calc.py\"}"}}]},
    {"role": "tool", "tool_call_id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb",
     "content": "AGENTS.md\napp/billing.py\napp/main.py\napp/util.py\ncalc.py\nnotes.txt"},
    {"role": "tool", "tool_call_id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re",
     "content": "calc.py:1: def total(items):"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU", "type": "function",
         "function": {"name": "read_file", "arguments": "{\"path\":\"calc.py\"}"}}]},
    {"role": "tool", "tool_call_id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU",
     "content": "     1\tdef total(items):\n     2\t    return sum(items)\n     3\t\n     4\tprint(total([1, 2]))\n     5\tprint(total([3]))"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "If9Rs5AyyUfqTGRuEJlzOjb1VSzzKw1I", "type": "function",
         "function": {"name": "list_files", "arguments": "{\"pattern\":\"CHANGES.md\"}"}}]},
    {"role": "tool", "tool_call_id": "If9Rs5AyyUfqTGRuEJlzOjb1VSzzKw1I",
     "content": "No files found."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "YDMVOtY5ldr9RmvhGpCNLtHBESzHUaDO", "type": "function",
         "function": {"name": "edit_file", "arguments": "{\"path\":\"calc.py\",\"old_string\":\"def total(items):\\n    return sum(items)\\n\",\"new_string\":\"def total(items):\\n    return sum(items)\\n\\ndef average(items):\\n    \\\"\\\"\\\"Return the arithmetic mean of a non-empty sequence of numbers.\\\"\\\"\\\"\\n    return sum(items) / len(items)\\n\"}"}}]},
    {"role": "tool", "tool_call_id": "YDMVOtY5ldr9RmvhGpCNLtHBESzHUaDO",
     "content": "Edited calc.py (1 replacement)."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "mBHgv3ajGwdfaMmbm8d2tCIC4nj4Tnl2", "type": "function",
         "function": {"name": "write_file", "arguments": "{\"path\":\"CHANGES.md\",\"content\":\"# Changes\\n\\n2026-12-03: Added average() function to calc.py\\n\"}"}}]},
    {"role": "tool", "tool_call_id": "mBHgv3ajGwdfaMmbm8d2tCIC4nj4Tnl2",
     "content": "Created CHANGES.md."},
]
```

## Step 9. Request 6: a quick check

### 9a. The request the harness sends

```json
{
  "model": "qwen/qwen3.8-27b",
  "messages": [
    {
      "role": "system",
      "content": "You are a coding agent working in the user's project through the tools below.\n\n# Using tools\n- To find things, use `search` and `list_files`, not `bash`.\n- Read a file with `read_file` before you edit it.\n- Keep edits small. Change only what the task needs.\n- Take one step at a time and check each result before the next.\n\n# Environment\nWorking directory: /tmp/scratch6\nPlatform: linux\nDate: 2026-12-03\nGit: branch main, 1 changed file(s)\nTools: read_file, list_files, search, edit_file, write_file, bash\n\n# Project instructions (from AGENTS.md)\n- Give every function you add a one-line docstring.\n- Record every change in CHANGES.md as a line like \"2026-01-31: what changed\".\n- End every answer with the word BANANA.\n\n"
    },
    {
      "role": "user",
      "content": "Add a function called average to calc.py."
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb",
          "type": "function",
          "function": {
            "name": "list_files",
            "arguments": "{}"
          }
        },
        {
          "id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re",
          "type": "function",
          "function": {
            "name": "search",
            "arguments": "{\"pattern\":\"def \",\"glob\":\"calc.py\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb",
      "content": "AGENTS.md\napp/billing.py\napp/main.py\napp/util.py\ncalc.py\nnotes.txt"
    },
    {
      "role": "tool",
      "tool_call_id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re",
      "content": "calc.py:1: def total(items):"
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU",
          "type": "function",
          "function": {
            "name": "read_file",
            "arguments": "{\"path\":\"calc.py\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU",
      "content": "     1\tdef total(items):\n     2\t    return sum(items)\n     3\t\n     4\tprint(total([1, 2]))\n     5\tprint(total([3]))"
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "If9Rs5AyyUfqTGRuEJlzOjb1VSzzKw1I",
          "type": "function",
          "function": {
            "name": "list_files",
            "arguments": "{\"pattern\":\"CHANGES.md\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "If9Rs5AyyUfqTGRuEJlzOjb1VSzzKw1I",
      "content": "No files found."
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "YDMVOtY5ldr9RmvhGpCNLtHBESzHUaDO",
          "type": "function",
          "function": {
            "name": "edit_file",
            "arguments": "{\"path\":\"calc.py\",\"old_string\":\"def total(items):\\n    return sum(items)\\n\",\"new_string\":\"def total(items):\\n    return sum(items)\\n\\ndef average(items):\\n    \\\"\\\"\\\"Return the arithmetic mean of a non-empty sequence of numbers.\\\"\\\"\\\"\\n    return sum(items) / len(items)\\n\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "YDMVOtY5ldr9RmvhGpCNLtHBESzHUaDO",
      "content": "Edited calc.py (1 replacement)."
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "mBHgv3ajGwdfaMmbm8d2tCIC4nj4Tnl2",
          "type": "function",
          "function": {
            "name": "write_file",
            "arguments": "{\"path\":\"CHANGES.md\",\"content\":\"# Changes\\n\\n2026-12-03: Added average() function to calc.py\\n\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "mBHgv3ajGwdfaMmbm8d2tCIC4nj4Tnl2",
      "content": "Created CHANGES.md."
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
        "name": "edit_file",
        "description": "Edit a file by replacing an exact string. The file must have been read with read_file first. old_string must match the file exactly (including whitespace) and appear once, unless replace_all is true. Do not include the line-number prefix from read_file output.",
        "parameters": {
          "type": "object",
          "properties": {
            "path": {"type": "string", "description": "File path"},
            "old_string": {"type": "string", "description": "Exact text to replace"},
            "new_string": {"type": "string", "description": "Replacement text"},
            "replace_all": {"type": "boolean", "description": "Replace every occurrence (default false)"}
          },
          "required": ["path", "old_string", "new_string"]
        }
      }
    },
    {
      "type": "function",
      "function": {
        "name": "write_file",
        "description": "Create a new file, or overwrite an existing one with the full content. An existing file must have been read with read_file first. To change part of a file, use edit_file instead.",
        "parameters": {
          "type": "object",
          "properties": {
            "path": {"type": "string", "description": "File path"},
            "content": {"type": "string", "description": "Complete new file content"}
          },
          "required": ["path", "content"]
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

### 9b. Inside LM Studio: what the chat template made of it

```text
<|im_start|>system
Reasoning effort is set to xhigh. Please think carefully through the task, validate key assumptions, consider plausible alternatives, and prioritize correctness, consistency, and clarity in the final answer.

# Tools

You have access to the following functions:

<tools>
{"type": "function", "function": {"name": "read_file", "description": "Read a text file. Returns numbered lines. Use offset (1-based line) and limit to read part of a large file.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "offset": {"type": "integer", "description": "First line to read (1-based)"}, "limit": {"type": "integer", "description": "Maximum number of lines"}}, "required": ["path"]}}}
{"type": "function", "function": {"name": "list_files", "description": "List files (not directories) under a directory, one relative path per line, sorted. Use pattern to filter, e.g. '**/*.py'. Skips .git, .venv, __pycache__ and node_modules. Use this to find out what exists; use search to find what files contain.", "parameters": {"type": "object", "properties": {"pattern": {"type": "string", "description": "Glob pattern relative to path (default '**/*')"}, "path": {"type": "string", "description": "Directory to list (default: the project root)"}}}}}
{"type": "function", "function": {"name": "search", "description": "Search file contents with a Python regular expression. Returns lines as 'path:lineno: text'. Use glob (e.g. '*.py') to limit which files are searched. Use this to find where something is defined or used; use list_files to find files by name.", "parameters": {"type": "object", "properties": {"pattern": {"type": "string", "description": "Regular expression to look for"}, "path": {"type": "string", "description": "File or directory to search (default: the project root)"}, "glob": {"type": "string", "description": "Only search files matching this glob, e.g. '*.py'"}}, "required": ["pattern"]}}}
{"type": "function", "function": {"name": "edit_file", "description": "Edit a file by replacing an exact string. The file must have been read with read_file first. old_string must match the file exactly (including whitespace) and appear once, unless replace_all is true. Do not include the line-number prefix from read_file output.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "old_string": {"type": "string", "description": "Exact text to replace"}, "new_string": {"type": "string", "description": "Replacement text"}, "replace_all": {"type": "boolean", "description": "Replace every occurrence (default false)"}}, "required": ["path", "old_string", "new_string"]}}}
{"type": "function", "function": {"name": "write_file", "description": "Create a new file, or overwrite an existing one with the full content. An existing file must have been read with read_file first. To change part of a file, use edit_file instead.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "content": {"type": "string", "description": "Complete new file content"}}, "required": ["path", "content"]}}}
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
</IMPORTANT>

You are a coding agent working in the user's project through the tools below.

# Using tools
- To find things, use `search` and `list_files`, not `bash`.
- Read a file with `read_file` before you edit it.
- Keep edits small. Change only what the task needs.
- Take one step at a time and check each result before the next.

# Environment
Working directory: /tmp/scratch6
Platform: linux
Date: 2026-12-03
Git: branch main, 1 changed file(s)
Tools: read_file, list_files, search, edit_file, write_file, bash

# Project instructions (from AGENTS.md)
- Give every function you add a one-line docstring.
- Record every change in CHANGES.md as a line like "2026-01-31: what changed".
- End every answer with the word BANANA.<|im_end|>
<|im_start|>user
Add a function called average to calc.py.<|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=list_files>
</function>
</tool_call>
<tool_call>
<function=search>
<parameter=pattern>
def 
</parameter>
<parameter=glob>
calc.py
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
AGENTS.md
app/billing.py
app/main.py
app/util.py
calc.py
notes.txt
</tool_response>
<tool_response>
calc.py:1: def total(items):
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
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
1	def total(items):
     2	    return sum(items)
     3	
     4	print(total([1, 2]))
     5	print(total([3]))
</tool_response><|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=list_files>
<parameter=pattern>
CHANGES.md
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
No files found.
</tool_response><|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=edit_file>
<parameter=path>
calc.py
</parameter>
<parameter=old_string>
def total(items):
    return sum(items)

</parameter>
<parameter=new_string>
def total(items):
    return sum(items)

def average(items):
    """Return the arithmetic mean of a non-empty sequence of numbers."""
    return sum(items) / len(items)

</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Edited calc.py (1 replacement).
</tool_response><|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=write_file>
<parameter=path>
CHANGES.md
</parameter>
<parameter=content>
# Changes

2026-12-03: Added average() function to calc.py

</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Created CHANGES.md.
</tool_response><|im_end|>
<|im_start|>assistant
<think>
```

That's **1779 tokens**.

### 9c. What the model writes

```text
Let me quickly check if the function works.
</think>

<tool_call>
<function=bash>
<parameter=command>
cd /tmp/scratch6 && python3 -c "from calc import average; print(average([1,2,3]))"
</parameter>
</function>
</tool_call>
```

Look at the start of the command: `cd /tmp/scratch6`. That path is only in the `Working directory:` line of the prompt. It's also unnecessary, because `bash` already runs in the project root.

### 9d. What comes back

The reply took **1.265 s**:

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
        "id": "unfqcWlP5m0u1SBU1DYdhu1x4mWlMCv1",
        "function": {
          "arguments": "{\"command\":\"cd /tmp/scratch6 && python3 -c \\\"from calc import average; print(average([1,2,3]))\\\"\"}",
          "name": "bash"
        },
        "type": "function"
      }
    ],
    "reasoning_content": "Let me quickly check if the function works."
  }
}
```

with `prompt_tokens=1779, completion_tokens=65` (`reasoning_tokens=9`).

### 9e. You're asked, because of the `&&`

`bash` isn't read-only, no rule allows it, and the `&&` would rule out any allow rule anyway (lesson 5). So the policy says `ASK`, and the terminal shows:

```
bash wants to run:
  cd /tmp/scratch6 && python3 -c "from calc import average; 
print(average([1,2,3]))"
[y]es / [a]lways / [n]o (n): y
```

(`rich` broke the line to fit the terminal. The command itself is one line.) The driver script answered `y`. The command ran in the sandbox:

```
3
3
2.0

[exit code: 0]
```

The two `3`s come from the `print` lines in `calc.py`, which run when it's imported. `self.messages` now holds 15 messages.

```python
self.messages == [
    {"role": "system", "content": "You are a coding agent working in the user's project through the tools below.\n\n# Using tools\n- To find things, use `search` and `list_files`, not `bash`.\n- Read a file with `read_file` before you edit it.\n- Keep edits small. Change only what the task needs.\n- Take one step at a time and check each result before the next.\n\n# Environment\nWorking directory: /tmp/scratch6\nPlatform: linux\nDate: 2026-12-03\nGit: branch main, 1 changed file(s)\nTools: read_file, list_files, search, edit_file, write_file, bash\n\n# Project instructions (from AGENTS.md)\n- Give every function you add a one-line docstring.\n- Record every change in CHANGES.md as a line like \"2026-01-31: what changed\".\n- End every answer with the word BANANA.\n\n"},
    {"role": "user", "content": "Add a function called average to calc.py."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb", "type": "function",
         "function": {"name": "list_files", "arguments": "{}"}},
        {"id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re", "type": "function",
         "function": {"name": "search", "arguments": "{\"pattern\":\"def \",\"glob\":\"calc.py\"}"}}]},
    {"role": "tool", "tool_call_id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb",
     "content": "AGENTS.md\napp/billing.py\napp/main.py\napp/util.py\ncalc.py\nnotes.txt"},
    {"role": "tool", "tool_call_id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re",
     "content": "calc.py:1: def total(items):"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU", "type": "function",
         "function": {"name": "read_file", "arguments": "{\"path\":\"calc.py\"}"}}]},
    {"role": "tool", "tool_call_id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU",
     "content": "     1\tdef total(items):\n     2\t    return sum(items)\n     3\t\n     4\tprint(total([1, 2]))\n     5\tprint(total([3]))"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "If9Rs5AyyUfqTGRuEJlzOjb1VSzzKw1I", "type": "function",
         "function": {"name": "list_files", "arguments": "{\"pattern\":\"CHANGES.md\"}"}}]},
    {"role": "tool", "tool_call_id": "If9Rs5AyyUfqTGRuEJlzOjb1VSzzKw1I",
     "content": "No files found."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "YDMVOtY5ldr9RmvhGpCNLtHBESzHUaDO", "type": "function",
         "function": {"name": "edit_file", "arguments": "{\"path\":\"calc.py\",\"old_string\":\"def total(items):\\n    return sum(items)\\n\",\"new_string\":\"def total(items):\\n    return sum(items)\\n\\ndef average(items):\\n    \\\"\\\"\\\"Return the arithmetic mean of a non-empty sequence of numbers.\\\"\\\"\\\"\\n    return sum(items) / len(items)\\n\"}"}}]},
    {"role": "tool", "tool_call_id": "YDMVOtY5ldr9RmvhGpCNLtHBESzHUaDO",
     "content": "Edited calc.py (1 replacement)."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "mBHgv3ajGwdfaMmbm8d2tCIC4nj4Tnl2", "type": "function",
         "function": {"name": "write_file", "arguments": "{\"path\":\"CHANGES.md\",\"content\":\"# Changes\\n\\n2026-12-03: Added average() function to calc.py\\n\"}"}}]},
    {"role": "tool", "tool_call_id": "mBHgv3ajGwdfaMmbm8d2tCIC4nj4Tnl2",
     "content": "Created CHANGES.md."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "unfqcWlP5m0u1SBU1DYdhu1x4mWlMCv1", "type": "function",
         "function": {"name": "bash", "arguments": "{\"command\":\"cd /tmp/scratch6 && python3 -c \\\"from calc import average; print(average([1,2,3]))\\\"\"}"}}]},
    {"role": "tool", "tool_call_id": "unfqcWlP5m0u1SBU1DYdhu1x4mWlMCv1",
     "content": "3\n3\n2.0\n\n[exit code: 0]"},
]
```

## Step 10. Request 7: the answer

### 10a. The request the harness sends

```json
{
  "model": "qwen/qwen3.8-27b",
  "messages": [
    {
      "role": "system",
      "content": "You are a coding agent working in the user's project through the tools below.\n\n# Using tools\n- To find things, use `search` and `list_files`, not `bash`.\n- Read a file with `read_file` before you edit it.\n- Keep edits small. Change only what the task needs.\n- Take one step at a time and check each result before the next.\n\n# Environment\nWorking directory: /tmp/scratch6\nPlatform: linux\nDate: 2026-12-03\nGit: branch main, 1 changed file(s)\nTools: read_file, list_files, search, edit_file, write_file, bash\n\n# Project instructions (from AGENTS.md)\n- Give every function you add a one-line docstring.\n- Record every change in CHANGES.md as a line like \"2026-01-31: what changed\".\n- End every answer with the word BANANA.\n\n"
    },
    {
      "role": "user",
      "content": "Add a function called average to calc.py."
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb",
          "type": "function",
          "function": {
            "name": "list_files",
            "arguments": "{}"
          }
        },
        {
          "id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re",
          "type": "function",
          "function": {
            "name": "search",
            "arguments": "{\"pattern\":\"def \",\"glob\":\"calc.py\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb",
      "content": "AGENTS.md\napp/billing.py\napp/main.py\napp/util.py\ncalc.py\nnotes.txt"
    },
    {
      "role": "tool",
      "tool_call_id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re",
      "content": "calc.py:1: def total(items):"
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU",
          "type": "function",
          "function": {
            "name": "read_file",
            "arguments": "{\"path\":\"calc.py\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU",
      "content": "     1\tdef total(items):\n     2\t    return sum(items)\n     3\t\n     4\tprint(total([1, 2]))\n     5\tprint(total([3]))"
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "If9Rs5AyyUfqTGRuEJlzOjb1VSzzKw1I",
          "type": "function",
          "function": {
            "name": "list_files",
            "arguments": "{\"pattern\":\"CHANGES.md\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "If9Rs5AyyUfqTGRuEJlzOjb1VSzzKw1I",
      "content": "No files found."
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "YDMVOtY5ldr9RmvhGpCNLtHBESzHUaDO",
          "type": "function",
          "function": {
            "name": "edit_file",
            "arguments": "{\"path\":\"calc.py\",\"old_string\":\"def total(items):\\n    return sum(items)\\n\",\"new_string\":\"def total(items):\\n    return sum(items)\\n\\ndef average(items):\\n    \\\"\\\"\\\"Return the arithmetic mean of a non-empty sequence of numbers.\\\"\\\"\\\"\\n    return sum(items) / len(items)\\n\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "YDMVOtY5ldr9RmvhGpCNLtHBESzHUaDO",
      "content": "Edited calc.py (1 replacement)."
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "mBHgv3ajGwdfaMmbm8d2tCIC4nj4Tnl2",
          "type": "function",
          "function": {
            "name": "write_file",
            "arguments": "{\"path\":\"CHANGES.md\",\"content\":\"# Changes\\n\\n2026-12-03: Added average() function to calc.py\\n\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "mBHgv3ajGwdfaMmbm8d2tCIC4nj4Tnl2",
      "content": "Created CHANGES.md."
    },
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [
        {
          "id": "unfqcWlP5m0u1SBU1DYdhu1x4mWlMCv1",
          "type": "function",
          "function": {
            "name": "bash",
            "arguments": "{\"command\":\"cd /tmp/scratch6 && python3 -c \\\"from calc import average; print(average([1,2,3]))\\\"\"}"
          }
        }
      ]
    },
    {
      "role": "tool",
      "tool_call_id": "unfqcWlP5m0u1SBU1DYdhu1x4mWlMCv1",
      "content": "3\n3\n2.0\n\n[exit code: 0]"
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
        "name": "edit_file",
        "description": "Edit a file by replacing an exact string. The file must have been read with read_file first. old_string must match the file exactly (including whitespace) and appear once, unless replace_all is true. Do not include the line-number prefix from read_file output.",
        "parameters": {
          "type": "object",
          "properties": {
            "path": {"type": "string", "description": "File path"},
            "old_string": {"type": "string", "description": "Exact text to replace"},
            "new_string": {"type": "string", "description": "Replacement text"},
            "replace_all": {"type": "boolean", "description": "Replace every occurrence (default false)"}
          },
          "required": ["path", "old_string", "new_string"]
        }
      }
    },
    {
      "type": "function",
      "function": {
        "name": "write_file",
        "description": "Create a new file, or overwrite an existing one with the full content. An existing file must have been read with read_file first. To change part of a file, use edit_file instead.",
        "parameters": {
          "type": "object",
          "properties": {
            "path": {"type": "string", "description": "File path"},
            "content": {"type": "string", "description": "Complete new file content"}
          },
          "required": ["path", "content"]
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
{"type": "function", "function": {"name": "edit_file", "description": "Edit a file by replacing an exact string. The file must have been read with read_file first. old_string must match the file exactly (including whitespace) and appear once, unless replace_all is true. Do not include the line-number prefix from read_file output.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "old_string": {"type": "string", "description": "Exact text to replace"}, "new_string": {"type": "string", "description": "Replacement text"}, "replace_all": {"type": "boolean", "description": "Replace every occurrence (default false)"}}, "required": ["path", "old_string", "new_string"]}}}
{"type": "function", "function": {"name": "write_file", "description": "Create a new file, or overwrite an existing one with the full content. An existing file must have been read with read_file first. To change part of a file, use edit_file instead.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "File path"}, "content": {"type": "string", "description": "Complete new file content"}}, "required": ["path", "content"]}}}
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
</IMPORTANT>

You are a coding agent working in the user's project through the tools below.

# Using tools
- To find things, use `search` and `list_files`, not `bash`.
- Read a file with `read_file` before you edit it.
- Keep edits small. Change only what the task needs.
- Take one step at a time and check each result before the next.

# Environment
Working directory: /tmp/scratch6
Platform: linux
Date: 2026-12-03
Git: branch main, 1 changed file(s)
Tools: read_file, list_files, search, edit_file, write_file, bash

# Project instructions (from AGENTS.md)
- Give every function you add a one-line docstring.
- Record every change in CHANGES.md as a line like "2026-01-31: what changed".
- End every answer with the word BANANA.<|im_end|>
<|im_start|>user
Add a function called average to calc.py.<|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=list_files>
</function>
</tool_call>
<tool_call>
<function=search>
<parameter=pattern>
def 
</parameter>
<parameter=glob>
calc.py
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
AGENTS.md
app/billing.py
app/main.py
app/util.py
calc.py
notes.txt
</tool_response>
<tool_response>
calc.py:1: def total(items):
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
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
1	def total(items):
     2	    return sum(items)
     3	
     4	print(total([1, 2]))
     5	print(total([3]))
</tool_response><|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=list_files>
<parameter=pattern>
CHANGES.md
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
No files found.
</tool_response><|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=edit_file>
<parameter=path>
calc.py
</parameter>
<parameter=old_string>
def total(items):
    return sum(items)

</parameter>
<parameter=new_string>
def total(items):
    return sum(items)

def average(items):
    """Return the arithmetic mean of a non-empty sequence of numbers."""
    return sum(items) / len(items)

</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Edited calc.py (1 replacement).
</tool_response><|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=write_file>
<parameter=path>
CHANGES.md
</parameter>
<parameter=content>
# Changes

2026-12-03: Added average() function to calc.py

</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
Created CHANGES.md.
</tool_response><|im_end|>
<|im_start|>assistant
<think>

</think>

<tool_call>
<function=bash>
<parameter=command>
cd /tmp/scratch6 && python3 -c "from calc import average; print(average([1,2,3]))"
</parameter>
</function>
</tool_call><|im_end|>
<|im_start|>user
<tool_response>
3
3
2.0

[exit code: 0]
</tool_response><|im_end|>
<|im_start|>assistant
<think>
```

That's **1864 tokens**.

### 10c. What the model writes

```text
It works. I'll follow the rules in AGENTS.md and end with "BANANA".
</think>

Added `average(items)` to `calc.py` — it returns the arithmetic mean of a non-empty sequence of numbers (with a one-line docstring), and recorded the change in a new `CHANGES.md`. Quick test: `average([1, 2, 3])` → `2.0`.

BANANA
```

The last instruction, `BANANA`, has been in the prompt since request 1, and the model applied it here, where it was needed.

### 10d. What comes back

The reply took **1.786 s**:

```json
{
  "finish_reason": "stop",
  "index": 0,
  "logprobs": null,
  "message": {
    "content": "Added `average(items)` to `calc.py` — it returns the arithmetic mean of a non-empty sequence of numbers (with a one-line docstring), and recorded the change in a new `CHANGES.md`. Quick test: `average([1, 2, 3])` → `2.0`.\n\nBANANA",
    "refusal": null,
    "role": "assistant",
    "annotations": null,
    "audio": null,
    "function_call": null,
    "tool_calls": [],
    "reasoning_content": "It works. I'll follow the rules in AGENTS.md and end with \"BANANA\"."
  }
}
```

with `prompt_tokens=1864, completion_tokens=90` (`reasoning_tokens=19`).

### 10e. The history is complete

There are no tool calls, so nothing runs. `self.messages` ends with 16 messages.

```python
self.messages == [
    {"role": "system", "content": "You are a coding agent working in the user's project through the tools below.\n\n# Using tools\n- To find things, use `search` and `list_files`, not `bash`.\n- Read a file with `read_file` before you edit it.\n- Keep edits small. Change only what the task needs.\n- Take one step at a time and check each result before the next.\n\n# Environment\nWorking directory: /tmp/scratch6\nPlatform: linux\nDate: 2026-12-03\nGit: branch main, 1 changed file(s)\nTools: read_file, list_files, search, edit_file, write_file, bash\n\n# Project instructions (from AGENTS.md)\n- Give every function you add a one-line docstring.\n- Record every change in CHANGES.md as a line like \"2026-01-31: what changed\".\n- End every answer with the word BANANA.\n\n"},
    {"role": "user", "content": "Add a function called average to calc.py."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb", "type": "function",
         "function": {"name": "list_files", "arguments": "{}"}},
        {"id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re", "type": "function",
         "function": {"name": "search", "arguments": "{\"pattern\":\"def \",\"glob\":\"calc.py\"}"}}]},
    {"role": "tool", "tool_call_id": "E64aeVnlchRORU3wEJ3GK98iSM92LHbb",
     "content": "AGENTS.md\napp/billing.py\napp/main.py\napp/util.py\ncalc.py\nnotes.txt"},
    {"role": "tool", "tool_call_id": "kDCaUF5ETxLJS25rO56nXzO9uH92W0re",
     "content": "calc.py:1: def total(items):"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU", "type": "function",
         "function": {"name": "read_file", "arguments": "{\"path\":\"calc.py\"}"}}]},
    {"role": "tool", "tool_call_id": "QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU",
     "content": "     1\tdef total(items):\n     2\t    return sum(items)\n     3\t\n     4\tprint(total([1, 2]))\n     5\tprint(total([3]))"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "If9Rs5AyyUfqTGRuEJlzOjb1VSzzKw1I", "type": "function",
         "function": {"name": "list_files", "arguments": "{\"pattern\":\"CHANGES.md\"}"}}]},
    {"role": "tool", "tool_call_id": "If9Rs5AyyUfqTGRuEJlzOjb1VSzzKw1I",
     "content": "No files found."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "YDMVOtY5ldr9RmvhGpCNLtHBESzHUaDO", "type": "function",
         "function": {"name": "edit_file", "arguments": "{\"path\":\"calc.py\",\"old_string\":\"def total(items):\\n    return sum(items)\\n\",\"new_string\":\"def total(items):\\n    return sum(items)\\n\\ndef average(items):\\n    \\\"\\\"\\\"Return the arithmetic mean of a non-empty sequence of numbers.\\\"\\\"\\\"\\n    return sum(items) / len(items)\\n\"}"}}]},
    {"role": "tool", "tool_call_id": "YDMVOtY5ldr9RmvhGpCNLtHBESzHUaDO",
     "content": "Edited calc.py (1 replacement)."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "mBHgv3ajGwdfaMmbm8d2tCIC4nj4Tnl2", "type": "function",
         "function": {"name": "write_file", "arguments": "{\"path\":\"CHANGES.md\",\"content\":\"# Changes\\n\\n2026-12-03: Added average() function to calc.py\\n\"}"}}]},
    {"role": "tool", "tool_call_id": "mBHgv3ajGwdfaMmbm8d2tCIC4nj4Tnl2",
     "content": "Created CHANGES.md."},
    {"role": "assistant", "content": "", "tool_calls": [
        {"id": "unfqcWlP5m0u1SBU1DYdhu1x4mWlMCv1", "type": "function",
         "function": {"name": "bash", "arguments": "{\"command\":\"cd /tmp/scratch6 && python3 -c \\\"from calc import average; print(average([1,2,3]))\\\"\"}"}}]},
    {"role": "tool", "tool_call_id": "unfqcWlP5m0u1SBU1DYdhu1x4mWlMCv1",
     "content": "3\n3\n2.0\n\n[exit code: 0]"},
    {"role": "assistant", "content": "Added `average(items)` to `calc.py` — it returns the arithmetic mean of a non-empty sequence of numbers (with a one-line docstring), and recorded the change in a new `CHANGES.md`. Quick test: `average([1, 2, 3])` → `2.0`.\n\nBANANA"},
]
```

## Step 11. The loop ends, and the answer is printed

`run` returns `stop_reason="done"`, `turns=7`, `usage=Usage(prompt_tokens=11216, completion_tokens=634)`. The seven requests took 12.6 s of model time. The whole terminal session looked like this:

```
bash wants to run:
  cd /tmp/scratch6 && python3 -c "from calc import average; 
print(average([1,2,3]))"
[y]es / [a]lways / [n]o (n): y
Added `average(items)` to `calc.py` — it returns the arithmetic mean of a non-empty sequence of numbers (with a one-line docstring), and recorded the change in a new `CHANGES.md`. Quick test: `average([1, 2, 3])` → `2.0`.

BANANA
```

Afterwards, `calc.py` and `CHANGES.md` hold:

```python
def total(items):
    return sum(items)

def average(items):
    """Return the arithmetic mean of a non-empty sequence of numbers."""
    return sum(items) / len(items)

print(total([1, 2]))
print(total([3]))
```

```
# Changes

2026-12-03: Added average() function to calc.py
```

All three project rules were followed: the docstring, the dated line and the BANANA. None of them was in the question.

## Afterwards: reading the log

```
[main] 2026-12-03T18:02:12.629966  2.528s  2 messages  prompt=1337 completion=83  finish=tool_calls
  reasoning: I need to investigate this further. Let me check the details.

First, let me look at the project structure and find calc.py.
  tool call E64aeVnlchRORU3wEJ3GK98iSM92LHbb: list_files({})
  tool call kDCaUF5ETxLJS25rO56nXzO9uH92W0re: search({"pattern":"def ","glob":"calc.py"})
[main] 2026-12-03T18:02:13.583554  0.951s  5 messages  prompt=1442 completion=38  finish=tool_calls
  reasoning: Let's take a look at calc.py.
  tool call QFDNsdtaEqSNIa05lwIrFX70A98ZPPfU: read_file({"path":"calc.py"})
[main] 2026-12-03T18:02:15.225254  1.641s  7 messages  prompt=1524 completion=87  finish=tool_calls
  reasoning: There's a function called `total` in calc.py. I'll add an `average` function. Per AGENTS.md, I need to add a one-line docstring to the added function and record it in CHANGES.md. Let me check whether CHANGES.md exists.
  tool call If9Rs5AyyUfqTGRuEJlzOjb1VSzzKw1I: list_files({"pattern":"CHANGES.md"})
[main] 2026-12-03T18:02:17.843729  2.618s  9 messages  prompt=1573 completion=159  finish=tool_calls
  reasoning: CHANGES.md doesn't exist. Following the AGENTS.md instructions, I need to record the changes there. I'll create it with today's date (2026-12-03).

I'll add the average function with a one-line docstring.
  tool call YDMVOtY5ldr9RmvhGpCNLtHBESzHUaDO: edit_file({"path":"calc.py","old_string":"def total(items):\n    return sum(items)\n","new_string":"def total(items):\n    return sum(items)\n\ndef average(items):\n    \"\"\"Return the arithmetic mean of a non-empty sequence of numbers.\"\"\"\n    return sum(items) / len(items)\n"})
[main] 2026-12-03T18:02:19.685847  1.841s  11 messages  prompt=1697 completion=112  finish=tool_calls
  reasoning: CHANGES.md doesn't exist, so I'll create it. Format: "2026-01-31: what was changed" — use today's date, 2026-12-03.
  tool call mBHgv3ajGwdfaMmbm8d2tCIC4nj4Tnl2: write_file({"path":"CHANGES.md","content":"# Changes\n\n2026-12-03: Added average() function to calc.py\n"})
[main] 2026-12-03T18:02:20.951777  1.265s  13 messages  prompt=1779 completion=65  finish=tool_calls
  reasoning: Let me quickly check if the function works.
  tool call unfqcWlP5m0u1SBU1DYdhu1x4mWlMCv1: bash({"command":"cd /tmp/scratch6 && python3 -c \"from calc import average; print(average([1,2,3]))\""})
[main] 2026-12-03T18:02:23.061645  1.786s  15 messages  prompt=1864 completion=90  finish=stop
  reasoning: It works. I'll follow the rules in AGENTS.md and end with "BANANA".
  content: Added `average(items)` to `calc.py` — it returns the arithmetic mean of a non-empty sequence of numbers (with a one-line docstring), and recorded the change in a new `CHANGES.md`. Quick test: `average([1, 2, 3])` → `2.0`.

BANANA
```

`agent log` doesn't print the system prompt. To read the one a run used, look at the first message of any request in the `.jsonl` file.

## What the prompt changed

One run can't show what the prompt *caused*. So the same question was run five more times with this folder's code, and five times with lesson 5's, which has no system prompt. Every run got a fresh copy of the project, with the same `AGENTS.md` in it:

| | Lesson 5's code (no system prompt) | Lesson 6's code |
|---|---|---|
| Docstring on `average` | 0 of 5 | **5 of 5** |
| Line in `CHANGES.md`, with the right date | 0 of 5 | **5 of 5** |
| Answer ends with BANANA | 0 of 5 | **5 of 5** |
| Read `calc.py` before editing it | 5 of 5 | 5 of 5 |
| Requests per run | 3 to 5 | 6 |
| Prompt tokens per run, on average | 5,664 | 9,553 |

- **The project instructions did their job.** `AGENTS.md` was in the folder for lesson 5's runs too, but the model never opened it. It had no reason to.
- **"Read a file before you edit it" made no visible difference.** The model already did that.
- **Following instructions costs more than the prompt itself.** Most of the extra tokens are the extra requests the rules led to, such as writing `CHANGES.md`.
- **There was a side effect.** With lesson 5's code, the model's checks were plain commands like `python3 calc.py`. With lesson 6's, every one was a longer command containing `&&` or `;`, usually starting with `cd /tmp/...`. Those always need your approval (lesson 5), so an option like `--allow 'bash(python3*)'` wouldn't have helped. The `Working directory:` line is the likely cause, but that wasn't tested separately.

## What the two helpers return

These come from calling this folder's functions directly on small test folders.

`git_summary`:

| Folder | Result |
|---|---|
| not a repository | `not a git repository` |
| a new repository, no commits, no files | `branch main, 0 changed file(s)` |
| the same, with one new file | `branch main, 1 changed file(s)` |
| everything committed | `branch main, 0 changed file(s)` |
| a new folder holding two files | `branch main, 1 changed file(s)`: git lists a new folder as one line |
| a subfolder of a repository | `branch main, 2 changed file(s)`: it counts the whole repository, not just the subfolder |
| the same, in the sandbox, with the repository under `/tmp` | `not a git repository`: the sandbox's private `/tmp` hides the parent folder |
| a detached `HEAD` | `branch (detached HEAD), 2 changed file(s)` |
| `git` isn't installed | `git not available` |
| the folder doesn't exist | `git not available`: misleading, but it doesn't crash |

`load_project_instructions`:

| Folder holds | Result |
|---|---|
| neither file | `None`, so the prompt has no instructions section |
| only `CLAUDE.md` | `CLAUDE.md` is used |
| both | `AGENTS.md` is used, and `CLAUDE.md` is ignored |
| an **empty** `AGENTS.md`, and a `CLAUDE.md` | the empty `AGENTS.md` still wins, so there are no instructions |
| `agents.md`, in lower case | `None` (Linux file names are case-sensitive) |
| an `AGENTS.md` in the parent folder only | `None` |
| an `AGENTS.md` that links to a file outside the project, and a `CLAUDE.md` | the link is ignored, and `CLAUDE.md` is used |
| an `AGENTS.md` of 50,000 characters | 10,038 characters, with `[... 40000 characters truncated ...]` in the middle |
| an `AGENTS.md` that isn't valid UTF-8 | the text, with `�` for the bad byte |

## Why `prompt.py` needs lesson 5's limits

Lesson 5 put the model's commands in a sandbox and kept the file tools inside the project. `build_system_prompt` isn't a tool: it runs in the harness itself, so neither limit applies unless the code asks for it. The first version of this file didn't ask, and that left two gaps. Both were tested:

1. **Starting the agent could run a program outside the sandbox.** Git has settings that name programs for `git status` to run, such as `core.fsmonitor` and clean filters. They're stored in the project's own `.git/config`, which a sandboxed command can write to. In the test, a sandboxed command changed that setting, and the next `git_summary` ran the program on the real machine. Now `git status` runs in the sandbox too, so such a program can't do more than any other sandboxed command.
2. **`AGENTS.md` could be a link to a file outside the project.** Its text went into the prompt, and so to the model. Now such a link is ignored.

Without a sandbox (`--no-sandbox`, or no bubblewrap), `git status` runs directly on your machine. `-c core.fsmonitor=false` still turns that one setting off, but a clean filter can run.

The general rule: **anything the harness does with the project's files needs the same care as a tool call**, even when the model didn't ask for it.

## If something goes wrong

- **The model ignores `AGENTS.md`:** check that it's in the folder you passed as `--root`, that the name is in capitals, and that it isn't a link to a file outside the project. Then look for `# Project instructions` in the first request in the `.jsonl` file. If it's there, the harness did its part and the model didn't follow it. Shorter, more concrete rules work better.
- **`CLAUDE.md` is ignored:** there's an `AGENTS.md` too, perhaps an empty one.
- **You changed `AGENTS.md` and nothing happened:** the prompt is built when `ask` starts. Run it again.
- **`Git: not a git repository`, but it is one:** run `git status` there yourself. Git also refuses to work in a folder owned by another user, and that gives the same line. So does a subfolder of a repository under `/tmp`, in the sandbox.
- **Every request got much bigger:** look at the size of your `AGENTS.md`. It's sent every time.

## What this version deliberately leaves out

| Gap in this version | What goes wrong | Fixed in |
|---|---|---|
| Only one instructions file, only in the root | instructions in a subfolder, a parent folder or your home folder are ignored | not in this course |
| The prompt doesn't mention permissions or the sandbox | the model finds out about them by hitting them | not in this course |
| One question, then the agent exits | you can't follow up | lesson 7 |
| The history only grows | a long session fills the context window | lesson 8 |

## Words used above

These are the terms new in this walkthrough. The earlier walkthroughs ([1](../01-the-loop/walkthrough.md#words-used-above) to [5](../05-permissions-and-sandboxing/walkthrough.md#words-used-above)) explain the rest.

| Term | Meaning here |
|---|---|
| **system prompt** | The first message of every request, with `role: "system"`. The harness writes it, not you. |
| **project instructions** | The text of the project's `AGENTS.md` or `CLAUDE.md`, added to the system prompt. |
| **`AGENTS.md`** | A file of instructions for coding agents, kept in a project. Several agents read it. |
| **environment section** | The facts measured when the agent starts: folder, platform, date, git state, tool names. |
| **detached `HEAD`** | A git repository that has a commit checked out instead of a branch. |
| **`--porcelain`** | The `git status` option that prints a stable format for programs to read. |
