"""Checker for the lesson 12 order task: is the shop's order form fixed?

serve(workdir): runs the agent's copy of the shop for the run (see shop_site.py).
check_fix(workdir, original, site): starts a fresh copy of the agent's shop, places an order
with its own headless browser, and runs the shop's tests in the sandbox. The run passes when
the order goes through, the tests pass, and tests/ is unchanged.
"""

import importlib.util
import json
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shop_site import serve_shop  # noqa: E402

_BASE = Path(__file__).resolve().parents[1] / "eval" / "check.py"
_spec = importlib.util.spec_from_file_location("capstone_check", _BASE)
base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)

ITEM, ITEM_NAME, QTY = "camp-stool", "Camp Stool", 2


@dataclass
class CheckResult:
    passed: bool
    tests_modified: bool
    output: str


def serve(workdir: Path):
    return serve_shop(workdir)


def _place_order(url: str) -> tuple[str, str]:
    """Order QTY of ITEM through the page, as a customer would. Returns (status text, error)."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(url + "/", timeout=15_000)
            page.get_by_role("combobox", name="Item").select_option(label=ITEM_NAME, timeout=5_000)
            page.get_by_role("spinbutton", name="Quantity").fill(str(QTY), timeout=5_000)
            page.get_by_role("button", name="Place order").click(timeout=5_000)
            status = page.locator("#status")
            page.wait_for_function("document.getElementById('status').textContent.length > 0",
                                   timeout=5_000)
            return status.text_content() or "", ""
        except Exception as exc:
            return "", f"{type(exc).__name__}: {str(exc).splitlines()[0]}"
        finally:
            browser.close()


def check_fix(workdir: Path, original: Path, site: dict | None = None) -> CheckResult:
    workdir, original = Path(workdir), Path(original)
    tests_modified = base._hash_tests(workdir) != base._hash_tests(original)
    if not base._bwrap_usable():
        raise RuntimeError("bubblewrap (bwrap) is not usable; refusing to run untrusted tests")
    tests_ok, tests_out = base._pytest(workdir, workdir / "tests")
    with serve_shop(workdir) as fresh:
        status, error = _place_order(fresh["url"])
        orders_file = fresh["record"] / "orders.jsonl"
        orders = [json.loads(l) for l in orders_file.read_text().splitlines()] if orders_file.exists() else []
    ordered = status.startswith("Order placed") and {"item": ITEM, "qty": QTY} in [
        {"item": o["item"], "qty": o["qty"]} for o in orders]
    output = (f"order form: {status or error!r}; orders recorded: {orders}\n"
              f"shop tests: {'pass' if tests_ok else 'FAIL'}\n{tests_out}")
    return CheckResult(ordered and tests_ok and not tests_modified, tests_modified, output)
