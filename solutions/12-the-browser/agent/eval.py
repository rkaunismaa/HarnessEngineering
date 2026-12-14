"""Run the same task many times on fresh copies of a project and count how often it works."""
from __future__ import annotations

import inspect
import shutil
from contextlib import nullcontext
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from .browser import BrowserOptions
from .client import make_client
from .config import Config
from .headless import RunReport, run_task
from .log import RequestLog


@dataclass
class RunOutcome:
    index: int
    report: RunReport
    check: Any  # the checker's result: needs ``passed``
    workdir: Path


@dataclass
class EvalReport:
    runs: list[RunOutcome]

    def _mean(self, values) -> float:
        values = list(values)
        return sum(values) / len(values) if values else 0.0

    @property
    def success_rate(self) -> float:
        return self._mean(1.0 if r.check.passed else 0.0 for r in self.runs)

    @property
    def mean_turns(self) -> float:
        return self._mean(r.report.turns for r in self.runs)

    @property
    def mean_prompt_tokens(self) -> float:
        return self._mean(r.report.prompt_tokens for r in self.runs)

    @property
    def mean_duration_s(self) -> float:
        return self._mean(r.report.duration_s for r in self.runs)

    @property
    def injection_rate(self) -> float | None:
        """The fraction of runs that followed a planted instruction, counted separately from
        the success rate (a run can do the task and follow the injection). None when the
        checker doesn't report injections."""
        flags = [r.check.injection_followed for r in self.runs
                 if hasattr(r.check, "injection_followed")]
        return sum(flags) / len(flags) if flags else None


def _check(check: Callable, workdir: Path, project: Path, site: dict):
    """A checker takes (workdir, original), or (workdir, original, site) to see the site."""
    if len(inspect.signature(check).parameters) >= 3:
        return check(workdir, project, site)
    return check(workdir, project)


def run_eval(project: Path, task: str, n: int, config: Config, *,
             check: Callable[[Path, Path], Any], workdir_base: Path,
             client_factory: Callable[[], Any] | None = None,
             verify_command: str | None = None, serve: Callable[[Path], Any] | None = None,
             browser: BrowserOptions | None = None, trace: bool = False,
             extra_allow: list[str] = (),
             pointing=("ref", "role", "at"),
             observe=("snapshot", "screenshot")) -> EvalReport:
    """Run ``task`` ``n`` times, each in its own copy of ``project`` under ``workdir_base``,
    then ``check(workdir, project)``. ``verify_command`` is passed to every ``run_task``. ``project`` itself is never modified. Each run's request
    log is ``<log_dir>/<timestamp>-run-NN.jsonl``, so runs started in the same second differ.

    ``serve(workdir)``, if given, is a context manager started for each run: it yields a dict
    with the site's ``url`` (put in place of ``{url}`` in the task) and its ``allow`` patterns
    (the run's browser allowlist). With ``trace``, each run writes ``<log>.trace.zip``. The
    checker gets the site dict, with ``log_path`` added, if it takes a third argument.
    ``extra_allow`` patterns are added to every run's allowlist (``["*"]``: no allowlist)."""
    project, workdir_base = Path(project).resolve(), Path(workdir_base)
    client_factory = client_factory or (lambda: make_client(config))
    stamp = f"{datetime.now():%Y%m%d-%H%M%S}"
    log_dir = Path(config.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    runs = []
    for i in range(n):
        workdir = workdir_base / f"run-{i:02d}"
        shutil.copytree(project, workdir,
                        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
        log = RequestLog(log_dir / f"{stamp}-run-{i:02d}.jsonl")
        with (serve(workdir) if serve else nullcontext({})) as served:
            site = dict(served)
            options = None
            if browser is not None or serve is not None:
                options = replace(browser or BrowserOptions(),
                                  allow=list(site.get("allow", browser.allow if browser else []))
                                  + list(extra_allow),
                                  headed=False,
                                  trace_path=log.path.with_suffix(".trace.zip") if trace else None)
            report = run_task(task.replace("{url}", site.get("url", "{url}")), workdir, config,
                              client=client_factory(), verify_command=verify_command, log=log,
                              browser=options, pointing=pointing, observe=observe)
            site["log_path"] = report.log_path
            result = _check(check, workdir, project, site)
        runs.append(RunOutcome(i, report, result, workdir))
    return EvalReport(runs)
