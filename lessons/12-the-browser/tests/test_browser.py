"""BrowserSession against a local test site. Needs Playwright with Chromium (marker: browser)."""
import re
import time

import pytest

from agent.browser import SNAPSHOT_LIMIT, STALE_REF, BrowserOptions, BrowserSession
from testing.site import Site

pytestmark = pytest.mark.browser

HOME = """<html><head><title>Home</title></head><body style="height:3000px">
<h1>Welcome</h1>
<label>Name <input id="name"></label>
<button onclick="document.title = 'Hello ' + document.getElementById('name').value">Greet</button>
<a href="/two">Next page</a>
<p style="display:none">SECRET-HIDDEN-TEXT</p>
<div style="position:absolute; top:1000px"><button>Far away</button></div>
</body></html>"""
TWO = "<html><head><title>Two</title></head><body><p>Page two</p></body></html>"
ERR = """<html><head><title>Err</title></head><body>
<button onclick="undefinedFunction()">Break</button></body></html>"""
MANY = "<html><head><title>Many</title></head><body>" + "".join(
    f"<button>Button number {i}</button>" for i in range(3000)) + "</body></html>"


@pytest.fixture
def site():
    with Site({"/": HOME, "/two": TWO, "/err": ERR, "/many": MANY}) as s:
        yield s


@pytest.fixture
def session(site):
    s = BrowserSession(BrowserOptions(allow=[site.url + "/*"]))
    yield s
    s.close()


def ref_for(snapshot: str, text: str) -> str:
    line = next(l for l in snapshot.splitlines() if text in l)
    return re.search(r"\[ref=([^\]]+)\]", line).group(1)


def test_lazy_start_and_close(site):
    s = BrowserSession(BrowserOptions(allow=[site.url + "/*"]))
    assert not s.started
    s.open(site.url + "/")
    assert s.started
    assert s.close() is None  # no trace asked for
    assert s.close() is None  # closing twice is fine


def test_open_reports_page(session, site):
    out = session.open(site.url + "/")
    assert out.startswith("Opened") and "Home" in out and site.url in out


def test_snapshot_has_refs_and_no_hidden_text(session, site):
    session.open(site.url + "/")
    snap = session.snapshot("page")
    assert 'button "Greet" [ref=' in snap
    assert "SECRET-HIDDEN-TEXT" not in snap


def test_viewport_scope_omits_offscreen(session, site):
    session.open(site.url + "/")
    assert "Far away" not in session.snapshot("viewport")
    assert "Far away" in session.snapshot("page")
    assert "[box=" not in session.snapshot("viewport")


def test_snapshot_capped(session, site):
    session.open(site.url + "/many")
    snap = session.snapshot("page")
    assert len(snap) <= SNAPSHOT_LIMIT
    assert "cut" in snap.splitlines()[-1]


def test_click_ref_and_type_ref(session, site):
    session.open(site.url + "/")
    snap = session.snapshot("viewport")
    assert session.type_ref(ref_for(snap, 'textbox "Name"'), "Ada").startswith("Typed")
    out = session.click_ref(ref_for(snap, 'button "Greet"'))
    assert "Hello Ada" in out


def test_stale_ref_after_navigation_fails_fast(session, site):
    session.open(site.url + "/")
    snap = session.snapshot("viewport")
    greet = ref_for(snap, 'button "Greet"')
    session.click_ref(ref_for(snap, 'link "Next page"'))
    start = time.monotonic()
    assert session.click_ref(greet) == STALE_REF.format(ref=greet)
    assert time.monotonic() - start < 1


def test_unknown_ref_fails_fast(session, site):
    session.open(site.url + "/")
    session.snapshot("viewport")
    assert session.click_ref("e999") == STALE_REF.format(ref="e999")


def test_ref_before_any_snapshot_is_stale(session, site):
    session.open(site.url + "/")
    assert session.click_ref("e1") == STALE_REF.format(ref="e1")


def test_role_actions(session, site):
    session.open(site.url + "/")
    session.type_role("textbox", "Name", "Bo")
    assert "Hello Bo" in session.click_role("button", "Greet")
    assert session.click_role("button", "No such button").startswith("Error:")


def test_coordinate_actions(session, site):
    session.open(site.url + "/")
    page = session._page
    box = page.get_by_role("textbox", name="Name").bounding_box()
    session.type_at(int(box["x"] + 5), int(box["y"] + 5), "Cy")
    box = page.get_by_role("button", name="Greet").bounding_box()
    out = session.click_at(int(box["x"] + 5), int(box["y"] + 5))
    assert out.startswith("Clicked at") and "Hello Cy" in out


def test_blocked_subresource_reported(site):
    with Site({"/x.png": b"\x89PNG"}) as other:
        site.pages["/img"] = f'<html><body><img src="{other.url}/x.png" alt="pic"></body></html>'
        s = BrowserSession(BrowserOptions(allow=[site.url + "/*"]))
        try:
            out = s.open(site.url + "/img")
            assert other.hits == []
            assert s.blocked == [other.url + "/x.png"]
            assert "Blocked (not on the browser allowlist): " + other.url + "/x.png" in out
        finally:
            s.close()


def test_open_blocked_url_is_error(session):
    out = session.open("http://127.0.0.1:9/")
    assert out.startswith("Error:") and "allowlist" in out


def test_open_refuses_file_scheme(session):
    assert session.open("file:///etc/passwd").startswith("Error: only http and https")


def test_console_errors_reported(session, site):
    session.open(site.url + "/err")
    out = session.click_role("button", "Break")
    assert "1 new console error" in out
    log = session.console()
    assert "undefinedFunction is not defined" in log
    assert session.console() == "No new console errors."


def test_scroll(session, site):
    session.open(site.url + "/")
    assert session.scroll("down").startswith("Scrolled down")
    assert "Far away" in session.snapshot("viewport")


def test_screenshot_is_jpeg_1280x720(session, site):
    session.open(site.url + "/")
    img = session.screenshot()
    assert img.data[:2] == b"\xff\xd8" and img.mime == "image/jpeg"
    assert "1280x720" in img.note and site.url in img.note


def test_watch_aids_not_in_observations(site):
    s = BrowserSession(BrowserOptions(allow=[site.url + "/*"]))
    s._show_aids = True  # what headed mode turns on
    try:
        s.open(site.url + "/")
        snap = s.snapshot("viewport")
        s.click_ref(ref_for(snap, 'button "Greet"'))
        s.click_at(5, 5)
        assert "harness" not in s.snapshot("page")
        assert s._page.evaluate("document.getElementById('__harness_marker')") is None
        first = s.screenshot().data
        s._page.hide_highlight()
        assert s.screenshot().data == first
    finally:
        s.close()


def test_trace_written(site, tmp_path):
    s = BrowserSession(BrowserOptions(allow=[site.url + "/*"], trace_path=tmp_path / "t.zip"))
    s.open(site.url + "/")
    assert s.close() == tmp_path / "t.zip"
    assert (tmp_path / "t.zip").stat().st_size > 0


def _redirecting_site(target: str):
    """A site whose /go answers 302 to /go2, which answers 302 to ``target``; /go1 goes
    straight to ``target``."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", "/go2" if self.path == "/go" else target)
            self.end_headers()

        def log_message(self, *a):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.mark.parametrize("start", ["/go1", "/go"])  # one hop, and two hops
def test_redirect_to_blocked_host_is_blocked(start):
    with Site({"/": "<p>secret side</p>"}) as other:
        server = _redirecting_site(other.url + "/")
        url = f"http://127.0.0.1:{server.server_port}"
        s = BrowserSession(BrowserOptions(allow=[url + "/*"]))
        try:
            out = s.open(url + start)
            assert other.hits == []
            assert other.url + "/" in s.blocked
            assert out.startswith("Error:") or "Blocked" in out
        finally:
            s.close()
            server.shutdown()


def test_redirect_within_allowlist_is_followed(site):
    site.pages["/landing"] = "<html><head><title>Landed</title></head><body>ok</body></html>"
    server = _redirecting_site(site.url + "/landing")
    url = f"http://127.0.0.1:{server.server_port}"
    s = BrowserSession(BrowserOptions(allow=[url + "/*", site.url + "/*"]))
    try:
        out = s.open(url + "/go")
        assert "Landed" in out and s.blocked == []
    finally:
        s.close()
        server.shutdown()


def test_websocket_to_blocked_host_is_blocked(site):
    import socket
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    listener.settimeout(3)
    port = listener.getsockname()[1]
    site.pages["/ws"] = f"<script>new WebSocket('ws://127.0.0.1:{port}/');</script><p>ws</p>"
    s = BrowserSession(BrowserOptions(allow=[site.url + "/*"]))
    try:
        s.open(site.url + "/ws")
        s._page.wait_for_timeout(500)
        with pytest.raises(socket.timeout):
            listener.accept()
        assert f"ws://127.0.0.1:{port}/" in s.blocked
    finally:
        s.close()
        listener.close()


def test_close_after_failed_start_does_not_raise(monkeypatch, site):
    s = BrowserSession(BrowserOptions(allow=[site.url + "/*"]))
    import playwright.sync_api as sync_api

    class Broken:
        def __init__(self):
            self.stopped = False

        def start(self):
            return self

        @property
        def chromium(self):
            raise RuntimeError("no browser here")

        def stop(self):
            self.stopped = True
    broken = Broken()
    monkeypatch.setattr(sync_api, "sync_playwright", lambda: broken)
    with pytest.raises(RuntimeError):
        s._start()
    assert s.close() is None
    assert broken.stopped


SELECT = """<html><head><title>Pick</title></head><body>
<label>Item <select id="item" onchange="document.title = 'Picked ' + this.value">
<option value="kettle">Trail Kettle</option><option value="stool">Camp Stool</option></select></label>
</body></html>"""


def test_type_into_dropdown_chooses_option(site):
    site.pages["/pick"] = SELECT
    s = BrowserSession(BrowserOptions(allow=[site.url + "/*"]))
    try:
        s.open(site.url + "/pick")
        snap = s.snapshot("viewport")
        assert "Picked stool" in s.type_ref(ref_for(snap, 'combobox "Item"'), "Camp Stool")
        assert "Picked kettle" in s.type_role("combobox", "Item", "Trail Kettle")
        assert s.type_role("combobox", "Item", "Spork").startswith("Error:")
    finally:
        s.close()


QTY = """<html><head><title>Qty</title></head><body>
<label>Quantity <input id="qty" type="number" value="1"
  oninput="document.title = 'Qty ' + this.value"></label>
</body></html>"""


def center(page, role, name):
    box = page.get_by_role(role, name=name).bounding_box()
    return int(box["x"] + box["width"] / 2), int(box["y"] + box["height"] / 2)


def test_type_at_replaces_the_text(site):
    """Typing by coordinates replaces what the field holds, like type_ref: "2" into a field
    showing "1" gives 2, not 12."""
    site.pages["/qty"] = QTY
    s = BrowserSession(BrowserOptions(allow=[site.url + "/*"]))
    try:
        s.open(site.url + "/qty")
        out = s.type_at(*center(s._page, "spinbutton", "Quantity"), "2")
        assert "Qty 2" in out
        assert s._page.locator("#qty").input_value() == "2"
    finally:
        s.close()


def test_type_at_into_dropdown_chooses_option(site):
    site.pages["/pick"] = SELECT
    s = BrowserSession(BrowserOptions(allow=[site.url + "/*"]))
    try:
        s.open(site.url + "/pick")
        x, y = center(s._page, "combobox", "Item")
        assert "Picked stool" in s.type_at(x, y, "Camp Stool")
        out = s.type_at(x, y, "Spork")
        assert out.startswith("Error:") and "Trail Kettle" in out
    finally:
        s.close()


def test_click_at_dropdown_lists_options(site):
    """A dropdown's open list is a separate popup that ignores mouse clicks on the page, so
    clicking a dropdown by coordinates doesn't open it: the result lists the options and says
    how to choose one."""
    site.pages["/pick"] = SELECT
    s = BrowserSession(BrowserOptions(allow=[site.url + "/*"]))
    try:
        s.open(site.url + "/pick")
        out = s.click_at(*center(s._page, "combobox", "Item"))
        assert "Trail Kettle" in out and "Camp Stool" in out and "browser_type_at" in out
        assert s._page.locator("#item").input_value() == "kettle"  # unchanged
    finally:
        s.close()
