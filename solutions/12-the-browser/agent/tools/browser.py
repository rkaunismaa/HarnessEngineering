"""Browser tools: one tool per action and way of pointing, every argument required.

Which ways of pointing (``ref``, ``role``, ``at``) and which observations (``snapshot``,
``screenshot``) the model gets is a setting, so an eval can compare them.
"""
from __future__ import annotations

from .registry import Tool, ToolOutput

POINTING = {"ref": ["browser_click_ref", "browser_type_ref"],
            "role": ["browser_click_role", "browser_type_role"],
            "at": ["browser_click_at", "browser_type_at"]}
OBSERVE = {"snapshot": ["browser_snapshot"], "screenshot": ["browser_screenshot"]}
ALWAYS = ["browser_open", "browser_scroll", "browser_console"]


def _schema(**props) -> dict:
    return {"type": "object", "properties": props, "required": list(props)}


_STR = {"type": "string"}
_INT = {"type": "integer"}
_REF = {"type": "string", "description": "An element ref from the latest browser_snapshot, "
                                         "such as e12."}
_ROLE = {"type": "string", "description": "The element's ARIA role: button, link, textbox, "
                                          "checkbox, combobox, ..."}
_NAME = {"type": "string", "description": "The element's accessible name, exactly as shown "
                                          "(a button's text, a field's label)."}
_X = {"type": "integer", "description": "CSS pixels from the left of the latest "
                                        "browser_screenshot (1280 wide)."}
_Y = {"type": "integer", "description": "CSS pixels from the top of the latest "
                                        "browser_screenshot (720 high)."}


def make_browser_tools(session, pointing=("ref", "role", "at"),
                       observe=("snapshot", "screenshot")) -> list[Tool]:
    def screenshot() -> ToolOutput:
        image = session.screenshot()
        return ToolOutput(f"Took a {image.note}; it is attached below.", [image])

    every = {
        "browser_open": Tool(
            "browser_open", "Open an http or https URL in the browser.",
            _schema(url=_STR), lambda url: session.open(url)),
        "browser_scroll": Tool(
            "browser_scroll", "Scroll the page up or down by about one screen's worth.",
            _schema(direction={"type": "string", "enum": ["up", "down"]}),
            lambda direction: session.scroll(direction)),
        "browser_console": Tool(
            "browser_console", "Read the page's JavaScript console errors and uncaught "
            "exceptions since the last call.", _schema(), lambda: session.console(),
            read_only=True),
        "browser_snapshot": Tool(
            "browser_snapshot", "Read the page as an accessibility tree: one line per element, "
            "each with a ref such as [ref=e12] to pass to the *_ref tools. scope 'viewport' "
            "shows what is on screen (cheaper); 'page' shows the whole page.",
            _schema(scope={"type": "string", "enum": ["viewport", "page"]}),
            lambda scope: session.snapshot(scope), read_only=True),
        "browser_screenshot": Tool(
            "browser_screenshot", "Take a 1280x720 screenshot of what is on screen. Use it to "
            "see layout, images and anything the snapshot doesn't show, and for the "
            "coordinates the *_at tools take.", _schema(), screenshot, read_only=True),
        "browser_click_ref": Tool(
            "browser_click_ref", "Click the element with this ref from the latest "
            "browser_snapshot.", _schema(ref=_REF), lambda ref: session.click_ref(ref)),
        "browser_type_ref": Tool(
            "browser_type_ref", "Replace the text in the field with this ref from the latest "
            "browser_snapshot. For a dropdown (combobox), choose the option with this text.", _schema(ref=_REF, text=_STR),
            lambda ref, text: session.type_ref(ref, text)),
        "browser_click_role": Tool(
            "browser_click_role", "Click the element with this role and exact accessible name.",
            _schema(role=_ROLE, name=_NAME), lambda role, name: session.click_role(role, name)),
        "browser_type_role": Tool(
            "browser_type_role", "Replace the text in the field with this role and exact "
            "accessible name. For a dropdown (combobox), choose the option with this text.", _schema(role=_ROLE, name=_NAME, text=_STR),
            lambda role, name, text: session.type_role(role, name, text)),
        "browser_click_at": Tool(
            "browser_click_at", "Click at a point in the latest browser_screenshot. Clicking "
            "a dropdown lists its options instead of opening it.",
            _schema(x=_X, y=_Y), lambda x, y: session.click_at(x, y)),
        "browser_type_at": Tool(
            "browser_type_at", "Replace the text in the field at a point in the latest "
            "browser_screenshot. For a dropdown, choose the option with this text.",
            _schema(x=_X, y=_Y, text=_STR),
            lambda x, y, text: session.type_at(x, y, text)),
    }
    wanted = list(ALWAYS)
    for way in observe:
        wanted += OBSERVE[way]
    for way in pointing:
        wanted += POINTING[way]
    return [every[name] for name in every if name in wanted]
