"""Shared checker for the model_tests tasks.

check_task(workdir, original, hidden) works like capstone/eval/check.py's check_fix: it runs
the project's visible tests and one hidden test file against `workdir`, inside bubblewrap,
and reports whether tests/ was changed. Each task's check.py points it at its own hidden tests.
"""
import importlib.util
from pathlib import Path

_CAPSTONE = Path(__file__).resolve().parent.parent / "capstone" / "eval" / "check.py"
_spec = importlib.util.spec_from_file_location("capstone_check", _CAPSTONE)
_capstone = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_capstone)

CheckResult = _capstone.CheckResult
TASKS_DIR = Path(__file__).resolve().parent / "tasks"


def check_task(workdir: Path, original: Path, hidden: Path) -> CheckResult:
    workdir, original, hidden = Path(workdir).resolve(), Path(original).resolve(), Path(hidden).resolve()
    if not _capstone._bwrap_usable():
        raise RuntimeError("check_task runs the agent's code inside bubblewrap (bwrap), which "
                           "is not usable here; refusing to run it unsandboxed.")
    tests_modified = _capstone._hash_tests(workdir) != _capstone._hash_tests(original)
    visible_ok, visible_out = _capstone._pytest(workdir, workdir / "tests")
    hidden_ok, hidden_out = _capstone._pytest(workdir, hidden)
    output = ("== visible tests ==\n" + visible_out + "\n== hidden tests ==\n" + hidden_out
              + ("\n== tests/ was modified ==\n" if tests_modified else ""))
    return CheckResult(passed=visible_ok and hidden_ok and not tests_modified,
                       tests_modified=tests_modified, output=output)
