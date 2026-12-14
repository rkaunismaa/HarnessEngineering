"""The browser: one headless Chromium page that lives across tool calls.

Playwright is imported only when the session starts, so the rest of the agent works without it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urljoin

from .tools.registry import Image
from .urls import check_url, normalize_url, url_allowed

VIEWPORT = {"width": 1280, "height": 720}
SNAPSHOT_LIMIT = 20_000
NAVIGATION_TIMEOUT_MS = 15_000
STALE_REF = ("Error: ref '{ref}' is not on the current page. Refs come from the latest "
             "browser_snapshot and stop working when the page changes; take a new snapshot.")
MARKER_ID = "__harness_marker"
MAX_REDIRECTS = 10

_REF = re.compile(r"\[ref=([^\]]+)\]")
_BOX = re.compile(r" \[box=(-?\d+),(-?\d+),(\d+),(\d+)\]")
# Chromium logs this for every request the route handler aborts; `blocked` reports those already.
_BLOCKED_NOISE = "net::ERR_BLOCKED_BY_CLIENT"


@dataclass
class BrowserOptions:
    allow: list[str] = field(default_factory=list)  # URL patterns; empty: no browser at all
    headed: bool = False  # show the window, and outline each target before acting on it
    slow_mo_ms: int = 0  # pause before each browser action, so a person can follow along
    trace_path: Path | None = None  # write a Playwright trace here when the session closes
    video_dir: Path | None = None  # record a .webm of the session here
    action_timeout_ms: int = 5_000


class BrowserSession:
    def __init__(self, options: BrowserOptions):
        self.options = options
        self.blocked: list[str] = []  # every request the allowlist stopped, in order
        self._show_aids = options.headed
        self._pw = self._browser = self._context = self._page = None
        self._refs: set[str] = set()  # the refs the latest snapshot showed
        self._console: list[str] = []  # console errors not yet read with console()
        self._unreported_errors = 0  # console errors no action result has mentioned yet
        self._unreported_blocked: list[str] = []
        self._closed = False

    # --- lifecycle ---------------------------------------------------------------------

    @property
    def started(self) -> bool:
        return self._page is not None

    def _start(self) -> None:
        if self._page is not None:
            return
        from playwright.sync_api import sync_playwright
        o = self.options
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=not o.headed, slow_mo=o.slow_mo_ms)
        kwargs = {"viewport": VIEWPORT}
        if o.video_dir:
            kwargs.update(record_video_dir=str(o.video_dir), record_video_size=VIEWPORT)
        self._context = self._browser.new_context(**kwargs)
        self._context.set_default_timeout(o.action_timeout_ms)
        self._context.set_default_navigation_timeout(NAVIGATION_TIMEOUT_MS)
        self._context.route("**/*", self._route)
        self._context.route_web_socket(re.compile(".*"), self._route_web_socket)
        if o.trace_path:
            self._context.tracing.start(screenshots=True, snapshots=True)
        self._context.on("page", self._adopt)
        self._adopt(self._context.new_page())

    def _adopt(self, page) -> None:
        """Make ``page`` the current one (a link with target=_blank opens a new page). The first
        page arrives twice (``new_page`` returns it and fires the context's ``page`` event);
        listening to it twice would report every console error twice."""
        if page is self._page:
            return
        self._page = page
        self._refs = set()
        page.on("framenavigated", lambda frame: frame == page.main_frame and self._refs.clear())
        page.on("console", self._on_console)
        page.on("pageerror", lambda err: self._add_console(f"Uncaught error: {err}"))

    def close(self) -> Path | None:
        """Close everything; return the trace path if a trace was written. Safe to call twice."""
        if self._closed or self._pw is None:
            self._closed = True
            return None
        self._closed = True
        trace = self.options.trace_path if self._context is not None else None
        try:
            if trace:
                Path(trace).parent.mkdir(parents=True, exist_ok=True)
                self._context.tracing.stop(path=str(trace))
            if self._context is not None:
                self._context.close()
            if self._browser is not None:
                self._browser.close()
        finally:
            self._pw.stop()
        return Path(trace) if trace else None

    # --- what the browser lets through -------------------------------------------------

    def _block(self, url: str) -> None:
        self.blocked.append(url)
        self._unreported_blocked.append(url)

    def _route(self, route) -> None:
        """Every HTTP request the page makes comes through here, but only the first address of
        a redirect chain does: Chromium follows redirects without asking again. So an allowed
        request is fetched here without following redirects, and each hop of the chain is
        checked before the page gets the response. One hop that isn't allowed blocks the
        whole request."""
        url = route.request.url
        if not url_allowed(url, self.options.allow):
            self._block(url)
            route.abort("blockedbyclient")
            return
        try:
            response = route.fetch(max_redirects=0)
            hop, hop_url = response, url
            for _ in range(MAX_REDIRECTS):
                location = hop.headers.get("location") if 300 <= hop.status < 400 else None
                if not location:
                    break
                hop_url = urljoin(hop_url, location)
                if not url_allowed(hop_url, self.options.allow):
                    self._block(hop_url)
                    route.abort("blockedbyclient")
                    return
                keep_method = hop.status in (307, 308)
                hop = route.fetch(url=hop_url, max_redirects=0,
                                  **({} if keep_method else {"method": "GET", "post_data": b""}))
        except Exception:
            route.abort("failed")
            return
        route.fulfill(response=response)

    def _route_web_socket(self, ws) -> None:
        """WebSockets don't go through ``_route``. An allowed one is connected to its server;
        any other is closed without ever reaching the network."""
        if url_allowed(ws.url, self.options.allow):
            ws.connect_to_server()
        else:
            self._block(ws.url)
            ws.close()

    def _on_console(self, msg) -> None:
        if msg.type == "error" and _BLOCKED_NOISE not in msg.text:
            self._add_console(f"console.error: {msg.text}")

    def _add_console(self, line: str) -> None:
        self._console.append(line)
        self._unreported_errors += 1

    # --- results -----------------------------------------------------------------------

    def _page_line(self) -> str:
        try:
            title = self._page.title()
        except Exception:
            title = "?"
        return f"Page: {title} ({self._page.url})"

    def _result(self, what: str) -> str:
        """One line saying what happened and where we are, plus anything new to know."""
        self._settle()
        lines = [f"{what}. {self._page_line()}"]
        if self._unreported_errors:
            lines.append(f"{self._unreported_errors} new console error"
                         f"{'s' if self._unreported_errors > 1 else ''}; "
                         "call browser_console to read them.")
            self._unreported_errors = 0
        if self._unreported_blocked:
            lines.append("Blocked (not on the browser allowlist): "
                         + ", ".join(self._unreported_blocked))
            self._unreported_blocked = []
        return "\n".join(lines)

    def _settle(self) -> None:
        """Give a click's consequences (a navigation, a script) a moment to happen."""
        try:
            self._page.wait_for_load_state("load", timeout=NAVIGATION_TIMEOUT_MS)
        except Exception:
            pass
        self._page.wait_for_timeout(100)

    def _error(self, what: str, exc: Exception) -> str:
        first = str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
        return f"Error: could not {what}: {first}"

    # --- the watching aids (headed mode); never visible to the model ------------------

    def _highlight(self, locator) -> None:
        if self._show_aids:
            try:
                locator.highlight()
            except Exception:
                pass

    def _mark(self, x: int, y: int) -> None:
        if self._show_aids:
            self._page.evaluate(
                """([id, x, y]) => { let m = document.getElementById(id);
                   if (!m) { m = document.createElement('div'); m.id = id;
                     m.setAttribute('aria-hidden', 'true');
                     m.style.cssText = 'position:fixed;width:16px;height:16px;margin:-8px 0 0 -8px;'
                       + 'border:3px solid red;border-radius:50%;pointer-events:none;z-index:2147483647';
                     document.documentElement.appendChild(m); }
                   m.style.left = x + 'px'; m.style.top = y + 'px'; }""", [MARKER_ID, x, y])

    def _clear_aids(self) -> None:
        """Remove the outline and the marker before the model looks at the page."""
        if not self._show_aids:
            return
        try:
            self._page.hide_highlight()
            self._page.evaluate("id => document.getElementById(id)?.remove()", MARKER_ID)
        except Exception:
            pass

    # --- tools -------------------------------------------------------------------------

    def open(self, url: str) -> str:
        error = check_url(url)
        if error:
            return error
        url = normalize_url(url)
        if not url_allowed(url, self.options.allow):
            return (f"Error: {url} is not on the browser allowlist "
                    f"({', '.join(self.options.allow) or 'empty'}).")
        self._start()
        try:
            self._page.goto(url)
        except Exception as exc:
            return self._error(f"open {url}", exc)
        return self._result(f"Opened {url}")

    def snapshot(self, scope: str = "viewport") -> str:
        """The page's accessibility tree as text, each element with a ref. ``viewport``: only
        what is on screen. ``page``: everything. Cut at ``SNAPSHOT_LIMIT`` characters."""
        self._start()
        self._clear_aids()
        if scope == "page":
            tree = self._page.aria_snapshot(mode="ai")
        else:
            tree = self._viewport_tree()
        text = f"{self._page_line()}\n{tree}"
        if len(text) > SNAPSHOT_LIMIT:
            note = (f"\n[snapshot cut at {SNAPSHOT_LIMIT:,} of {len(text):,} characters; "
                    "use browser_scroll and a viewport snapshot to see the rest]")
            text = text[:text.rfind("\n", 0, SNAPSHOT_LIMIT - len(note))] + note
        self._refs = set(_REF.findall(text))
        return text

    def _viewport_tree(self) -> str:
        """The snapshot with boxes, keeping elements that overlap the viewport (a line without a
        box, such as a link's /url, belongs to the element above it); boxes removed."""
        kept, keep = [], False
        w, h = VIEWPORT["width"], VIEWPORT["height"]
        for line in self._page.aria_snapshot(mode="ai", boxes=True).splitlines():
            m = _BOX.search(line)
            if m:
                x, y, bw, bh = map(int, m.groups())
                keep = bw > 0 and bh > 0 and y < h and y + bh > 0 and x < w and x + bw > 0
            if keep:
                kept.append(_BOX.sub("", line))
        return "\n".join(kept)

    def screenshot(self) -> Image:
        self._start()
        self._clear_aids()
        data = self._page.screenshot(type="jpeg", quality=80)
        return Image(data, "image/jpeg",
                     f"screenshot of {self._page.url}, {VIEWPORT['width']}x{VIEWPORT['height']}")

    def _fill(self, locator, text: str) -> None:
        """Put ``text`` in a field. For a dropdown (<select>), ``fill`` doesn't work: choose the
        option whose visible text (or value) is ``text`` instead, as Anthropic's form_input
        does. An option that doesn't exist fails at once, naming the ones that do."""
        options = locator.evaluate(
            "e => e.tagName === 'SELECT' ? [...e.options].map(o => [o.text, o.value]) : null")
        if options is None:
            locator.fill(text)
            return
        for label, value in options:
            if text in (label, value):
                locator.select_option(value=value)
                return
        raise ValueError(f"no option '{text}' in this dropdown; its options are: "
                         + ", ".join(label for label, _ in options))

    def _ref_locator(self, ref: str):
        if ref not in self._refs:
            return None
        return self._page.locator(f"aria-ref={ref}")

    def click_ref(self, ref: str) -> str:
        self._start()
        loc = self._ref_locator(ref)
        if loc is None:
            return STALE_REF.format(ref=ref)
        self._highlight(loc)
        try:
            loc.click()
        except Exception as exc:
            return self._error(f"click {ref}", exc)
        return self._result(f"Clicked {ref}")

    def type_ref(self, ref: str, text: str) -> str:
        self._start()
        loc = self._ref_locator(ref)
        if loc is None:
            return STALE_REF.format(ref=ref)
        self._highlight(loc)
        try:
            self._fill(loc, text)
        except Exception as exc:
            return self._error(f"type into {ref}", exc)
        return self._result(f"Typed into {ref}")

    def click_role(self, role: str, name: str) -> str:
        self._start()
        loc = self._page.get_by_role(role, name=name, exact=True)
        self._highlight(loc)
        try:
            loc.click()
        except Exception as exc:
            return self._error(f"click {role} '{name}'", exc)
        return self._result(f"Clicked {role} '{name}'")

    def type_role(self, role: str, name: str, text: str) -> str:
        self._start()
        loc = self._page.get_by_role(role, name=name, exact=True)
        self._highlight(loc)
        try:
            self._fill(loc, text)
        except Exception as exc:
            return self._error(f"type into {role} '{name}'", exc)
        return self._result(f"Typed into {role} '{name}'")

    def _dropdown_at(self, x: int, y: int):
        """The <select> under the point, or None. (The marker ring has pointer-events: none,
        so elementFromPoint looks through it.)"""
        return self._page.evaluate_handle(
            "([x, y]) => document.elementFromPoint(x, y)?.closest('select') ?? null",
            [x, y]).as_element()

    def _focused_field(self):
        """The focused element if typing should replace its text (a text field, a text area,
        an editable element), else None."""
        return self._page.evaluate_handle(
            """() => { const e = document.activeElement;
                 const notText = ['checkbox', 'radio', 'button', 'submit', 'reset', 'file',
                                  'image', 'range', 'color', 'hidden'];
                 const text = e && (e.isContentEditable || e.tagName === 'TEXTAREA'
                   || (e.tagName === 'INPUT' && !notText.includes(e.type)));
                 return text ? e : null; }""").as_element()

    def click_at(self, x: int, y: int) -> str:
        """A click on a dropdown doesn't open it: its open list is a separate popup that a
        mouse click on the page can't reach, so the result lists the options instead."""
        self._start()
        self._mark(x, y)
        try:
            dropdown = self._dropdown_at(x, y)
            if dropdown is not None:
                dropdown.focus()
                options = dropdown.evaluate("e => [...e.options].map(o => o.text)")
                return self._result(
                    f"Clicked a dropdown at ({x}, {y}); its list isn't shown. Its options: "
                    f"{', '.join(options)}. To choose one, call browser_type_at at this point "
                    "with the option's text")
            self._page.mouse.click(x, y)
        except Exception as exc:
            return self._error(f"click at ({x}, {y})", exc)
        return self._result(f"Clicked at ({x}, {y})")

    def type_at(self, x: int, y: int, text: str) -> str:
        """Like type_ref: replace a field's text, or choose a dropdown's option. Anything else
        that takes typing (a canvas, a custom widget) gets the keystrokes after the click."""
        self._start()
        self._mark(x, y)
        try:
            dropdown = self._dropdown_at(x, y)
            if dropdown is not None:
                self._fill(dropdown, text)
            else:
                self._page.mouse.click(x, y)
                field = self._focused_field()
                if field is not None:
                    self._fill(field, text)
                else:
                    self._page.keyboard.type(text)
        except Exception as exc:
            return self._error(f"type at ({x}, {y})", exc)
        return self._result(f"Typed at ({x}, {y})")

    def scroll(self, direction: str) -> str:
        self._start()
        self._page.mouse.wheel(0, 600 if direction == "down" else -600)
        self._page.wait_for_timeout(200)
        return self._result(f"Scrolled {direction}")

    def console(self) -> str:
        """Console errors and uncaught exceptions since the last call."""
        lines, self._console = self._console, []
        self._unreported_errors = 0
        return "\n".join(lines) if lines else "No new console errors."
