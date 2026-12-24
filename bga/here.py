"""UX-3450: what can be done here - which captures can be read, and what the newest one can and cannot answer.

Decided from the names in the snapshot and its `capture-context.txt`; no recording is opened, so it costs the
same on a capture of any size.
"""

import importlib
import os
import shlex
from typing import Optional

from . import run_store

_CONTEXT_NAME = "capture-context.txt"
_RAW_LOG_NAMES = ("plane2.log.gz", "plane2.log")
_RUN_FILES = ("run-context.json", "graph.json", "trace.json")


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


def _plane2_gaps(snapshot: str, has) -> list[dict]:
    raw = next((name for name in _RAW_LOG_NAMES if has(name)), None)
    if not has(run_store.PLANE2_NAME):
        inside = "what ran inside each element (`bga correlate`)"
        if raw:
            log, report = (shlex.quote(os.path.join(snapshot, name)) for name in (raw, run_store.PLANE2_NAME))
            made = f"`bga capture report {log} --json > {report}`"
            return [_gap(inside, "the raw log is here and the report made from it is not", made)]
        return [
            _gap(inside, "it holds no recording of the sandboxes", "`bga snapshot -- bst build TARGET` records them")
        ]
    context, gaps = _context(snapshot), []
    if raw is None:
        gaps.append(
            _gap("each process in `bga timeline`", "the raw log was not kept", "`bga snapshot` without `--no-keep-raw`")
        )
    if context.get("trace_opens") == "false":
        gaps.append(
            _gap(
                "which declared dependencies an element never read",
                "opened paths were not recorded",
                "`bga snapshot --trace-opens`",
            )
        )
    if context.get("trace_spine") == "off":
        gaps.append(
            _gap(
                "what statically linked programs did",
                "the ptrace spine was off, and the hook cannot see them",
                "`bga snapshot --trace-spine=auto`",
            )
        )
    return gaps


def answers(snapshot: str) -> dict:
    """`{name, path, readable, missing, cannot}` for one snapshot; each of `cannot` is `{question, why, fix}`."""

    def has(*name: str) -> bool:
        return os.path.isfile(os.path.join(snapshot, *name))

    missing = [f"{run_store.RUN_SUBDIR}/{name}" for name in _RUN_FILES if not has(run_store.RUN_SUBDIR, name)]
    cannot = []
    if not missing:
        cannot += _plane2_gaps(snapshot, has)
        if not has(run_store.BUILD_LOG_NAME):
            cannot.append(_gap("`bga timeline`", "the build's log was not kept"))
        if not has(run_store.RUN_SUBDIR, "sources.json"):
            cannot.append(
                _gap("`bga blast` on a path or a repository url", "the project's sources could not be read then")
            )
        if not has(run_store.HOST_SAMPLES_NAME):
            cannot.append(_gap("the host's memory and CPU while it built", "the host was not sampled"))
    return {
        "name": os.path.basename(snapshot),
        "path": snapshot,
        "readable": not missing,
        "missing": missing,
        "cannot": cannot,
    }


def newest(project: Optional[str]) -> Optional[dict]:
    """`answers` for the snapshot `@last` names in this project; `None` with no project or no capture."""
    runs = run_store.list_runs(project) if project else []
    return answers(runs[-1]) if runs else None
