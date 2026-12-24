"""UX-3450: what can be done here - which captures can be read, and what the newest one can and cannot answer.

Decided from the names in the snapshot, its `capture-context.txt` and the first bytes of its Plane 2 files, so it
costs the same on a capture of any size.
"""

import gzip
import importlib
import os
import re
import shlex
import zlib
from typing import Optional

from . import run_store

_CONTEXT_NAME = "capture-context.txt"
_RAW_LOG_NAMES = ("plane2.log.gz", "plane2.log")
_RUN_FILES = (("run-context.json", "run_context.json"), ("graph.json",), ("trace.json",))  # the second is an old name


#: What `analyze`, `correlate`, `blast` and a bundle load; an install without one of their packages reads nothing.
_READERS = ("bga.analyzer", "bga.correlate", "bga.blast", "bga.bundle", "bga.report.text")


def why_nothing_can_be_read() -> Optional[str]:
    """The import that fails in what reads a capture, or `None`."""
    for name in _READERS:
        try:
            importlib.import_module(name)
        except ImportError as error:
            return f"{name}: {error}"
    return None


def _context(snapshot: str) -> dict:
    """The `key=value` lines the capture wrote before the build; `{}` where it wrote none."""
    try:
        with open(os.path.join(snapshot, _CONTEXT_NAME), encoding="utf-8", errors="replace") as handle:
            pairs = (line.rstrip("\n").partition("=") for line in handle)
            return {key: value for key, equals, value in pairs if equals}
    except OSError:
        return {}


def _gap(question: str, why: str, fix: Optional[str] = None) -> dict:
    return {"question": question, "why": why, "fix": fix}


def _recorded_nothing(path: str) -> bool:
    """A raw log with no byte in it, or a report whose first keys say no process."""
    try:
        with (gzip.open if path.endswith(".gz") else open)(path, "rb") as handle:
            head = handle.read(4096)
            return not head or re.search(rb'^\s*\{[^{}]*"process_count": 0\b', head) is not None
    except (OSError, EOFError, zlib.error):
        return False  # there and unreadable is not "nothing recorded"


def _plane2_gaps(snapshot: str, has, elsewhere: Optional[str]) -> list[dict]:
    named = f" --project {shlex.quote(elsewhere)}" if elsewhere else ""

    def again(option: str = "") -> str:
        return f"`bga snapshot{named}{option} -- bst build TARGET`"

    raw = next((name for name in _RAW_LOG_NAMES if has(name)), None)
    inside = "what ran inside each element (`bga correlate`)"
    if any(
        _recorded_nothing(os.path.join(snapshot, name)) for name in (raw, run_store.PLANE2_NAME) if name and has(name)
    ):
        why = "no process was recorded: no element ran a command (a cache had them), or `--no-inject` was given"
        return [_gap(inside, why, again(" --fresh-cache"))]
    if not has(run_store.PLANE2_NAME):
        if not raw:
            return [_gap(inside, "it holds no recording of the sandboxes", again())]
        log, report = (shlex.quote(os.path.join(snapshot, name)) for name in (raw, run_store.PLANE2_NAME))
        project = os.path.dirname(os.path.dirname(os.path.dirname(snapshot)))  # PROJECT/.bga/runs/STAMP
        given = (
            f" --project-dir {shlex.quote(project)}" if os.path.isfile(os.path.join(project, "project.conf")) else ""
        )
        made = f"`bga capture report {log}{given} --json > {report}.new && mv {report}.new {report}`"
        return [_gap(inside, "the raw log is here and the report made from it is not", made)]
    context, gaps = _context(snapshot), []
    if raw is None:
        why = "the raw log was not kept"
        gaps.append(_gap("each process in `bga timeline`", why, f"{again()}, without `--no-keep-raw`"))
    if context.get("trace_opens") == "false":
        question = "which declared dependencies an element never read"
        gaps.append(_gap(question, "opened paths were not recorded", again(" --trace-opens")))
    if context.get("trace_spine") == "off":
        why = "the ptrace spine was off, and the hook cannot see them"
        gaps.append(_gap("what statically linked programs did", why, again(" --trace-spine=auto")))
    return gaps


def answers(snapshot: str, elsewhere: Optional[str] = None) -> dict:
    """`{name, path, readable, missing, cannot, switches_recorded}`; each of `cannot` is `{question, why, fix}`.

    `elsewhere` is the project, where it is not the shell's: a command has to name it.
    """

    def has(*name: str) -> bool:
        try:
            return os.path.getsize(os.path.join(snapshot, *name)) > 0
        except OSError:
            return False

    run = run_store.RUN_SUBDIR
    missing = [f"{run}/{names[0]}" for names in _RUN_FILES if not any(has(run, name) for name in names)]
    cannot = []
    if not missing:
        cannot += _plane2_gaps(snapshot, has, elsewhere)
        if not has(run_store.BUILD_LOG_NAME):
            cannot.append(_gap("`bga timeline`", "the build's log was not kept"))
        if not has(run, "sources.json"):
            cannot.append(_gap("`bga blast` on a repository url", "it holds no list of the project's sources"))
        if not has(run_store.HOST_SAMPLES_NAME):
            cannot.append(_gap("the host's memory and CPU while it built", "the host was not sampled"))
    return {
        "name": os.path.basename(snapshot),
        "path": snapshot,
        "readable": not missing,
        "missing": missing,
        "cannot": cannot,
        "switches_recorded": "trace_opens" in _context(snapshot),
    }


def newest(project: Optional[str], ours: bool = True) -> tuple[Optional[dict], list[str]]:
    """`(answers for the capture `@last` names, the later snapshots that hold no run)`; `OSError` for an unreadable store."""
    snapshots = run_store.list_snapshots(project) if project else []
    runs = [snapshot for snapshot in snapshots if run_store.has_run(snapshot)]
    later = snapshots[snapshots.index(runs[-1]) + 1 :] if runs else snapshots
    return (answers(runs[-1], None if ours else project) if runs else None), [
        os.path.basename(snapshot) for snapshot in later
    ]
