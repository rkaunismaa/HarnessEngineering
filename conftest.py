"""Root pytest config: choose which ``agent`` package the tests import, and gate live/sandbox tests."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent


def pytest_addoption(parser):
    parser.addoption("--impl", default=str(ROOT),
                     help="directory containing the `agent` package to test (default: repo root)")
    parser.addoption("--live", action="store_true", help="run tests that need a live model server")


def pytest_configure(config):
    config.addinivalue_line("markers", "live: needs a running model server; run with --live")
    config.addinivalue_line("markers", "sandbox: needs a usable bubblewrap (bwrap)")
    config.addinivalue_line("markers", "browser: needs Playwright with Chromium (lesson 12)")
    impl = str(Path(config.getoption("--impl")).resolve())
    for name in [m for m in sys.modules if m == "agent" or m.startswith("agent.")]:
        del sys.modules[name]
    sys.path.insert(0, impl)


# The same kind of sandbox the agent builds (lesson 5) and the capstone checker uses. Inlined:
# this file runs before --impl picks which `agent` package to import. Some hosts allow a
# plain `bwrap --ro-bind / / true` but refuse --unshare-all, so probe with the real flags.
_PROBE = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session",
          "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
          "--tmpfs", "/tmp", "--tmpfs", "/run", "--bind", "/tmp", "/tmp",
          "--unsetenv", "DBUS_SESSION_BUS_ADDRESS", "--unsetenv", "SSH_AUTH_SOCK",
          "--unsetenv", "XDG_RUNTIME_DIR", "--chdir", "/", "--", "bash", "-c", "true"]


def _bwrap_usable() -> bool:
    if not shutil.which("bwrap"):
        return False
    try:
        return subprocess.run(_PROBE, capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


_CHROMIUM_PROBE = ("from playwright.sync_api import sync_playwright\n"
                   "with sync_playwright() as p:\n    p.chromium.launch().close()\n")


def _chromium_usable() -> bool:
    """Can Playwright launch Chromium here? Probed in a subprocess, so a missing package or
    browser download can't break test collection."""
    try:
        return subprocess.run([sys.executable, "-c", _CHROMIUM_PROBE], capture_output=True,
                              timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def pytest_collection_modifyitems(config, items):
    skip_live = None if config.getoption("--live") else pytest.mark.skip(reason="needs --live")
    skip_sandbox = None
    if any("sandbox" in item.keywords for item in items) and not _bwrap_usable():
        skip_sandbox = pytest.mark.skip(reason="bubblewrap (bwrap) not usable here")
    skip_browser = None
    if any("browser" in item.keywords for item in items) and not _chromium_usable():
        skip_browser = pytest.mark.skip(reason="Playwright with Chromium not usable here "
                                        "(uv sync --group browser && uv run playwright install chromium)")
    for item in items:
        if skip_browser and "browser" in item.keywords:
            item.add_marker(skip_browser)
        if skip_live and "live" in item.keywords:
            item.add_marker(skip_live)
        if skip_sandbox and "sandbox" in item.keywords:
            item.add_marker(skip_sandbox)
