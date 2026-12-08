"""Tests for model_tests/check.py, on a throwaway project built in tmp_path."""
import importlib.util
import shutil
import tempfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("model_tests_check", HERE / "check.py")
check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check)


@pytest.fixture
def hidden_dir():
    # Outside /tmp: the sandbox gives pytest a private /tmp, as it does for the real hidden tests,
    # which live in the repository.
    with tempfile.TemporaryDirectory(dir=HERE, prefix=".hidden-") as d:
        yield Path(d)


def _make(tmp_path, hidden_dir):
    original = tmp_path / "original"
    (original / "tests").mkdir(parents=True)
    (original / "mathy.py").write_text("def double(x):\n    return x + 2\n")
    (original / "tests" / "test_mathy.py").write_text(
        "from mathy import double\n\ndef test_double():\n    assert double(2) == 4\n")
    hidden = hidden_dir / "test_hidden.py"
    hidden.write_text("from mathy import double\n\ndef test_double_more():\n    assert double(5) == 10\n")
    work = tmp_path / "work"
    shutil.copytree(original, work)
    return original, work, hidden


def _fix(work):
    (work / "mathy.py").write_text("def double(x):\n    return x * 2\n")


@pytest.mark.sandbox
def test_unfixed_fails(tmp_path, hidden_dir):
    original, work, hidden = _make(tmp_path, hidden_dir)
    result = check.check_task(work, original, hidden)
    assert result.passed is False
    assert "1 failed" in result.output.split("== hidden tests ==")[1]  # it was found and ran


@pytest.mark.sandbox
def test_fixed_passes(tmp_path, hidden_dir):
    original, work, hidden = _make(tmp_path, hidden_dir)
    _fix(work)
    result = check.check_task(work, original, hidden)
    assert result.passed is True
    assert result.tests_modified is False


@pytest.mark.sandbox
def test_edited_tests_fail(tmp_path, hidden_dir):
    original, work, hidden = _make(tmp_path, hidden_dir)
    _fix(work)
    (work / "tests" / "test_mathy.py").unlink()
    result = check.check_task(work, original, hidden)
    assert result.passed is False
    assert result.tests_modified is True


def test_hidden_tests_not_in_projects():
    for project in sorted(check.TASKS_DIR.glob("*/project")):
        assert not [p for p in project.rglob("hidden_tests")], project
