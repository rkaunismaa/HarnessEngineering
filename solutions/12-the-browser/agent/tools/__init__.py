"""The default tool set."""
from __future__ import annotations

from typing import Callable

from ..log import RequestLog
from ..workspace import Workspace
from .browser import make_browser_tools
from .files import make_edit_file, make_list_files, make_read_file, make_search, make_write_file
from .registry import Tool, ToolRegistry
from .shell import make_bash
from .subagent import make_subagent_tool
from .todo import make_todo_write

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # permissions.py imports this package
    from ..permissions import PermissionPolicy

__all__ = ["Tool", "ToolRegistry", "make_default_tools"]


def make_default_tools(ws: Workspace, *,
                       confirm_bash: Callable[[str], bool] | None = None,
                       client=None, model: str | None = None, log: RequestLog | None = None,
                       context_window: int | None = None,
                       permissions: PermissionPolicy | None = None,
                       sampling: dict | None = None, browser=None,
                       pointing=("ref", "role", "at"),
                       observe=("snapshot", "screenshot")) -> ToolRegistry:
    """The standard tools, plus the browser tools when ``browser`` (a BrowserSession) is given
    and its allowlist isn't empty: a browser that may open nothing gets no tools."""
    registry = ToolRegistry()
    registry.register(make_read_file(ws))
    registry.register(make_list_files(ws))
    registry.register(make_search(ws))
    registry.register(make_edit_file(ws))
    registry.register(make_write_file(ws))
    registry.register(make_bash(ws, confirm_bash))
    registry.register(make_todo_write(ws))
    if browser is not None and browser.options.allow:
        for tool in make_browser_tools(browser, pointing, observe):
            registry.register(tool)
    if client is not None and model:
        registry.register(make_subagent_tool(client, model, registry, log=log,
                                             context_window=context_window,
                                             permissions=permissions, workspace=ws,
                                             sampling=sampling))
    return registry
