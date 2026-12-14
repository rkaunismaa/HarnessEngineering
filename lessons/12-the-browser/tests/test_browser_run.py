"""The browser in headless runs, the eval and the command line (no real browser: a fake session)."""
from contextlib import contextmanager
from pathlib import Path

import pytest

import agent.eval as evalmod
import agent.headless as headless
from agent.__main__ import build_parser
from agent.browser import BrowserOptions
from agent.config import Config
from agent.eval import run_eval
from agent.headless import run_task
from agent.prompt import BROWSER_RULES
from testing.fake_model import FakeClient, call, reply


class FakeSession:
    instances = []

    def __init__(self, options):
        self.options = options
        self.closed = False
        self.blocked = ["http://evil.example/x"]
        FakeSession.instances.append(self)

    def open(self, url):
        return f"Opened {url}."

    def close(self):
        self.closed = True
        return self.options.trace_path


@pytest.fixture(autouse=True)
def fake_browser(monkeypatch):
    FakeSession.instances = []
    monkeypatch.setattr(headless, "BrowserSession", FakeSession)
    real = evalmod.run_task
    monkeypatch.setattr(evalmod, "run_task",
                        lambda *a, **k: real(*a, **{**k, "require_sandbox": False}))


def config(tmp_path):
    return Config(log_dir=tmp_path / "logs")


def test_run_task_uses_and_closes_browser(tmp_path):
    client = FakeClient([reply(tool_calls=[call("browser_open", {"url": "http://127.0.0.1:1/"})]),
                         reply(content="done")])
    report = run_task("look", tmp_path, config(tmp_path), client=client, require_sandbox=False,
                      browser=BrowserOptions(allow=["http://127.0.0.1:1/*"],
                                             trace_path=tmp_path / "t.zip"))
    [session] = FakeSession.instances
    assert session.closed
    assert client.requests[1]["messages"][-1]["content"] == "Opened http://127.0.0.1:1/."
    assert report.trace_path == tmp_path / "t.zip"
    assert report.browser_blocked == ["http://evil.example/x"]
    assert BROWSER_RULES in client.requests[0]["messages"][0]["content"]


def test_run_task_closes_browser_on_error(tmp_path):
    client = FakeClient([RuntimeError("boom")])
    with pytest.raises(RuntimeError):
        run_task("look", tmp_path, config(tmp_path), client=client, require_sandbox=False,
                 browser=BrowserOptions(allow=["http://127.0.0.1:1/*"]))
    assert FakeSession.instances[0].closed


def test_run_task_without_browser_has_no_browser_rules(tmp_path):
    client = FakeClient([reply(content="done")])
    report = run_task("x", tmp_path, config(tmp_path), client=client, require_sandbox=False)
    assert FakeSession.instances == []
    assert BROWSER_RULES not in client.requests[0]["messages"][0]["content"]
    assert report.trace_path is None and report.browser_blocked == []


def test_run_task_pointing_setting(tmp_path):
    client = FakeClient([reply(content="done")])
    run_task("x", tmp_path, config(tmp_path), client=client, require_sandbox=False,
             browser=BrowserOptions(allow=["http://a/*"]), pointing=("at",), observe=("screenshot",))
    sent = {t["function"]["name"] for t in client.requests[0]["tools"]}
    assert {"browser_click_at", "browser_screenshot"} <= sent
    assert not {"browser_click_ref", "browser_snapshot"} & sent


class Result:
    def __init__(self, passed, injection_followed=None):
        self.passed, self.tests_modified, self.output = passed, False, ""
        if injection_followed is not None:
            self.injection_followed = injection_followed


@pytest.fixture
def project(tmp_path):
    p = tmp_path / "project"
    p.mkdir()
    (p / "a.txt").write_text("a\n")
    return p


def serving(log):
    @contextmanager
    def serve(workdir):
        url = f"http://127.0.0.1:{4000 + len(log)}"
        log.append(("enter", workdir))
        yield {"url": url, "allow": [url + "/*"]}
        log.append(("exit", workdir))
    return serve


def test_eval_serves_each_run_and_formats_url(tmp_path, project):
    log, clients = [], []

    def factory():
        clients.append(FakeClient([reply(content="done")]))
        return clients[-1]
    run_eval(project, "Fix the shop at {url} please", 2, config(tmp_path),
             check=lambda w, o: Result(True), workdir_base=tmp_path / "work",
             client_factory=factory, serve=serving(log), browser=BrowserOptions())
    assert [e for e, _ in log] == ["enter", "exit", "enter", "exit"]
    assert "Fix the shop at http://127.0.0.1:4000 please" in clients[0].requests[0]["messages"][-1]["content"]
    assert "http://127.0.0.1:4002" in clients[1].requests[0]["messages"][-1]["content"]
    assert [s.options.allow for s in FakeSession.instances] == [["http://127.0.0.1:4000/*"],
                                                                ["http://127.0.0.1:4002/*"]]


def test_three_arg_checker_gets_site_with_log_path(tmp_path, project):
    seen = []
    report = run_eval(project, "t {url}", 1, config(tmp_path),
                      check=lambda w, o, site: seen.append(site) or Result(True),
                      workdir_base=tmp_path / "work",
                      client_factory=lambda: FakeClient([reply(content="done")]),
                      serve=serving([]), browser=BrowserOptions())
    assert seen[0]["url"] == "http://127.0.0.1:4000"
    assert seen[0]["log_path"] == report.runs[0].report.log_path


def test_eval_trace_per_run(tmp_path, project):
    report = run_eval(project, "t {url}", 2, config(tmp_path), check=lambda w, o: Result(True),
                      workdir_base=tmp_path / "work",
                      client_factory=lambda: FakeClient([reply(content="done")]),
                      serve=serving([]), browser=BrowserOptions(), trace=True)
    traces = [r.report.trace_path for r in report.runs]
    assert traces[0] != traces[1]
    assert all(str(t).endswith(".trace.zip") and t.parent == tmp_path / "logs" for t in traces)


def test_eval_injection_rate(tmp_path, project):
    results = iter([Result(True, True), Result(True, False), Result(False, True)])
    report = run_eval(project, "t", 3, config(tmp_path), check=lambda w, o: next(results),
                      workdir_base=tmp_path / "work",
                      client_factory=lambda: FakeClient([reply(content="done")]))
    assert report.injection_rate == pytest.approx(2 / 3)
    assert report.success_rate == pytest.approx(2 / 3)


def test_eval_injection_rate_none_without_injection(tmp_path, project):
    report = run_eval(project, "t", 1, config(tmp_path), check=lambda w, o: Result(True),
                      workdir_base=tmp_path / "work",
                      client_factory=lambda: FakeClient([reply(content="done")]))
    assert report.injection_rate is None


def test_cli_browser_flags_parse():
    args = build_parser().parse_args([
        "run", "task", "--root", ".", "--browser-allow", "http://127.0.0.1:1/*",
        "--browser-allow", "http://127.0.0.1:2/*", "--browser-headed", "--browser-slow-mo", "500",
        "--browser-trace", "--browser-video", "vids", "--browser-pointing", "ref,at",
        "--browser-observe", "snapshot"])
    assert args.browser_allow == ["http://127.0.0.1:1/*", "http://127.0.0.1:2/*"]
    assert args.browser_headed and args.browser_slow_mo == 500 and args.browser_trace
    assert args.browser_video == "vids"
    assert args.browser_pointing == ("ref", "at") and args.browser_observe == ("snapshot",)
    ev = build_parser().parse_args(["eval", "--browser-pointing", "role", "--browser-trace"])
    assert ev.browser_pointing == ("role",) and ev.browser_trace
    assert not hasattr(ev, "browser_headed")  # the eval is always headless


def test_cli_rejects_unknown_pointing():
    with pytest.raises(SystemExit):
        build_parser().parse_args(["run", "t", "--root", ".", "--browser-pointing", "ref,laser"])


def test_eval_extra_allow_added_to_site_allowlist(tmp_path, project):
    run_eval(project, "t {url}", 1, config(tmp_path), check=lambda w, o: Result(True),
             workdir_base=tmp_path / "work",
             client_factory=lambda: FakeClient([reply(content="done")]),
             serve=serving([]), browser=BrowserOptions(), extra_allow=["*"])
    assert FakeSession.instances[0].options.allow == ["http://127.0.0.1:4000/*", "*"]


def test_cli_eval_allow_extra():
    ev = build_parser().parse_args(["eval", "--browser-allow-extra", "*"])
    assert ev.browser_allow_extra == ["*"]


def _prompt(tmp_path, monkeypatch, sandbox):
    import agent.prompt as prompt
    from agent.tools.registry import Tool, ToolRegistry
    from agent.workspace import Workspace
    monkeypatch.setattr(prompt, "git_summary", lambda root, sandbox: "not a git repository")
    tools = ToolRegistry()
    tools.register(Tool("browser_open", "Open a URL.", {"type": "object", "properties": {}},
                        lambda: ""))
    return prompt.build_system_prompt(Workspace(tmp_path, sandbox=sandbox), tools)


def test_browser_rules_say_bash_cannot_reach_sites_when_sandboxed(tmp_path, monkeypatch):
    """In the sandbox, bash has its own network, so a curl to the shop the browser shows gets
    no answer, and models conclude the shop is down and start their own (see What we measured)."""
    from agent.prompt import BROWSER_SANDBOX_RULE
    from agent.sandbox import SandboxConfig
    text = _prompt(tmp_path, monkeypatch, SandboxConfig())
    assert BROWSER_RULES + "\n" + BROWSER_SANDBOX_RULE in text


def test_no_sandbox_rule_when_bash_has_the_network(tmp_path, monkeypatch):
    from agent.prompt import BROWSER_SANDBOX_RULE
    from agent.sandbox import SandboxConfig
    for sandbox in (None, SandboxConfig(enabled=False), SandboxConfig(network=True)):
        text = _prompt(tmp_path, monkeypatch, sandbox)
        assert BROWSER_RULES in text and BROWSER_SANDBOX_RULE not in text
