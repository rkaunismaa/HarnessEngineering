"""The browser tools: which ones exist for each setting, and what they pass to the session."""
import json
from types import SimpleNamespace

from agent.loop import Agent
from agent.tools import make_default_tools
from agent.tools.browser import ALWAYS, OBSERVE, POINTING, make_browser_tools
from agent.tools.registry import Image
from agent.workspace import Workspace
from testing.fake_model import FakeClient, call, reply


class FakeSession:
    """Stands in for BrowserSession: records calls, returns fixed text."""

    def __init__(self, allow=("http://127.0.0.1:1/*",)):
        self.options = SimpleNamespace(allow=list(allow))
        self.calls = []

    def __getattr__(self, name):
        def method(*args):
            self.calls.append((name, args))
            if name == "screenshot":
                return Image(b"\xff\xd8", "image/jpeg", "screenshot of x, 1280x720")
            return f"{name} done"
        return method


def names(tools):
    return [t.name for t in tools]


def test_pointing_and_observe_constants():
    assert POINTING == {"ref": ["browser_click_ref", "browser_type_ref"],
                        "role": ["browser_click_role", "browser_type_role"],
                        "at": ["browser_click_at", "browser_type_at"]}
    assert OBSERVE == {"snapshot": ["browser_snapshot"], "screenshot": ["browser_screenshot"]}
    assert ALWAYS == ["browser_open", "browser_scroll", "browser_console"]


def test_tool_names_per_pointing():
    tools = make_browser_tools(FakeSession(), pointing=("ref",))
    assert sorted(names(tools)) == sorted(ALWAYS + ["browser_snapshot", "browser_screenshot",
                                                    "browser_click_ref", "browser_type_ref"])


def test_observe_setting():
    tools = make_browser_tools(FakeSession(), pointing=("at",), observe=("screenshot",))
    assert "browser_snapshot" not in names(tools) and "browser_screenshot" in names(tools)


def test_default_has_everything():
    every = ALWAYS + [n for v in POINTING.values() for n in v] + [n for v in OBSERVE.values() for n in v]
    assert sorted(names(make_browser_tools(FakeSession()))) == sorted(every)


def test_all_arguments_required():
    for tool in make_browser_tools(FakeSession()):
        props = tool.parameters.get("properties", {})
        assert sorted(tool.parameters.get("required", [])) == sorted(props), tool.name


def test_read_only_tools():
    ro = {t.name for t in make_browser_tools(FakeSession()) if t.read_only}
    assert ro == {"browser_snapshot", "browser_screenshot", "browser_console"}


def test_tools_call_the_session():
    session = FakeSession()
    tools = {t.name: t for t in make_browser_tools(session)}
    assert tools["browser_click_at"].fn(x=3, y=4) == "click_at done"
    assert tools["browser_type_role"].fn(role="textbox", name="Qty", text="2") == "type_role done"
    assert tools["browser_snapshot"].fn(scope="page") == "snapshot done"
    assert session.calls[:3] == [("click_at", (3, 4)), ("type_role", ("textbox", "Qty", "2")),
                                 ("snapshot", ("page",))]


def test_screenshot_tool_returns_image():
    out = {t.name: t for t in make_browser_tools(FakeSession())}["browser_screenshot"].fn()
    assert out.images[0].mime == "image/jpeg" and "1280x720" in out.text


def test_default_tools_include_browser_only_with_allowlist(tmp_path):
    ws = Workspace(tmp_path)
    assert "browser_open" in make_default_tools(ws, browser=FakeSession()).names()
    assert "browser_open" not in make_default_tools(ws, browser=FakeSession(allow=())).names()
    assert "browser_open" not in make_default_tools(ws).names()


def test_unregistered_tool_is_unknown(tmp_path):
    tools = make_default_tools(Workspace(tmp_path), browser=FakeSession(), pointing=("ref",))
    client = FakeClient([reply(tool_calls=[call("browser_click_at", {"x": 1, "y": 2})]),
                         reply(content="ok")])
    Agent(client, "m", tools).run("go")
    result = client.requests[1]["messages"][-1]["content"]
    assert result.startswith("Error: unknown tool 'browser_click_at'")
    sent = [t["function"]["name"] for t in client.requests[0]["tools"]]
    assert "browser_click_at" not in sent and "browser_click_ref" in sent
