#!/usr/bin/env python3
"""UX-126: the loop, spelled as itself.

    bga snapshot -- bst build target.bst    # capture + extract + analyze
    # …edit…
    bga snapshot -- bst build target.bst    # and compare against @prev

What that replaces is three commands and five invented paths:

    bga capture run --wrapped-log /tmp/plane1.log --trace-opens \\
        /path/to/project /tmp/plane2.json -- bst build target.bst
    bga extract --format wrapped /path/to/project /tmp/plane1.log /tmp/run
    bga analyze /tmp/run --plane2 /tmp/plane2.json

`bga capture run` already holds everything the second and third commands need — the project path,
the wrapped log it just wrote, the Plane 2 report path. The split exists because the pieces shipped
in different rounds, not because a user benefits from it.

This *composes* those commands rather than reimplementing them: it calls
`bga capture run --run-dir`, then `bga analyze`, then `bga compare`,
through their own `main()`s. Nothing here can drift from what the
explicit three commands do, because it is them - including the UX-78
refusals, which a cross-mode pair still hits.
"""

HELP = """Capture, analyze, and compare against the previous run - one command.

Runs the build under the tracer, stores the capture in `.bga/runs/`, prints
the analysis, and compares it against the last healthy snapshot. Run it once
before your change and once after; the comparison is automatic. A foundation
tier is project.conf's variables: {bga-foundation: "a.bst,b.bst"}.

Full background:
https://github.com/rmorozov/buildstream-graph-analysis/blob/main/docs/guides/real-project.md
"""
import argparse
import contextlib
import fcntl
import functools
import gzip
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import zlib
from collections.abc import Iterable, Iterator
from typing import Optional

from bga import build_rate, progress, run_store
from bga import shown as qty
from bga.plural import plural
from bga.units import KIB, mb_to_bytes

from . import bst_run_wrapped, capture_owner, process_tree
from ._run_context_common import cpu_topology_counts

# What a snapshot is made of. Deliberately the layout the published
# capture refs already use (UX-81/UX-96), so nothing downstream learns a
# second shape.
RUN_SUBDIR = "run"
PLANE2_NAME = "plane2.json"
# UX-188: the raw Plane 2 log, gzipped, kept beside the processed
# report. `bga native-to-chrome combined` - the plane merge the field
# asked for - reads the *raw* log, and snapshots kept only the processed
# one, so the merge existed for captures nobody made by default.
#
# Default-on, because the measured cost is small: on two real captures a
# raw log gzips to **8.0%** and **8.6%** of itself (676,931 -> 53,828 B;
# 150,969 -> 12,915 B), which is 12% on top of the processed report it
# sits beside. `--no-keep-raw` turns it off.
RAW_LOG_NAME = run_store.RAW_LOG_NAME
WRAPPED_LOG_NAME = run_store.BUILD_LOG_NAME
# `UX-378`, named in `run_store` so the layout has one authority.
HOST_SAMPLES_NAME = run_store.HOST_SAMPLES_NAME
CONTEXT_NAME = "capture-context.txt"
# UX-1309, UX-4003: the writer's pid, locked, while its command runs; `_prune` spares a live one.
CAPTURE_PID_NAME = "capture.pid"
# UX-3225: what a new project captures with; the help, the config and the context all read it.
STICKY_DEFAULTS = {"trace_opens": True, "trace_spine": "auto"}


def cpu_topology(sysfs: str = "/sys/devices/system/cpu", cpuinfo: str = "/proc/cpuinfo") -> str:
    """UX-1002: logical CPUs, physical cores and sockets from sysfs - `nproc`
    counts hyperthreads, which do not double a compile's throughput."""
    counts = cpu_topology_counts(sysfs)
    if counts is None:
        return "cpu: unreadable"
    logical, cores, sockets = counts
    line = f"cpu: {logical} logical, {cores} cores, {plural(sockets, 'socket')}"
    return line + "".join(f", {m}" for m in _cpu_model(cpuinfo)[:1])


def _cpu_model(cpuinfo: str) -> list:
    """The first `model name`: two same-shaped VMs can differ 25% in CPU per instruction."""
    try:
        with open(cpuinfo, encoding="utf-8", errors="replace") as f:
            return [l.split(":", 1)[1].strip() for l in f if l.startswith("model name")]
    except OSError:
        return []


def _capture_context(
    project: str, command: list[str], config: dict, jobserver: tuple = ("off", None, None), plan: Optional[str] = None
) -> str:
    """What this capture was, in the terms UX-95 made the report carry.

    Written before the build rather than after, so a snapshot of a build
    that died still says what was attempted. `jobserver`/`plan` default
    to off/none so the pre-UX-856 call site (and its guard) keep working
    unchanged. `jobserver` is `(mode, ceiling, seed)` rather than three
    parameters - a fifth positional-ish argument here is `PLR0913`'s cap.
    `seed` (UX-858) only prints beside a ceiling that itself printed.
    """
    import platform

    mode, ceiling, seed = jobserver
    seed_text = f" seed={seed}" if ceiling is not None and seed is not None else ""
    return (
        "\n".join(
            [
                f"project={project}",
                f"command={' '.join(command)}",
                f"argv={json.dumps(command)}",
                f"trace_opens={'true' if config.get('trace_opens', STICKY_DEFAULTS['trace_opens']) else 'false'}",
                f"trace_spine={config.get('trace_spine', STICKY_DEFAULTS['trace_spine'])}",
                f"runner_os={platform.platform()}",
                f"nproc={os.cpu_count()}",
                cpu_topology(),
                f"jobserver: {mode} {ceiling if ceiling is not None else '-'}{seed_text}",
                f"plan: {plan or '-'}",
            ]
        )
        + "\n"
    )


def _patch_version(version: Optional[str]) -> str:
    """UX-2223: the BuildStream version a patched capture names; `unknown` when its check line named none."""
    return version or "unknown"


def why_the_project_is_not_one(project: str):
    """The sentence to print instead of capturing, or `None`.

    `UX-410`. `--project` is taken on trust: a path that exists but
    holds no `project.conf` was accepted, `.bga` was created under it,
    `bst` ran with it as the working directory - and **bst walked up to
    the enclosing project and built that instead.** Green snapshot,
    store in a directory the user never meant, measuring a build of a
    project the flag never named. Found through a mistyped relative
    path that resolved to a real directory.

    `bga doctor` has checked for `project.conf` since `UX-125`; the
    command that writes a store did not. The asymmetry is the defect -
    the same fact, known by one command and not by the one that acts
    on it.

    Refused **before anything is written**, for `UX-324`'s reason and
    from the same place: the snapshot directory, the sticky config and
    the store's `.gitignore` are all created on the way past here.

    Not applied when `--project` was omitted: `run_store.project_root`
    finds the enclosing project by looking for exactly this file, so a
    resolved root always has one and a missing one already refuses with
    its own sentence.
    """
    if os.path.isfile(os.path.join(project, "project.conf")):
        return None
    # Two different mistakes, and telling them apart is most of the
    # value: the path that resolved to a real directory of the wrong
    # kind, and the path that resolved to nothing at all. The walker who
    # found this hit the second - `examples/06/examples/06` from inside
    # `examples/06` - and "it has no project.conf" would have sent them
    # looking for a file in a directory that does not exist.
    if not os.path.isdir(project):
        lines = [f"Error: {project} does not exist. Nothing was captured and nothing was written."]
    else:
        lines = [
            f"Error: {project} is not a BuildStream project - it has no "
            f"project.conf. Nothing was captured and nothing was written.",
        ]
    # The nearest enclosing project, because the two ways to get here
    # are a typo inside a project and a path that points at the wrong
    # level of one, and both are answered by naming what is above.
    enclosing = run_store.project_root(project)
    if enclosing and os.path.abspath(enclosing) != os.path.abspath(project):
        lines.append(
            f"  The nearest project above it is {enclosing}. "
            f"bst would have walked up to it and built *that* - "
            f"which is why this refuses rather than proceeding."
        )
    else:
        lines.append(
            "  No enclosing project either. Check the path, or run `bga doctor` from inside the project you meant."
        )
    return "\n".join(lines)


def why_the_build_cannot_start(command: list[str]):
    """The sentence to print instead of capturing, or `None`.

    `UX-324`. On a machine without `bst`, `bga snapshot -- bst build
    all.bst` - the README's own first command - ran the census, launched
    the capture, and died in a 32-line traceback out of
    `subprocess.Popen`, having already created a snapshot directory with
    `build.log`, `capture-context.txt` and an empty `plane2.log` in it.
    `bga doctor` on the same machine opens with `[FAIL] bst-present` and
    a one-line remedy, so the tool *knew*; nothing asked it.

    So this asks it, and asks it **before anything is written** - which
    is why it is called from `main` rather than from `take_snapshot`:
    the snapshot directory, the sticky config and the store's
    `.gitignore` are all created on the way here, and "leaves nothing
    behind" has to mean nothing.

    `bga_doctor.check_bst` rather than a second `shutil.which`: the
    doctor's check knows about the `bst` installed beside this `bga` but
    not on PATH (`UX-150`), and a duplicate would have to learn that
    again. Only a `FAIL` refuses - an unsupported-version `WARN` is the
    doctor's to report and not a reason to decline a build.
    """
    from . import bga_doctor

    executable = command[0]
    if executable == "bst" or executable.endswith("/bst"):
        check = bga_doctor.check_bst()
        if check["status"] != bga_doctor.FAIL:
            return None
        remedy = check["remedy"] or "install BuildStream"
        return (
            f"Error: {check['summary']}, so this build cannot start. "
            f"Nothing was captured and nothing was written.\n"
            f"  -> {remedy}\n"
            f"  `bga doctor` checks this and everything else a capture "
            f"on this machine needs."
        )

    if shutil.which(executable) is None and not os.path.exists(executable):
        return (
            f"Error: {executable!r} is not on PATH, so this build cannot "
            f"start. Nothing was captured and nothing was written.\n"
            f"  `bga doctor` checks what a capture on this machine needs."
        )
    return None


def _resolve_plan(project: str, token: str) -> tuple[Optional[str], Optional[str]]:
    """`--plan`'s value, resolved: `(path, None)` or `(None, refusal)`.

    `@prev`/`@last` name a snapshot, not a file - UX-849's `--plan` wants
    that snapshot's own `analyze.json`, published beside it (`main`'s
    `publish_to=...ANALYSIS_NAME`), not its run directory. A path is
    passed through untouched, same as every other alias in this store.
    """
    token = run_store.as_alias(token, project)
    if not run_store.is_alias(token):
        return token, None
    try:
        snapshot = run_store.resolve_snapshot(token, start=project)
    except run_store.StoreError as error:
        return None, str(error)
    candidate = os.path.join(snapshot, run_store.ANALYSIS_NAME)
    if not os.path.isfile(candidate):
        return None, (
            f"{token} resolves to "
            f"{os.path.basename(snapshot.rstrip('/'))}, which has no "
            f"{run_store.ANALYSIS_NAME} - nothing to plan from."
        )
    return candidate, None


#: UX-3042: the fewest of a command's captures the pool's sizes are read from; older ones too, back to the last full one.
FIT_CAPTURES = 20
#: ... and no further back than this.
FIT_LOOKBACK = 100


def _sizes_of(snapshot: str, command: str) -> Optional[tuple]:
    """UX-3042: `(job sizes, unsized binaries, whether it built everything, declared budget)` of a capture of `command`.
    None: another command's, or a file of it is not as bga writes it: no snapshot stops the next build."""
    names = (CONTEXT_NAME, run_store.RESOURCE_NAME, os.path.join(RUN_SUBDIR, "run-context.json"))
    if any(
        os.path.exists(path) and not os.path.isfile(path) for path in (os.path.join(snapshot, one) for one in names)
    ):
        return None  # a FIFO there would hold the build
    try:
        with open(os.path.join(snapshot, CONTEXT_NAME), encoding="utf-8") as handle:
            if f"command={command}\n" not in handle:
                return None
        known = run_store.read_job_sizes(snapshot)
        if known is None:
            return None
        sizes, unsized, whole = known
        stamp = os.path.basename(snapshot)  # a name several elements share is another's in the next capture: both count
        sizes = {name if name.endswith(".bst") else f"{name} of {stamp}": rows for name, rows in sizes.items()}
        context = run_store.run_context(os.path.join(snapshot, RUN_SUBDIR))
        queue = (context.get("queue_summary") or {}).get("build") or {}
        full = whole and queue.get("skipped") == 0 and bool(queue.get("processed")) and not _snapshot_failed(snapshot)
        return sizes, unsized, full, mb_to_bytes(context.get("memory_budget_mb"))
    except (OSError, ValueError, TypeError, AttributeError, ArithmeticError, RecursionError):
        return None


def fit_from_history(
    project: str, command: list[str], slots: int, memory_bytes: Optional[int]
) -> tuple[Optional[int], str]:
    """UX-3042: how many jobs of this command's captures fit in memory, whichever meet, and the sentence that says so.
    None leaves the pool as it was typed. The number is only ever a ceiling: no history makes a pool wider.

    One capture must have built everything and know every size: a job no capture ran is in none. The others can only add.
    """
    from bga import slot_memory

    recent, base, unsized = [], None, []
    for snapshot in reversed(run_store.list_snapshots(project)):
        if len(recent) >= (FIT_CAPTURES if base else FIT_LOOKBACK):
            break
        known = _sizes_of(snapshot, " ".join(command))
        if known is None:
            continue
        recent.append(known)
        if known[2] and base is None and not known[1]:
            base, budget = os.path.basename(snapshot), known[3]
        elif known[2] and base is None:
            unsized = unsized or known[1]
    if base is None:
        why = (
            f"the last full one has no memory size of {', '.join(unsized[:3])}"
            if unsized
            else "none is of a full build"
        )
        return None, f"no pool size from history: of {plural(len(recent), 'capture')} of this command, {why}."
    budget = budget if budget and budget > 0 else None
    memory = min((n for n in (memory_bytes, budget) if n is not None), default=None)  # 0 free is a reading
    if memory is None:
        return None, "no pool size from history: the free memory could not be read."
    jobs = slot_memory.remembered((known[0] for known in recent), slots)
    fit, past = slot_memory.ceiling(jobs, memory, slots)
    aside = f"; a later full one has no memory size of {', '.join(unsized[:3])}" if unsized else ""
    if past:
        aside += f"; {past[0][1]}'s job of {qty.bytes_(past[0][0])} fits in no pool and is left out"
    held = [(sizes[0] * KIB, name) for name, sizes in jobs.items() if sizes and (sizes[0] * KIB, name) not in past]
    if held and fit < slots:
        aside += f"; the largest job counted, {qty.bytes_(max(held)[0])}, is {max(held)[1]}'s"
    return fit, (
        f"{fit} of {slots} jobs fit in the {qty.bytes_(memory)} free, whichever meet, by "
        f"{plural(len(recent), 'capture')} of this command, {base} the last full one{aside}."
    )


def build_ever_started(snapshot: str):
    """Did the build this snapshot was taken for ever launch? Or unknown.

    `UX-324`: the store described a never-started capture as "the build
    produced no elements", which is a claim about a build that ran. The
    two are different problems - one is a broken machine and the other
    is a broken build - and the reader is told the wrong one.

    Read off the wrapper log, whose shape is fixed by
    `bst_run_wrapped.run_wrapped`: an `Executing command:` line, a
    `bga-clocks start` line, then either the build's own output or (on
    an interrupt) a `Stopping the build after ...` line. **A log that
    stops at the clock line is a build that was never launched**, and
    nothing else in that function produces one.

    `None` is a real answer and not a convenience: a snapshot with no
    wrapped log at all - a directory from before this file existed, or
    one a user assembled by hand - reads exactly like one whose build
    never ran, and saying "the build never started" of it would be the
    same overreach in the other direction as the sentence this replaces.

    Only the tail is read: a wrapped log of a real build is hundreds of
    megabytes and this runs once per row of `--list`.
    """
    path = os.path.join(snapshot, WRAPPED_LOG_NAME)
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as handle:
            handle.seek(max(0, size - 4096))
            tail = handle.read().decode("utf-8", "replace")
    except OSError:
        return None
    lines = [line for line in tail.splitlines() if line.strip()]
    if not lines:
        return None
    return "bga-clocks start" not in lines[-1]


def _set_baseline_run_dir_env(project: str) -> None:
    """UX-1083: `BGA_BASELINE_RUN_DIR` - the most recent *healthy*
    snapshot's own `run/`, a cached one too - or unset, so `extract_run`'s graph reuse never fires
    on a first capture."""
    baseline_snapshot, _skipped = _healthy_baseline(run_store.list_runs(project), to_compare=False)
    if baseline_snapshot:
        os.environ["BGA_BASELINE_RUN_DIR"] = os.path.join(baseline_snapshot, RUN_SUBDIR)
    else:
        os.environ.pop("BGA_BASELINE_RUN_DIR", None)


def _fitted(ceiling: Optional[int], seed: Optional[int], fit: Optional[int]) -> tuple[Optional[int], Optional[int]]:
    """UX-3042: the pool under `fit` jobs, never wider than it was."""
    if not fit or ceiling is None or seed is None:
        return ceiling, seed
    ceiling = min(ceiling, fit)
    return ceiling, min(seed, ceiling - 1)


def _remove_capture_pid(snapshot: str) -> None:
    with contextlib.suppress(FileNotFoundError):
        os.remove(os.path.join(snapshot, CAPTURE_PID_NAME))


class _InUse:
    """UX-4003: a snapshot is in use until its command ends, so `prune` spares it in the steps after the build too.

    The marker holds the pid, and a lock on it says the same in another container, where the pid means nothing. The kernel
    drops the lock when the command is killed. The newline after the pid says that the writer had the lock: an older bga
    reads the pid past it, and a free lock then means a dead writer whoever has that pid now.
    """

    running: "list[_InUse]" = []

    def __init__(self):
        self.snapshot: Optional[str] = None
        self.fd: Optional[int] = None

    def mark(self, snapshot: str) -> None:
        self.snapshot = snapshot
        self.fd = os.open(os.path.join(snapshot, CAPTURE_PID_NAME), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
        os.write(self.fd, str(os.getpid()).encode())
        with contextlib.suppress(OSError):  # a filesystem with no locks: the pid alone, as before
            fcntl.flock(self.fd, fcntl.LOCK_EX)
            os.write(self.fd, b"\n")

    def end(self) -> None:
        if self.snapshot is not None:
            _remove_capture_pid(self.snapshot)
        if self.fd is not None:
            os.close(self.fd)


@contextlib.contextmanager
def _in_use() -> Iterator[_InUse]:
    """The running command's mark; outside a command, one that ends here."""
    if _InUse.running:
        yield _InUse.running[-1]
        return
    mark = _InUse()
    _InUse.running.append(mark)
    try:
        yield mark
    finally:
        _InUse.running.remove(mark)
        mark.end()


def take_snapshot(
    project: str,
    command: list[str],
    config: dict,
    snapshot: Optional[str] = None,
    diagnose: bool = False,
    no_inject: bool = False,
    recc_metrics: str = "off",
    inhibit: bool = False,
    keep_raw: bool = True,
    jobserver: str = "off",
    jobserver_auth: str = "auto",
    plan: Optional[str] = None,
    cpu_count: Optional[int] = None,
    capture_env_flags: tuple = (),
    bst_patch: Optional[str] = None,
    bst_patch_version: Optional[str] = None,
    fresh_cache: bool = False,
    fit: Optional[int] = None,
    jobserver_fit: bool = False,
) -> tuple[str, int]:
    """Capture into a new snapshot directory. Returns it and the build's
    own exit code - which is the build's answer, not the capture's.

    `jobserver`/`plan` (UX-856): the same three forms and the same
    resolution `bga capture run --jobserver` uses
    (`bga.cli.resolve_jobserver_ceiling`) - this composes the tracer's
    own argv directly rather than through `bga capture`, so the
    resolution happens here instead of in `_translate_capture_jobserver`.
    `cpu_count` is a seam for `auto` in tests, as in
    `resolve_jobserver_ceiling` itself.

    `jobserver_auth` (UX-875): forwarded to the tracer's own
    `--jobserver-auth` unchanged - the tracer resolves it
    (`jobserver_auth_style`), this only carries it through.

    `capture_env_flags` (UX-1302): `--jobserver-auth-override`/`--lto-cap`/
    `--wrapper-dir`/`--wrapper-dir-mode` tokens, set (or cleared) in the
    environment by `bga.cli.apply_capture_env_flags`, as `capture run` does.

    `bst_patch` (UX-2212): `jobserver` runs bst through `tools/jobserver/bst_patch.py`, as `capture run --bst-patch`.
    `bst_patch_version` (UX-2223): the BuildStream `main`'s one preflight read, for capture-context and, as
    `--bst-patch-version`, the tracer, which refuses a capture whose own check names another.

    `fit` (UX-3042): `fit_from_history`'s number of jobs, the pool's ceiling where that is less.

    `BGA_BASELINE_RUN_DIR` (UX-1083): set by `_set_baseline_run_dir_env`,
    the same `BGA_JOBSERVER_MODE` shape (UX-856) - the tracer's `run`
    reads it straight from the environment, no CLI flag, so `--help`
    never grows.
    """
    from bga.cli import apply_capture_env_flags, resolve_jobserver_ceiling, set_jobserver_mode_env

    from .bst_native_build_tracer import main as capture_main

    apply_capture_env_flags(list(capture_env_flags))  # UX-2552: what these refuse has made no directory yet
    with _in_use() as mark, _directory(project, snapshot) as snapshot:
        mark.mark(snapshot)
        stamp = _producer_stamp()
        progress.set_on_row(lambda: _write_tail(snapshot, stamp))
        mode, ceiling, seed = resolve_jobserver_ceiling(
            jobserver, command, cpu_count=cpu_count, patched=bool(bst_patch)
        )
        ceiling, seed = _fitted(ceiling, seed, fit)
        set_jobserver_mode_env(mode)
        _set_baseline_run_dir_env(project)
        with open(os.path.join(snapshot, CONTEXT_NAME), "w", encoding="utf-8") as handle:
            handle.write(
                _capture_context(project, command, config, jobserver=(mode or "off", ceiling, seed), plan=plan)
                + (f"bst_patch: {bst_patch} {_patch_version(bst_patch_version)}\n" if bst_patch else "")
                + ("fresh_cache: yes\n" if fresh_cache else "")  # UX-3223: the step that repeats this capture reads it
                + ("jobserver_fit: yes\n" if jobserver_fit else "")
            )

        argv = [
            "run",
            "--wrapped-log",
            os.path.join(snapshot, WRAPPED_LOG_NAME),
            "--run-dir",
            os.path.join(snapshot, RUN_SUBDIR),
        ]
        if keep_raw:
            # Written uncompressed by the capture, then compressed in place
            # below: the tracer streams into it for hours and gzip is the
            # copy-out step, not the write path.
            argv += ["--raw-log", os.path.join(snapshot, RAW_LOG_NAME[:-3])]
        # `UX-378`: always, not behind a flag. One sample is 37 microseconds
        # and the question it answers - was the host out of memory when the
        # build slowed down - has no other source in a capture.
        argv += ["--host-samples", os.path.join(snapshot, HOST_SAMPLES_NAME)]
        if config.get("trace_opens", STICKY_DEFAULTS["trace_opens"]):
            argv.append("--trace-opens")
        # `=` rather than a separate token: `--trace-spine` takes an optional
        # value, so `--trace-spine auto PROJECT` would be ambiguous with the
        # positional that follows it (UX-113's own capture command hit this).
        argv.append(f"--trace-spine={config.get('trace_spine', STICKY_DEFAULTS['trace_spine'])}")
        # UX-146: deliberately not sticky. These are for one debugging
        # session, and a remembered `--no-inject` would silently stop
        # capturing anything.
        if diagnose:
            argv.append("--diagnose")
        if no_inject:
            argv.append("--no-inject")
        if recc_metrics != "off":
            argv += ["--recc-metrics", recc_metrics]
        if inhibit:
            argv.append("--inhibit")
        if mode and mode != "off":
            argv += ["--jobserver", str(ceiling)]
            if seed is not None:
                argv += ["--jobserver-seed", str(seed)]
            argv += ["--jobserver-auth", jobserver_auth]
        if plan:
            argv += ["--plan", plan]
        argv += (
            ["--bst-patch", bst_patch, "--bst-patch-version", _patch_version(bst_patch_version)] if bst_patch else []
        )
        argv += [project, os.path.join(snapshot, PLANE2_NAME), "--"] + list(command)

        print(f"Capturing into {snapshot}", file=sys.stderr)
        exit_code = _run_capture(capture_main, argv, snapshot, keep_raw)
    return snapshot, exit_code


@contextlib.contextmanager
def _directory(project: str, given: Optional[str]) -> Iterator[str]:
    """UX-3774: the snapshot's directory, gone if anything raises before the build began, the capture proper or not."""
    path = given
    try:
        with capture_owner.current().held():  # no signal raises between the directory and its name
            path = path or run_store.new_snapshot_dir(project)
        yield path
    except BaseException:
        if path and _no_build_began(path):
            _remove_run_dir(path)
        raise


def _holds_a_byte(path: str, opener) -> bool:
    try:
        with opener(path, "rb") as handle:
            return bool(handle.read(1))
    except FileNotFoundError:
        return False
    except (OSError, EOFError, zlib.error):  # there, and not to be read: no reason to remove it
        return True


def _no_build_began(snapshot: str) -> bool:
    """UX-2552: refused before a build: no log, or one that ends before `bst` was started, and nothing read."""
    read = any(os.path.exists(os.path.join(snapshot, name)) for name in (PLANE2_NAME, RUN_SUBDIR))
    raw = RawLogCompressor(snapshot)  # a report the disk refused leaves the trace it was made of
    read = read or _holds_a_byte(raw.target, gzip.open) or _holds_a_byte(raw.plain, open)
    return not read and not capture_owner.current().began and build_ever_started(snapshot) is not True


def _remove_run_dir(snapshot: str) -> None:
    """A kept directory would list as a build (UX-1322, UX-2231)."""
    progress.reset_ledger()
    shutil.rmtree(snapshot, ignore_errors=True)


def _run_capture(capture_main, argv: list[str], snapshot: str, keep_raw: bool) -> int:
    """The tracer's run, with the raw log compressing beside its after-build phases (UX-1430)."""
    compressor = RawLogCompressor(snapshot)
    progress.set_on_raw_log_ready(compressor.start if keep_raw else None)
    try:
        exit_code = capture_main(argv)
        capture_owner.current().mode = capture_owner.HELD
    except BaseException:
        compressor.abandon()
        if _no_build_began(snapshot):
            _remove_run_dir(snapshot)
        raise
    finally:
        progress.set_on_raw_log_ready(None)
    if keep_raw and os.path.exists(compressor.plain):
        with progress.timed("raw log gzip", say="Compressing the raw Plane 2 log..."):
            try:
                if not capture_owner.current().cut(compressor.finish):
                    capture_owner.current().cut(_compress_raw_log, snapshot)
            except BaseException:  # an interrupt during the wait still owes the partial's cleanup
                compressor.abandon()
                raise
    return exit_code


@functools.lru_cache(maxsize=1)
def _producer_stamp() -> Optional[dict]:
    from bga import producer

    try:
        return producer.stamp()
    except Exception:  # provenance never fails a capture (`producer.add`)
        return None


def _write_tail(snapshot: str, stamp: Optional[dict], complete: bool = False) -> None:
    """UX-1078: the progress ledger as `tail/v1`, replaced whole after
    every phase so an interrupted tail keeps the rows it finished."""
    from bga import schemas

    recorded = progress.ledger()
    document = schemas.stamp(
        {
            "producer": stamp,
            "build_wall_us": recorded["build_wall_us"],
            "phases": recorded["phases"],
            "complete": complete,
        },
        schemas.TAIL,
    )
    path = os.path.join(snapshot, run_store.TAIL_NAME)
    try:
        with open(path + ".tmp", "w", encoding="utf-8") as handle:
            json.dump(document, handle, indent=2)
        os.replace(path + ".tmp", path)
    except OSError as error:
        print(f"Warning: could not write {path} ({error}).", file=sys.stderr)


def _close_tail(snapshot: str) -> None:
    """The tail finished: `complete: true`, its total line, and the
    ledger detached so a later phase in this process writes nowhere."""
    _write_tail(snapshot, _producer_stamp(), complete=True)
    progress.total_line()
    progress.reset_ledger()


RAW_LOG_COMPRESSLEVEL = 6  # UX-1075: 3.1s vs 16.0s at level 9, 31MB vs 30MB


#: UX-1430: few GIL hand-offs per gigabyte while the report thread runs.
RAW_LOG_GZIP_CHUNK = 8 * 1024 * 1024


class RawLogCompressor:
    """UX-1430: gzips the raw log on a thread from `progress.raw_log_ready`,
    so the Plane 2 report and the compression share the wall.

    zlib and file reads release the GIL; the result lands under its own
    name only at `finish`, after the report's last read of the plain log.
    """

    def __init__(self, snapshot: str):
        self.plain = os.path.join(snapshot, RAW_LOG_NAME[:-3])
        self.target = os.path.join(snapshot, RAW_LOG_NAME)
        self.partial = self.target + ".partial"
        self.thread: Optional[threading.Thread] = None
        self.error: Optional[BaseException] = None
        self.done = False
        self.cancel = threading.Event()

    def start(self) -> None:
        if self.thread is None and not self.cancel.is_set() and os.path.exists(self.plain):
            self.thread = threading.Thread(target=self._compress, name="raw-log-gzip", daemon=True)
            try:
                process_tree.quiet_start(self.thread)
            except RuntimeError:  # UX-1836: no thread to wait for, so `_compress_raw_log` does it after the report
                self.thread = None
                raise

    def _compress(self) -> None:
        try:
            if self.cancel.is_set():
                return
            with (
                open(self.plain, "rb") as source,
                open(self.partial, "wb") as raw,
                # `filename`: the header names `plane2.log`, as `_compress_raw_log`'s does.
                gzip.GzipFile(
                    filename=os.path.basename(self.plain), mode="wb", fileobj=raw, compresslevel=RAW_LOG_COMPRESSLEVEL
                ) as target,
            ):
                shutil.copyfileobj(_Cancellable(source, self.cancel), target, length=RAW_LOG_GZIP_CHUNK)
            # Only a copy that ran to its end and closed every file counts; any other exit is a prefix.
            self.done = not self.cancel.is_set()
        except BaseException as error:  # a thread's exception reaches no caller
            self.error = error
        finally:
            if not self.done:
                with contextlib.suppress(OSError):
                    os.remove(self.partial)

    def finish(self) -> bool:
        """Wait, then publish: True when the plain log is gone and the `.gz` in place."""
        if self.thread is None:
            return False
        while self.thread.is_alive():
            self.thread.join(0.25)  # UX-1931: a signal that thread took is handled between two joins
        if self.done:
            try:
                os.replace(self.partial, self.target)
                os.remove(self.plain)
                return True
            except OSError as error:
                self.error = error
        self.abandon()
        return False

    def abandon(self) -> None:
        """Stop the thread at its next chunk and own the partial from then on."""
        self.cancel.set()
        if self.thread is not None:
            self.thread.join()
        with contextlib.suppress(OSError):
            os.remove(self.partial)


class _Cancellable:
    """A reader that stops a copy at its next chunk once `cancel` is set."""

    def __init__(self, source, cancel: threading.Event):
        self.source = source
        self.cancel = cancel

    def read(self, size: int = -1) -> bytes:
        if self.cancel.is_set():
            raise InterruptedError("raw log gzip cancelled")
        return self.source.read(size)


def _compress_raw_log(snapshot: str) -> None:
    """gzip the raw Plane 2 log in place, best effort.

    Failing to compress must never lose the capture that just took three
    hours - so an error here leaves the uncompressed log where it is and
    says so, rather than raising.
    """
    plain, packed = os.path.join(snapshot, RAW_LOG_NAME[:-3]), os.path.join(snapshot, RAW_LOG_NAME)
    partial = packed + ".partial"
    if not os.path.exists(plain):
        return
    try:
        try:
            with (
                open(plain, "rb") as source,
                open(partial, "wb") as raw,
                # A reader picks the `.gz` over the plain log, so it has its name only once whole.
                gzip.GzipFile(
                    filename=os.path.basename(plain), mode="wb", fileobj=raw, compresslevel=RAW_LOG_COMPRESSLEVEL
                ) as target,
            ):
                shutil.copyfileobj(source, target, length=1024 * 1024)
            os.replace(partial, packed)
            os.remove(plain)
        except BaseException:
            for path in (partial, *([packed] if os.path.exists(plain) else [])):  # a part of the log, or its twin
                with contextlib.suppress(OSError):
                    os.remove(path)
            raise
    except OSError as error:
        print(
            f"Warning: could not compress the raw Plane 2 log ({error}); it is kept uncompressed at {plain}.",
            file=sys.stderr,
        )


def _CompactRawHelp(prog):
    """UX-158: one shared compact help layout, imported lazily so
    this module stays runnable on its own."""
    from bga.help_format import CompactRawHelp

    return CompactRawHelp(prog)


def _jobserver_value(text: str) -> str:
    """`--jobserver`'s argparse `type`: refuse anything but the three
    forms `resolve_jobserver_ceiling` accepts, before a snapshot
    directory is created (UX-856, the `why_the_project_is_not_one`
    refusal's own reason)."""
    if text in ("auto", "off"):
        return text
    try:
        ceiling = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is none of auto, off, or an integer") from None
    if ceiling < 1:  # UX-1465: `off` is how a snapshot says no pool
        raise argparse.ArgumentTypeError(
            f"{text!r}: a width the pool cannot honour (use off, auto or a positive integer)"
        )
    return text


def create_parser() -> argparse.ArgumentParser:
    """`bga snapshot`'s own parser, built where a caller can reach it.

    `UX-326`: the advice block prints a `bga snapshot ...` command, and
    the only honest way to check that command is to parse it with the
    parser that will receive it. Appending `--help` to it does not work
    and is not safe - the trailing positional is
    `argparse.REMAINDER`, so `--help` lands *inside the build command*
    and the build runs. That is how this function came to exist: the
    guard's first draft ran a real capture in a unit test.
    """
    parser = argparse.ArgumentParser(
        description=HELP,
        formatter_class=_CompactRawHelp,
        allow_abbrev=False,  # UX-2211: `--bst-patch` is read as a token in `bga.cli`
    )
    # UX-3312: a switch joins the group that says what it does to the build.
    record = parser.add_argument_group("record more or less while the build runs")
    change = parser.add_argument_group("change how the build runs")
    stored = parser.add_argument_group("read or prune stored captures; no build")
    parser.add_argument("--project", default=None, help='The project to snapshot.')
    on = "On" if STICKY_DEFAULTS["trace_opens"] else "Off"
    record.add_argument(
        "--trace-opens",
        dest="trace_opens",
        action="store_true",
        default=None,
        help=f"Record opened paths. {on} by default; the last choice is remembered.",
    )
    record.add_argument(
        "--no-trace-opens",
        dest="trace_opens",
        action="store_false",
        help="Turn opened-path recording off, and remember that.",
    )
    record.add_argument(
        "--trace-spine",
        choices=["off", "on", "auto"],
        default=None,
        help=f"The ptrace spine's policy. Default {STICKY_DEFAULTS['trace_spine']}; the last choice is remembered.",
    )
    parser.add_argument(
        "--no-compare",
        action="store_true",
        help='Report on the snapshot; skip the comparison.',
    )
    stored.add_argument(
        "--list",
        action="store_true",
        help="List this project's snapshots, with sizes, and exit.",
    )
    # UX-234: the store as a distribution rather than as a list. A
    # sibling of --list rather than a mode of it: one row per snapshot
    # and one row per host class are different documents, and a
    # consumer wanting the trend should not have to skip an aggregate
    # to reach it.
    stored.add_argument(
        "--aggregate",
        action="store_true",
        help="Cost per host class: min/median/p95 over finished runs.",
    )
    stored.add_argument(
        "--blend",
        action="store_true",
        help="With --aggregate: mix host classes. Refused by default.",
    )
    # `UX-595`: one flag, not two - they are one question, and this
    # help is at its line cap (`UX-158`).
    stored.add_argument(
        "--capacity",
        metavar="N,RATE",
        default=None,
        help="Model N builders at RATE builds/day: the wait and its basis.",
    )
    stored.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="JSON for --list/--aggregate; --schema prints its shape.",
    )
    stored.add_argument(
        "--bundles",
        metavar="DIR",
        default=None,
        help="Read --list/--aggregate/--capacity from a tree of bundles.",
    )
    # UX-159: the store had a size warning and no way to act on it.
    # A subcommand rather than a flag, because it deletes.
    stored.add_argument(
        "--prune",
        action="store_true",
        help="Delete old snapshots. Needs --keep, --older-than and/or --max-store.",
    )
    stored.add_argument(
        "--keep",
        type=int,
        default=None,
        metavar="N",
        help="With --prune: keep the newest N snapshots.",
    )
    stored.add_argument(
        "--older-than",
        type=float,
        default=None,
        metavar="DAYS",
        help="With --prune: delete snapshots older than DAYS.",
    )
    stored.add_argument(
        "--max-store",
        type=str,
        default=None,
        metavar="SIZE",
        help="With --prune: keep the store under SIZE (`2G`), oldest first.",
    )
    stored.add_argument(
        "--dry-run",
        action="store_true",
        help="With --prune: say what would go, delete nothing.",
    )
    record.add_argument("--diagnose", action="store_true", help='Record and summarise what the bwrap shim got.')
    record.add_argument(
        "--no-inject",
        action="store_true",
        help='Install the shim, inject nothing: tests the argv rewrite.',
    )
    record.add_argument(
        "--recc-metrics",
        choices=("off", "redirect"),
        default="off",
        help="`redirect` also reads recc's metrics file.",
    )
    record.add_argument(
        "--no-keep-raw",
        action="store_true",
        help="Drop the raw Plane 2 log. Kept gzipped by default; `bga timeline` needs it.",
    )
    change.add_argument(
        "--inhibit",
        action="store_true",
        help="Stop the machine sleeping while the build runs (systemd-inhibit). "
        "Off by default; a suspend is detected either way.",
    )
    parser.add_argument(
        "--no-progress", action="store_true", help="No in-phase progress line. Same as BGA_NO_PROGRESS=1."
    )
    change.add_argument(
        "--jobserver",
        type=_jobserver_value,
        default="off",
        metavar="MODE",
        help="auto|N|off (default off): cap sandbox concurrency, as "
        "`bga capture run --jobserver`. Per capture, not sticky.",
    )
    change.add_argument(
        "--jobserver-auth",
        choices=("fd", "fifo", "auto"),
        default="auto",
        help="Forwarded to the tracer's own --jobserver-auth, unused when --jobserver is off.",
    )
    change.add_argument(
        "--plan",
        default=None,
        metavar="PATH",
        help="An analyze.json (@prev/@last resolve to that snapshot's own, "
        "beside its run), naming this project's own slack. "
        "Needs --jobserver auto|N.",
    )
    change.add_argument(
        "--jobserver-auth-override",
        action="append",
        default=[],
        metavar="SPEC",
        help="'STYLE:GLOB ...' or @PATH (one group per line), per element, as `capture run`.",
    )
    change.add_argument("--lto-cap", default=None, metavar="N", help="The flto shim's -flto=N, as `capture run`.")
    change.add_argument("--wrapper-dir", default=None, metavar="PATH", help="Own wrapper directory, as `capture run`.")
    change.add_argument(
        "--wrapper-dir-mode",
        choices=("augment", "replace"),
        default=None,
        metavar="MODE",
        help="augment|replace, as `capture run`.",
    )
    change.add_argument(
        "--bst-patch",
        choices=("jobserver",),
        default=None,
        help=argparse.SUPPRESS,  # UX-2212: `snapshot --help` is at its cap; docs/guides/jobserver.md has it
    )
    change.add_argument(
        "--fresh-cache",
        action="store_true",
        help="Build with an empty cache: a full run unless a remote cache or cachedir serves it. Not remembered.",
    )
    change.add_argument(
        "--jobserver-fit",
        action="store_true",
        help=argparse.SUPPRESS,  # UX-3042: at its cap too; docs/guides/cli.md has it
    )
    parser.add_argument("cmd", nargs=argparse.REMAINDER, help="The build to run, e.g. -- bst build all.bst.")
    return parser


def capture_env_tokens(args: argparse.Namespace) -> tuple:
    """UX-1302: the per-element flags `snapshot` forwards, as `capture run` spells them."""
    tokens = []
    for spec in args.jobserver_auth_override:
        tokens += ["--jobserver-auth-override", spec]
    for flag, value in (
        ("--lto-cap", args.lto_cap),
        ("--wrapper-dir", args.wrapper_dir),
        ("--wrapper-dir-mode", args.wrapper_dir_mode),
    ):
        if value:
            tokens += [flag, value]
    return tuple(tokens)


def _in_memory(directory: str) -> bool:
    """Whether the mount that holds `directory` keeps its files in memory; False where the kernel does not say."""
    at = os.stat(directory).st_dev
    device = f"{os.major(at)}:{os.minor(at)}"
    with contextlib.suppress(OSError), open("/proc/self/mountinfo", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            mount, _, kind = line.partition(" - ")
            if mount.split()[2] == device:
                return kind.split()[0] in ("tmpfs", "ramfs")
    return False


def _make_fresh_cache() -> Optional[str]:
    """UX-3412: a new cache directory where the user's `TMPDIR` says, else on a disk; `None` where neither is."""
    default = os.path.abspath(tempfile.gettempdir())
    named = any(
        os.path.abspath(os.environ[name]) == default for name in ("TMPDIR", "TEMP", "TMP") if os.environ.get(name)
    )
    homes = (os.environ.get("XDG_CACHE_HOME", ""), os.path.expanduser("~/.cache"))
    for parent in (default, *homes, "/var/tmp"):  # mkdtemp makes a private directory in it
        if not os.path.isabs(parent):  # unset, no home directory known, or one per working directory
            continue
        with contextlib.suppress(OSError):
            if parent != default:
                os.makedirs(parent, mode=0o700, exist_ok=True)
            in_memory = _in_memory(parent)
            if in_memory and not (named and parent == default):
                continue
            free = run_store.human_bytes(shutil.disk_usage(parent).free)
            cache = tempfile.mkdtemp(prefix="bga-fresh-cache-", dir=parent)
            kept = ", kept in memory" if in_memory else ""
            with contextlib.suppress(OSError, ValueError):
                print(f"Fresh cache for this build: {cache} ({free} free{kept}).", file=sys.stderr)
            return cache
    return None


@contextlib.contextmanager
def _fresh_cache(cache: Optional[str], project: str):
    """UX-3223: `cache` as the `XDG_CACHE_HOME` of one capture, removed where that capture kept nothing."""
    if cache is None:
        yield
        return
    before = None
    was = os.environ.get("XDG_CACHE_HOME")
    try:
        before = set(run_store.list_snapshots(project))
        os.environ["XDG_CACHE_HOME"] = cache
        yield
    finally:
        if was is None:
            os.environ.pop("XDG_CACHE_HOME", None)
        else:
            os.environ["XDG_CACHE_HOME"] = was
        if before is not None and set(run_store.list_snapshots(project)) - before:
            with contextlib.suppress(OSError, ValueError):  # a full stderr must not replace the build's exit code
                print(f"Fresh cache: {cache}. It is kept; delete it when you are done.", file=sys.stderr)
        else:
            shutil.rmtree(cache, ignore_errors=True)


@capture_owner.owned
@_in_use()
def main(argv: Optional[list[str]] = None) -> int:
    args = create_parser().parse_args(argv)

    if args.no_progress:
        # UX-183: an environment variable rather than a threaded-through
        # flag, because the phases that draw progress are four modules
        # deep and none of them should learn about argv. `progress`
        # reads it fresh on every ticker.
        os.environ["BGA_NO_PROGRESS"] = "1"

    if args.bundles is not None:
        return _read_bundles(args)

    project = args.project or run_store.project_root()
    if project is None:
        print(
            "Error: no BuildStream project here (no project.conf in this "
            "directory or any parent). Run this from inside a project, or pass "
            "--project PATH.",
            file=sys.stderr,
        )
        return 2

    # `UX-410`: before `--aggregate`, `--list`, `prune` and the capture
    # alike - each of them acts on a store under `project`, and a
    # directory that is not a project has no store to act on.
    #
    # Unconditional, though only `--project` can fail it: a root that
    # `project_root` resolved was found *by* looking for `project.conf`,
    # so it always has one. The first version guarded this with
    # `if args.project:` and a mutation removing that guard changed no
    # behaviour at all - which is the argument for not having written
    # the condition.
    refusal = why_the_project_is_not_one(project)
    if refusal is not None:
        print(refusal, file=sys.stderr)
        return 2

    if args.capacity is not None:
        return _capacity(project, args.capacity, args.format)

    if args.aggregate:
        return _aggregate(project, blend=args.blend, as_json=args.format == "json")

    if args.list:
        return _list(project, as_json=args.format == "json")

    # `prune` is spelled as a bare word, because that is how it reads and
    # how the docs write it: `bga snapshot prune --keep 5`. Its own flags
    # have to be parsed here rather than by the main parser: `cmd` is
    # `argparse.REMAINDER`, so everything after the first positional is
    # swallowed verbatim - which is exactly what the wrapped build needs
    # and exactly what a subcommand does not.
    if args.prune or (args.cmd and args.cmd[0] == "prune"):
        rest = args.cmd[1:] if (args.cmd and args.cmd[0] == "prune") else []
        prune_parser = argparse.ArgumentParser(
            prog="bga snapshot prune",
            formatter_class=_CompactRawHelp,
            description="Delete old snapshots, never @last or @prev.",
        )
        prune_parser.add_argument("--keep", type=int, default=args.keep, metavar="N", help="Keep the newest N.")
        prune_parser.add_argument(
            "--older-than",
            type=float,
            default=args.older_than,
            metavar="DAYS",
            help="Delete snapshots older than DAYS.",
        )
        prune_parser.add_argument(
            "--max-store",
            type=str,
            default=args.max_store,
            metavar="SIZE",
            help="Delete oldest-first until the store is under SIZE (`2G`, `500M`).",
        )
        prune_parser.add_argument(
            "--dry-run", action="store_true", default=args.dry_run, help="Say what would go, delete nothing."
        )
        pruned = prune_parser.parse_args(rest)
        if pruned.keep is None and pruned.older_than is None and pruned.max_store is None:
            print(
                "Error: prune needs --keep N, --older-than DAYS and/or --max-store SIZE. Nothing was deleted.",
                file=sys.stderr,
            )
            return 2
        budget = None
        if pruned.max_store is not None:
            try:
                budget = parse_size(pruned.max_store)
            except ValueError as error:
                print(f"Error: {error}", file=sys.stderr)
                return 2
        if not pruned.dry_run:
            run_store.sweep_loads(project)
        return _prune(project, pruned.keep, pruned.older_than, pruned.dry_run, max_store=budget)

    command = [token for token in args.cmd if token != "--"]
    if not command:
        print("Error: nothing to run. Usage: bga snapshot -- bst build TARGET", file=sys.stderr)
        return 2

    from .bst_native_build_tracer import admission_refusal

    removed = admission_refusal(args.jobserver != "off")  # UX-2611: before bst runs and before any write
    if removed:
        print(removed, file=sys.stderr)
        return 2

    # UX-1080: the ledger starts here, before the doctor's `bst --version` is timed into it;
    # `set_on_row` in `take_snapshot` attaches the writer without discarding it.
    progress.reset_ledger()

    # UX-324: before the sticky config, before the snapshot directory,
    # before the store's .gitignore - all three are writes, and this
    # path is the one that must leave nothing.
    #
    # UX-1080: its own named phase, so `timed_call`'s drain-on-close fallback never credits
    # the doctor's `bst --version` to whichever real phase closes next.
    with progress.timed("before the build", say="Checking bst is ready...", before_build=True):
        # UX-2201: a patched build's named path is judged by the preflight below, not by PATH
        refusal = None if args.bst_patch and os.sep in command[0] else why_the_build_cannot_start(command)
    if refusal is not None:
        print(refusal, file=sys.stderr)
        return 2

    if args.jobserver != "off" and not bst_run_wrapped.is_bst_command(command):
        print(bst_run_wrapped.WRAPPER_JOBSERVER_REFUSAL, file=sys.stderr)
        return 2

    # UX-856: a plan biases the jobserver, so one named without a
    # jobserver running has nothing to bias - refused before any write,
    # the same posture as the two refusals above.
    if args.plan is not None and args.jobserver == "off":
        print(
            "Error: --plan needs --jobserver auto|N - off runs no "
            "jobserver, so a plan has nothing to bias. Nothing was "
            "captured.",
            file=sys.stderr,
        )
        return 2
    if args.jobserver_fit and not args.bst_patch:
        print("Error: --jobserver-fit needs --bst-patch jobserver. Nothing was captured.", file=sys.stderr)
        return 2
    patch_version = None
    if args.bst_patch:
        from .bst_native_build_tracer import BstPatchRefused, bst_patch_preflight, bst_patch_refusal

        patch_refusal = bst_patch_refusal(args.jobserver != "off", "dynamic", args.plan, command, project)
        try:  # the tracer checks again; this one is before the run directory exists
            if patch_refusal is None:
                _, patch_version = bst_patch_preflight(command, dict(os.environ), project)
        except BstPatchRefused as refused:
            patch_refusal = str(refused)
        if patch_refusal is not None:
            print(patch_refusal, file=sys.stderr)
            return 2
    plan_path = None
    if args.plan is not None:
        plan_path, plan_refusal = _resolve_plan(project, args.plan)
        if plan_refusal is not None:
            print(f"Error: {plan_refusal}", file=sys.stderr)
            return 2

    fit = None
    if args.jobserver_fit:
        from bga.cli import resolve_jobserver_ceiling

        from .bst_native_build_tracer import read_build_memory

        slots = resolve_jobserver_ceiling(args.jobserver, command, patched=True)[1]
        if slots:
            fit, said = fit_from_history(
                project, command, slots, read_build_memory(active=True)[0]
            )  # as the pool's gate reads it
            print(f"--jobserver-fit: {said}", file=sys.stderr)

    config = _sticky_config(project, args)
    # `list_runs`, not `list_snapshots`: a capture whose build died
    # before any element completed has no run directory to compare
    # against, and offering it as `@prev` produces an error about a
    # path the user never typed.
    previous = [run for run in run_store.list_runs(project) if not _capture_alive(run)]
    cache = _make_fresh_cache() if args.fresh_cache else None
    if args.fresh_cache and cache is None:
        print(
            "Error: --fresh-cache found only memory-backed or unwritable directories for the build's cache. "
            "Set TMPDIR to a directory on a disk. Nothing was captured.",
            file=sys.stderr,
        )
        return 2
    expected = _expected_baselines(previous)
    with _fresh_cache(cache, project):
        snapshot, build_exit = take_snapshot(
            project,
            command,
            config,
            diagnose=args.diagnose,
            no_inject=args.no_inject,
            recc_metrics=args.recc_metrics,
            inhibit=args.inhibit,
            keep_raw=not args.no_keep_raw,
            jobserver=args.jobserver,
            jobserver_auth=args.jobserver_auth,
            plan=plan_path,
            capture_env_flags=capture_env_tokens(args),
            bst_patch=args.bst_patch,
            bst_patch_version=patch_version,
            fresh_cache=args.fresh_cache,
            fit=fit,
            jobserver_fit=args.jobserver_fit,
        )
        capture_owner.current().mode = capture_owner.CUTTABLE
        lost_a_record, build_exit = _lost_a_record(build_exit)
        wrapper = not bst_run_wrapped.is_bst_command(command)
        from . import bst_native_build_tracer as tracer

        if (wrapper or build_exit) and _no_build_began(snapshot):  # the tracer already said why
            _remove_run_dir(snapshot)
            if wrapper:  # UX-2231: a `bst` command's refusal stays the last line
                print(f"Nothing was kept: {snapshot} was removed.", file=sys.stderr)
            return build_exit or 2

    if args.no_inject:
        # Nothing was captured, so there is nothing to analyze and
        # certainly nothing to compare. Saying so beats an analysis of an
        # empty trace, which would read as a measurement.
        print(
            f"\n--no-inject: the build ran with the shim installed and "
            f"injecting nothing, so this snapshot holds no trace. The "
            f"build exited {build_exit}.\n"
            f"Diagnostics: {os.path.join(snapshot, PLANE2_NAME)}"
            f".diagnostics.jsonl",
            file=sys.stderr,
        )
        _close_tail(snapshot)
        return build_exit or int(lost_a_record)

    run_dir = os.path.join(snapshot, RUN_SUBDIR)

    # UX-1496: the status alone cannot tell this capture's interrupt from a `bst` that exited 143 itself.
    if build_exit in tracer.INTERRUPT_EXIT_STATUSES and build_exit == tracer.last_interrupt_status:
        # UX-157: an interrupt is not a build failure and must not read
        # as one. The capture already salvaged and analyzed whatever
        # completed; what is left is to name the exit for what it was.
        print(
            f"\nInterrupted. The capture was kept in {snapshot}. Whatever "
            f"completed before the interrupt is in the report above, and a "
            f"comparison against this snapshot obeys the same incompleteness "
            f"rules as any unfinished build.",
            file=sys.stderr,
        )
    if not os.path.isdir(run_dir):
        # The capture kept whatever it got (the Plane 2 report is on
        # disk); there is simply nothing to analyze. Say which of the two
        # happened rather than printing an analyzer error.
        print(
            f"\nNo run directory was extracted - the build exited "
            f"{build_exit} and its log has no completed elements to read. "
            f"The Plane 2 capture is in {snapshot}.",
            file=sys.stderr,
        )
        if not args.diagnose and not args.no_inject:
            # UX-147 item 5: the one thing worth saying to someone whose
            # build works under plain `bst` and not here.
            print(
                "Re-run with --diagnose to record what the bwrap shim "
                "received and exec'd; --no-inject then says whether the "
                "rewrite is what breaks it.",
                file=sys.stderr,
            )
        _close_tail(snapshot)
        return build_exit or 1

    print()
    with progress.timed("analyze", say="Analyzing the run..."):
        _, analyzed_result = _analyze(
            run_dir,
            os.path.join(snapshot, PLANE2_NAME),
            publish_to=os.path.join(snapshot, run_store.ANALYSIS_NAME),
            build_exit=build_exit,
        )
    # UX-226: the small slice this snapshot contributes to the store's
    # per-element history. Never fatal - see `write_element_slice`.
    # UX-1072: reuse the analysis `_analyze` already ran instead of a
    # second pass over the same run.
    with progress.timed("element slice", say="Writing the element slice..."):
        write_element_slice(snapshot, run_dir, analysis_result=analyzed_result)

    earlier = _runs_before(project, snapshot)
    if not args.no_compare and (earlier or previous):
        print()
        baseline, skipped = _baseline_for(snapshot, earlier)
        deleted = _deleted_since(snapshot, expected)
        if deleted and (baseline or "") < deleted:
            print(_deleted_notice(deleted, baseline, skipped))
        if skipped:
            print(_walkback_notice(baseline, skipped, snapshot))
        if baseline is not None:
            with progress.timed("compare", say="Comparing against the baseline..."):
                _compare(baseline, snapshot)
    elif not args.no_compare:
        print(
            "\nThis is the first snapshot of this project - make your change "
            "and run the same command again, and the comparison against it "
            "is automatic."
        )

    with progress.timed("store size", say="Weighing the store..."):
        _say_what_it_weighs(snapshot, project)
        _warn_if_large(project)
    _close_tail(snapshot)
    # UX-738: round 100's gate read a complete-looking report next to
    # `assert 255 == 0` with nothing in either stream saying why. This is
    # the last thing printed, so a reader who only sees the tail still
    # meets the number that mattered.
    if build_exit:
        print(_exit_summary_line(build_exit, os.path.join(snapshot, WRAPPED_LOG_NAME)), file=sys.stderr)
    elif lost_a_record and _build_was_stopped():
        print("The build was stopped when its log was refused, so this capture exits 1.", file=sys.stderr)
    elif lost_a_record:
        print("The build succeeded, but this capture lost a record named above, so it exits 1.", file=sys.stderr)
    # The build's own status is the answer, as everywhere else here: a
    # failed build must not look like a successful snapshot.
    return build_exit or int(lost_a_record)


def _sticky_config(project: str, args: argparse.Namespace) -> dict:
    """What was passed wins; what was not is what this project last used.

    A project with no config starts at the recommended setting rather
    than at nothing (UX-126 item 4). Safe because every report records
    what actually ran (UX-95/UX-113), so stickiness cannot make a capture
    *claim* something it did not do.
    """
    config = dict(STICKY_DEFAULTS)
    stored = run_store.read_config(project)
    config.update(stored)
    if args.trace_opens is not None:
        config["trace_opens"] = args.trace_opens
    if args.trace_spine is not None:
        config["trace_spine"] = args.trace_spine
    run_store.write_config(project, config)

    # UX-145: say which remembered flags are in force. Set
    # `--trace-spine=off` once and three weeks later a bare
    # `bga snapshot` still runs spine-off; what ran *is* recorded in the
    # report, but recording a surprise is not preventing one, and the
    # blind spot is otherwise discovered at read time. Printed only when
    # the stored config actually changes something, so the ordinary case
    # stays quiet.
    remembered = {
        key: value
        for key, value in stored.items()
        if key in STICKY_DEFAULTS and value != STICKY_DEFAULTS[key] and getattr(args, key, None) is None
    }
    if remembered:
        flags = " ".join(
            ("--trace-opens" if config["trace_opens"] else "--no-trace-opens")
            if key == "trace_opens"
            else f"--trace-spine={config['trace_spine']}"
            for key in sorted(remembered)
        )
        print(f"Using {os.path.join(run_store.store_dir(project), 'config')}: {flags}", file=sys.stderr)
    return config


# UX-738: the last four thousand characters of a build that could not
# write read as a complete, idle run, and only the exit code disagreed.
# `bst`'s own `OSError`/`PermissionError`/... str already carries the
# path (`[Errno N] <strerror>: '<path>'` is the interpreter's own
# rendering, not this project's), and `bst_run_wrapped.emit` already
# writes every line of it into the wrapped log - nothing reads it back
# out, which is the discard. This is the read-back, over the same tail
# `build_ever_started` already reads rather than a second full parse.
_WRITE_FAILURE_TAIL_BYTES = 65536
_WRITE_FAILURE_RE = re.compile(r"\[Errno \d+\][^:]*: '([^']+)'")


def _write_failure_path(wrapped_log_path: str) -> Optional[str]:
    """The path from `bst`'s own OS-level error, if the log's tail names
    one. `None` on any of: no wrapped log, no such line, an unreadable
    file - a missing answer here is the ordinary case, not a defect."""
    try:
        size = os.path.getsize(wrapped_log_path)
        with open(wrapped_log_path, "rb") as handle:
            handle.seek(max(0, size - _WRITE_FAILURE_TAIL_BYTES))
            tail = handle.read().decode("utf-8", "replace")
    except OSError:
        return None
    path = None
    for match in _WRITE_FAILURE_RE.finditer(tail):
        path = match.group(1)
    return path


def _lost_a_record(status: int) -> tuple[bool, int]:
    """UX-1827: whether the tracer finished the build and lost one of its records, and the build's own exit."""
    from . import bst_native_build_tracer as tracer

    lost = tracer.last_short_build_exit
    return (True, lost) if lost is not None and status == (lost or 1) else (False, status)


def _build_was_stopped() -> bool:
    from . import bst_native_build_tracer as tracer

    return tracer.last_build_stopped


def _exit_summary_line(build_exit: int, wrapped_log_path: str) -> str:
    """The one sentence a scrolled terminal still has to meet.

    `docs/guides/cli.md`'s pass-through contract keeps `build_exit`
    itself unmapped (255 survives); this only adds the sentence nothing
    else states, naming the write path when the log's tail has one.
    """
    where = _write_failure_path(wrapped_log_path)
    named = f" Could not write {where}." if where else ""
    return f"bst exited {build_exit} - the analysis above describes a build that did not complete.{named}"


def _analyze(
    run_dir: str, plane2: str, publish_to: Optional[str] = None, build_exit: int = 0
) -> tuple[int, Optional[object]]:
    """Print the report, publish the same analysis as JSON, and return it.

    `UX-296`: **capture computes, view serves.** `bga view` used to
    re-run this analysis on every page load, which re-parsed the Plane 2
    report - measured 2.9x bytes-to-RAM, ~4.3 GB and ~30 s at the field
    capture's size, twice, before the server bound its socket. The
    analysis happens once, here, where the user is already waiting for a
    build; the page reads what it wrote.

    One analysis, two renderings (`cli.analyzed`), so publishing costs a
    `json.dumps` rather than a second pass. Falls back to the plain CLI
    path if anything about the seam is unavailable - a snapshot whose
    payload was not published is the ordinary older case, and `bga view`
    still renders it.

    `build_exit`: `UX-738`. A capture with zero execution measured on
    the chain *and* a non-zero wrapped exit is not a slow, idle build -
    it is one that could not run, the same class `UX-156` already
    refuses to verdict for a failed element. A legitimate fully-cached
    build also has zero chain execution, which is why the exit code is
    the other half of the conjunction: `build_exit == 0` always prints.

    `UX-1072`: the returned analysis (or `None`, on the plain CLI
    fallback) is what `write_element_slice` reuses instead of a second
    full pass over the same run.
    """
    argv = ["analyze", run_dir]
    if os.path.isfile(plane2):
        argv += ["--plane2", plane2]

    if publish_to is None:
        from bga.cli import main as cli_main

        return cli_main(argv), None

    from bga.cli import analyzed, create_parser
    from bga.report.json import format_json
    from bga.report.text import format_text

    try:
        args = create_parser().parse_args(argv)
        result = analyzed(args, None)
    except SystemExit:
        raise
    except Exception:
        from bga.cli import main as cli_main

        return cli_main(argv), None

    executed_us = (result.attribution or {}).get('execution_on_chain_us') or 0
    if build_exit and not executed_us:
        # UX-156's own grammar ("THIS BUILD DID NOT FINISH"), not a
        # second vocabulary: the verdict below would score idleness on
        # a build that never ran, which is the defect this refuses.
        print(
            "THIS BUILD DID NOT FINISH: zero execution was measured on "
            "the critical path. No attribution verdict is printed for a "
            "build that could not run."
        )
    else:
        print(format_text(result))
    try:
        with open(publish_to, "w", encoding="utf-8") as handle:
            handle.write(format_json(result))
    except OSError:
        # A published payload is a convenience on top of a capture that
        # already succeeded, the rule `write_element_slice` follows.
        pass
    return 0, result


# UX-226: how many elements one snapshot may remember. This is a
# *history*, not an archive - the point is to answer "did my change to
# core.bst help", not to keep a second copy of every report in the
# store. The bound is on the elements that were worth looking at: the
# critical path and the top actions of that run.
SLICE_ELEMENTS_MAX = 24
SLICE_NAME = "element-slice.json"


def write_element_slice(snapshot: str, run_dir: str, analysis_result: Optional[object] = None) -> Optional[dict]:
    """Persist a bounded per-element slice beside the snapshot.

    Written at capture time rather than derived at read time, and the
    reason is `UX-203`'s: the store is read on **every** `bga view`, for
    every snapshot, so a row that needed an analysis would put N full
    analyses in front of a page load. The analysis has already happened
    here - `_analyze` ran a line above - so this costs one small file.

    `UX-1072`: `analysis_result`, when given, is the analysis `_analyze`
    already ran (section=None is a superset of `section='graph'`'s
    signals) - measured 18.62s at 5,002 elements as a second full pass.
    `None` falls back to running the analyzer here, for any caller (or
    test) that has not published one.

    Returns the slice, or `None` when the run could not be analyzed. A
    snapshot with no slice is the ordinary case for anything captured
    before this landed, and the reader is told so rather than shown a
    flat line at zero.
    """
    from pathlib import Path

    from bga.analyzer import BuildEfficiencyAnalyzer

    result = analysis_result
    if result is None:
        try:
            # `graph` is the narrowest section that still produces the
            # signals this slice reads, so the second analysis is the
            # cheapest one that can answer the question.
            result = BuildEfficiencyAnalyzer().analyze(Path(run_dir), section='graph')
        except Exception:
            # A slice is a convenience on top of a capture that already
            # succeeded. It must never be the thing that fails a snapshot.
            return None
    if result is None:
        return None

    signals = getattr(result, 'signals', None) or {}
    durations = signals.get('element_durations') or {}
    from bga import schemas as _schemas

    path = list(_schemas.critical_path_uids(signals))
    # `UX-345`: `signals.critical_path_length` held this same number
    # under a `count` declaration and is gone. `sensitivity` carries it
    # under the name it has always deserved, and `section='graph'`
    # populates it.
    sensitivity = (getattr(result, 'structural', None) or {}).get('sensitivity') or {}
    path_us = sensitivity.get('critical_path_us') or 0
    headline = getattr(result, 'headline', None) or {}
    actions = [entry.get('element_uid') for entry in (headline.get('top_actions') or []) if entry.get('element_uid')]

    # Path first, then whatever the top actions add: an element on the
    # chain is the one a reader is most likely to have worked on, and
    # the order makes the cap drop the least interesting rows.
    wanted, seen = [], set()
    for uid in path + actions:
        if uid in seen:
            continue
        seen.add(uid)
        wanted.append(uid)
        if len(wanted) >= SLICE_ELEMENTS_MAX:
            break

    elements = []
    for uid in wanted:
        duration = durations.get(uid)
        elements.append(
            {
                "element_uid": uid,
                "duration_us": duration,
                # A share of the path, and only for elements on it: an
                # element off the chain has no share of it, and publishing
                # zero would read as "on the path, costing nothing".
                "share_of_path": (duration / path_us) if (uid in path and duration and path_us) else None,
                "on_critical_path": uid in path,
            }
        )
    payload = {
        "elements": elements,
        "elements_considered": len(set(path + actions)),
        "bounded_at": SLICE_ELEMENTS_MAX,
    }
    try:
        with open(os.path.join(snapshot, SLICE_NAME), "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
    except OSError:
        return None
    return payload


def read_element_slice(snapshot: str) -> Optional[dict]:
    """The slice, or `None` for a snapshot written before UX-226.

    One small read, like `_run_measurements` beside it - the store must
    stay cheap enough to build on every page load.
    """
    try:
        with open(os.path.join(snapshot, SLICE_NAME), encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _snapshot_failed(snapshot: str) -> bool:
    """Is this snapshot's build incomplete - failed, or interrupted?

    Read straight out of `run-context.json`'s `build_outcome` (`UX-54`),
    not by analyzing the run: choosing a baseline must not cost a second
    full analysis of every snapshot in the store, and this is the same
    field the analyzer would consult.

    A snapshot that does not say is treated as healthy. `build_outcome`
    is written unconditionally, so its absence means the capture predates
    `UX-54` - and refusing to compare against every older run would be a
    worse failure than the one this prevents.
    """
    path = os.path.join(snapshot, RUN_SUBDIR, "run-context.json")
    try:
        with open(path, encoding="utf-8") as handle:
            outcome = json.load(handle).get("build_outcome") or {}
            unfinished = outcome.get("failed_elements") or outcome.get("interrupted")
    except (OSError, ValueError, AttributeError, RecursionError):
        return os.path.isdir(os.path.dirname(path))  # UX-2682: an extraction that never finished
    # UX-157: interrupted counts too. Both mean "elements that never ran
    # contributed no time", which is the only property the baseline
    # choice cares about.
    return bool(unfinished)


def _built_nothing(snapshot: str) -> bool:
    return run_store.built_nothing(os.path.join(snapshot, RUN_SUBDIR))


def _skipped_because(skipped: list[str], snapshot: Optional[str] = None) -> str:
    """Each kind of skipped snapshot, named with what is wrong with it as a baseline (for `snapshot`)."""
    from bga import counted

    other: dict[str, list[str]] = {}
    if snapshot:
        like = counted.Like.of(os.path.join(snapshot, RUN_SUBDIR))
        for path in skipped:
            why = like.why_not(os.path.join(path, RUN_SUBDIR))
            if why in (counted.OTHER_CLASS, counted.OTHER_HOST, counted.OTHER_KIND):
                other.setdefault(why, []).append(path)
        skipped = [path for path in skipped if not any(path in paths for paths in other.values())]
    unfinished = [p for p in skipped if not _built_nothing(p)]
    cached = [p for p in skipped if _built_nothing(p)]

    def named(paths):
        return ", ".join(os.path.basename(p.rstrip("/")) for p in paths)

    said = []
    if unfinished:
        records = "records a build" if len(unfinished) == 1 else "record builds"
        said.append(f"{named(unfinished)} {records} that did not finish")
    if cached:
        said.append(f"{named(cached)} built nothing, everything was cached")
    said += [f"{named(paths)}: {counted.SAID[why]}" for why, paths in other.items()]
    return "; ".join(said)


def _healthy_baseline(previous, to_compare: bool = True):
    """The most recent snapshot whose build finished, and what was passed.

    `UX-156` item 3. `@prev` keeps its filed meaning - the previous
    snapshot, whatever it is - because that is an alias the user types
    and it must not silently mean something else. What changes is the
    baseline *snapshot* picks on its own, where round 16 measured the
    real damage: a failed run became `@prev`, and the next healthy
    snapshot was compared against wreckage at confidence 0.57 with
    nothing saying so. `UX-2851`: nor against a run that built nothing, whose graph is still one to
    reuse (`to_compare=False`).
    """
    skipped = []
    for candidate in reversed(previous):
        if _snapshot_failed(candidate) or (to_compare and _built_nothing(candidate)):
            skipped.append(candidate)
            continue
        return candidate, list(reversed(skipped))
    return None, list(reversed(skipped))


def _baseline_for(snapshot: str, previous):
    """The run to compare `snapshot` with, and those passed over: the newest that `counted.Like` counts for it.

    Where none counts, the newest that finished: `bga compare` then says why that pair is refused, or marks it.
    """
    from bga import counted

    like = counted.Like.of(os.path.join(snapshot, RUN_SUBDIR))
    for index in range(len(previous) - 1, -1, -1):
        if like.why_not(os.path.join(previous[index], RUN_SUBDIR)) is None:
            return previous[index], list(previous[index + 1 :])
    return _healthy_baseline(previous, to_compare=not _built_nothing(snapshot))


def _runs_before(project: str, snapshot: str) -> list[str]:
    """The runs that started before `snapshot`'s and have ended, oldest first.

    UX-4003: the comparison and `prune` both ask this, so the run that `prune` keeps for a capture is there when it ends:
    from then on the answer is that run or a newer one.
    """
    return [run for run in run_store.list_runs(project) if run < snapshot and not _capture_alive(run)]


def _expected_baselines(previous: list[str]) -> dict[bool, tuple]:
    """UX-4003: at a build's start, the newest healthy run and what it was, for a build of something and for one of nothing."""
    from bga import counted

    found = {to_compare: _healthy_baseline(previous, to_compare)[0] for to_compare in (True, False)}
    return {
        to_compare: (run, run and counted.population(os.path.join(run, RUN_SUBDIR)))
        for to_compare, run in found.items()
    }


def _deleted_since(snapshot: str, expected: dict[bool, tuple]) -> Optional[str]:
    """The run expected for `snapshot`, where it is gone and was of its class, host and kind."""
    from bga import counted

    run, was = expected[not _built_nothing(snapshot)]
    if not run or run_store.has_run(run):
        return None
    return run if counted.Like.of(os.path.join(snapshot, RUN_SUBDIR)).shares(was) else None


def _deleted_notice(deleted: str, baseline: Optional[str], skipped: list[str]) -> str:
    """UX-4003: the baseline of when the build started is gone from the store, and what is used in its place."""
    name = os.path.basename(deleted)
    if skipped:  # `_walkback_notice` follows and names the baseline
        return f"{name}, the baseline when this build started, was deleted since."
    if baseline is None:
        return f"No comparison: {name}, the baseline when this build started, was deleted since, and no other is left."
    return f"Comparing against {os.path.basename(baseline)}: {name}, the baseline when this build started, was deleted since."


def _walkback_notice(baseline: Optional[str], skipped: list[str], snapshot: Optional[str] = None) -> str:
    """What the walk-back says it did, and why.

    `UX-164` item 2: the sentence was built for a plural list and read
    broken for the common single-skip case. `UX-176`: extracted from
    `main` so a guard can render both shapes instead of asserting that
    both wordings appear in the source - which they do whichever branch
    is reachable.
    """
    if baseline is None:
        return (
            f"No comparison: no previous snapshot is a baseline. {_skipped_because(skipped, snapshot)}. A duration delta against "
            f"one is not a measurement. `bga compare` on an explicit pair still works."
        )
    return (
        f"Comparing against {os.path.basename(baseline.rstrip('/'))} "
        f"rather than the previous snapshot: {_skipped_because(skipped, snapshot)}."
    )


def _compare_refs(baseline_snapshot: str, candidate_snapshot: str) -> str:
    """The aliases that name *this* pair, or the stamps that do.

    `UX-164` item 1. This printed `@prev @last` unconditionally - and
    after a `UX-156` walk-back, `@prev` resolves to the snapshot that was
    *skipped* (it has a `run/`, so `list_runs` includes it). Pasting the
    suggested command reproduced exactly the wreckage comparison the
    walk-back exists to prevent, and got a refusal instead of the
    comparison printed above it.

    On a long-running project failed and interrupted runs are the store's
    common tenants, so the hint was wrong more often than right precisely
    where `UX-156` matters most.
    """
    project = run_store.project_root(baseline_snapshot) or os.path.dirname(
        os.path.dirname(os.path.dirname(baseline_snapshot))
    )
    runs = run_store.list_runs(project)
    aliases = {}
    if runs:
        aliases[os.path.abspath(runs[-1])] = "@last"
    if len(runs) > 1:
        aliases[os.path.abspath(runs[-2])] = "@prev"

    def ref(snapshot: str) -> str:
        alias = aliases.get(os.path.abspath(snapshot))
        # The stamp-prefix grammar already exists, so a snapshot with no
        # alias still has a short name the user can type.
        return alias or "@" + os.path.basename(snapshot.rstrip("/"))

    return f"{ref(baseline_snapshot)} {ref(candidate_snapshot)}"


def _read_analysis(snapshot: str) -> dict:
    """The published `analyze.json` beside a snapshot, or `{}`.

    `{}` for a snapshot with no published analysis (predates `UX-296`,
    or its build never completed) - the same absent-fact posture
    `read_element_slice` takes, and cheap enough for the compare path.
    """
    try:
        with open(os.path.join(snapshot, run_store.ANALYSIS_NAME), encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _jobserver_label(analysis: dict) -> str:
    """`off` / `auto (4)` / `n (4, seed 2)` from one side's
    `run_instance.jobserver` (`UX-851`/`UX-858`) - `off` for a snapshot
    that predates the fact, `seed` only shown when the snapshot has it."""
    job = (analysis.get("run_instance") or {}).get("jobserver") or {}
    mode = job.get("mode") or "off"
    ceiling = job.get("ceiling")
    if ceiling is None:
        return mode
    seed = job.get("seed")
    return f"{mode} ({ceiling}, seed {seed})" if seed is not None else f"{mode} ({ceiling})"


def _jobserver_compare_line(baseline_snapshot: str, candidate_snapshot: str) -> str:
    """The one-glance line `bga snapshot`'s pair asks for (UX-856), beside
    `bga compare`'s own two-line `jobserver ...` header
    (`format_compare_text`) for each side separately."""
    baseline = _jobserver_label(_read_analysis(baseline_snapshot))
    candidate = _jobserver_label(_read_analysis(candidate_snapshot))
    return f"jobserver: {baseline} -> {candidate}"


def _compare(baseline_snapshot: str, candidate_snapshot: str) -> int:
    """The loop's whole point, and the reason the store exists.

    Through `bga compare` itself, so UX-78's refusals apply unchanged: a
    cross-mode pair says so rather than comparing. Both Plane 2 reports
    are passed because the store has them - joining yesterday's report to
    today's run is precisely the mistake this item exists to remove, and
    the store is the only place that knows which is which.
    """
    from bga.cli import main as cli_main

    argv = ["compare", os.path.join(baseline_snapshot, RUN_SUBDIR), os.path.join(candidate_snapshot, RUN_SUBDIR)]
    for flag, snapshot in (("--baseline-plane2", baseline_snapshot), ("--candidate-plane2", candidate_snapshot)):
        plane2 = os.path.join(snapshot, PLANE2_NAME)
        if os.path.isfile(plane2):
            argv += [flag, plane2]
    print(f"$ bga compare {_compare_refs(baseline_snapshot, candidate_snapshot)}   # {' '.join(argv[1:3])}")
    print(_jobserver_compare_line(baseline_snapshot, candidate_snapshot))
    return cli_main(argv)


def store_listing(project: str, window: Optional[int] = None) -> dict:
    """The store as data - one `store/v1` document.

    `UX-196`: the text listing and `--format json` are rendered from
    *this*, so the viewer's store trend and `--list` cannot disagree
    about what is on disk. Incomplete captures are listed rather than
    hidden - they occupy the disk the size warning is about - but they
    carry no alias, because they are not what `@last` resolves to.

    `UX-528`: `window` keeps the last N rows for a caller that draws
    them. `count` and `total_bytes` stay facts about the whole store -
    they are what the page says it is showing a window of - and `shown`
    is how many rows came back. A listing is O(N) by definition, so
    `--list` passes no window; the page does.
    """
    from bga import schemas, store_aggregate

    snapshots = run_store.list_snapshots(project)
    runs = run_store.list_runs(project)
    aliases = {}
    if runs:
        aliases[runs[-1]] = "@last"
    if len(runs) > 1:
        aliases[runs[-2]] = "@prev"

    rows = []
    for path in snapshots[-window:] if window else snapshots:
        has_run = run_store.has_run(path)
        measured = _run_measurements(path) if has_run else {}
        rows.append(
            {
                "stamp": os.path.basename(path),
                "path": os.path.abspath(path),
                "bytes": run_store.snapshot_size_bytes(path),
                "alias": aliases.get(path),
                "has_run": has_run,
                # UX-156/157/185's three ways to be incomplete, so the trend
                # can mark them rather than drawing them as measurements.
                "incomplete_reason": _incomplete_reason(path) if has_run else None,
                # UX-324: "never started" and "started and produced nothing"
                # are different problems and used to print the same sentence.
                "started": build_ever_started(path),
                # UX-203: what the trend was always supposed to plot. The
                # view drew `bytes` - so "is this project drifting" was
                # answered by disk usage, which is not the question. Read
                # straight off run-context rather than analysed, because
                # this runs for every snapshot on every `bga view`.
                "total_duration_us": measured.get("total_duration_us"),
                "cache_hit_rate": measured.get("cache_hit_rate"),
                # `UX-594`: what this run waited before it started, and why
                # there is no number when there is not - never a zero.
                "queue_wait_us": measured.get("queue_wait_us"),
                "queue_wait_absent_reason": measured.get("queue_wait_absent_reason"),
                # UX-226: what this run cost the elements worth watching.
                # `None`, not `[]`, for a snapshot captured before this
                # existed - the section says "no history" rather than
                # drawing a flat line at zero.
                "elements": (read_element_slice(path) or {}).get("elements"),
                # UX-296: the capacity scalars, read from the small file the
                # capture wrote beside its report. `{}` for a snapshot older
                # than that sidecar - the aggregate names the command that
                # produces one rather than parsing 1.5 GB to find out.
                "resource": run_store.read_resource_profile(path),
                # UX-234: which machine measured this, as the one compact
                # label UX-186's compared fields reduce to. The *label*
                # rather than the manifest, because this row is drawn for
                # every snapshot on every `bga view` and a manifest per row
                # is a page-weight tax for a string the reader wants. A
                # capture older than the manifest gets the "unknown host"
                # class, which is a different claim from "the same machine
                # as the others".
                "host_class": store_aggregate.host_class(measured.get("host_manifest")),
            }
        )
        # UX-898/UX-903: and what build it declared itself to be, off
        # the same one small read. The block rather than its label,
        # because the aggregate publishes the declaration and a label
        # cannot be read back into one. Absent on every capture that
        # declared nothing, so the listing is byte-identical to today's.
        if measured.get("build_class"):
            rows[-1]["build_class"] = measured["build_class"]
        if _capture_alive(path):  # UX-4006: absent on every other row
            rows[-1]["in_progress"] = True
        # UX-1078: bga's own tail beside the build; absent before tail.json.
        rows[-1].update(_tail_measurements(path))
    # The first row of a window has runs before it: read newest first, and no more than the verdicts take.
    _mark_verdicts(rows, map(measured_run, reversed(snapshots[: len(snapshots) - len(rows)])))
    listing = {
        "project": os.path.abspath(project),
        "snapshots": rows,
        "count": len(snapshots),
        "shown": len(rows),
        # Sum of file sizes, so it is a little under `du` (which also
        # counts directory entries) and matches `du --apparent-size`.
        "total_bytes": sum(row["bytes"] for row in rows)
        + sum(run_store.snapshot_size_bytes(path) for path in snapshots[: len(snapshots) - len(rows)]),
    }
    # UX-1276: absent with no declared rate, so an undeclared store lists as before.
    rate = build_rate.build_rate(project)
    if rate:
        listing["build_rate"] = rate
    return schemas.stamp(listing, schemas.STORE)


def measured_run(snapshot: str) -> dict:
    """What a verdict and an element's history read of an earlier run: `store_listing`'s fields, from one small file."""
    from bga import store_aggregate

    has_run = run_store.has_run(snapshot)
    measured = _run_measurements(snapshot) if has_run else {}
    return {
        "incomplete_reason": _incomplete_reason(snapshot) if has_run else None,
        "total_duration_us": measured.get("total_duration_us"),
        "cache_hit_rate": measured.get("cache_hit_rate"),
        "host_class": store_aggregate.host_class(measured.get("host_manifest")),
        "build_class": measured.get("build_class"),
    }


def _tail_measurements(snapshot: str) -> dict:
    """`bga_tail_us` (the phases' sum) and `build_wall_us`, each absent
    where `tail/v1` does not carry it."""
    from bga.ingest.loader import MAX_SPAN_US

    tail = run_store.read_tail(snapshot) or {}
    phases = tail.get("phases")
    out = {"build_wall_us": tail.get("build_wall_us")}
    if isinstance(phases, list):
        out["bga_tail_us"] = progress.tail_us(phases)
    return {key: us for key, us in out.items() if type(us) is int and 0 <= us <= MAX_SPAN_US}


def _mapping(value) -> dict:
    return value if isinstance(value, dict) else {}


def _run_measurements(snapshot: str) -> dict:
    """Duration and cache hit rate for one snapshot, cheaply.

    `UX-203`. Both come out of `run-context.json`, which is one small
    read: `wall_clock` carries the horizon, and `queue_summary`'s build
    queue carries what BuildStream skipped - a skipped build is a cache
    hit, which is the same thing `bga analyze` reports and the only
    cache signal a capture records without Plane 3.

    Everything is optional: a capture from before a field existed
    yields `None`, and the trend draws a gap rather than a zero.
    """
    path = os.path.join(snapshot, run_store.RUN_SUBDIR, "run-context.json")
    try:
        with open(path, encoding="utf-8") as handle:
            context = json.load(handle)
    except (OSError, ValueError):
        return {}
    if not isinstance(context, dict):
        return {}

    from bga.ingest.loader import MAX_SPAN_US, queue_wait_us

    out = {}
    clock = _mapping(context.get("wall_clock"))
    start, end = clock.get("start_us"), clock.get("end_us")
    if isinstance(start, int) and isinstance(end, int) and 0 <= end - start <= MAX_SPAN_US:
        out["total_duration_us"] = end - start

    # UX-234: read here rather than in a second pass, because this is
    # already the one small read of run-context that every row makes.
    manifest = context.get("host_manifest")
    if manifest:
        out["host_manifest"] = manifest

    # UX-898/UX-903: the declared build class, from the same read.
    declared = context.get("build_class")
    if declared:
        out["build_class"] = declared

    # `UX-594`: the seam the capture recorded, read from the same one
    # small read. A capture older than it carries neither key.
    seam = context.get("queue_seam")
    if isinstance(seam, dict):
        out["queue_wait_us"] = queue_wait_us(context)
        out["queue_wait_absent_reason"] = seam.get("absent_reason")

    build = _mapping(_mapping(context.get("queue_summary")).get("build"))
    processed, skipped = build.get("processed"), build.get("skipped")
    if isinstance(processed, int) and isinstance(skipped, int):
        total = processed + skipped
        if total:
            out["cache_hit_rate"] = skipped / total
    return out


def _mark_verdicts(rows: list[dict], older: Iterable[dict] = ()) -> None:
    """Give each row a `verdict_kind` against the runs before it.

    `UX-203` asked for "the verdict vs its walk-back baseline", and its
    log claimed "the trend's colouring cannot disagree with what `bga
    compare` would say about the same pair". **That was an over-claim**,
    and `UX-214` measured it: only `compute_band` was shared. This
    function classified on the widened band's edges alone, emitted
    `within_band` - a value outside `schemas.VERDICT_KINDS` - and had no
    `UX-170` disputed-region branch at all.

    The disagreement, on the exact case the band view exists to teach:
    baselines `[100, 100, 100, 100, 200]` give a band of `[99, 101]`
    with one set edge outside it, and a candidate of `150` was coloured
    **regressed** here while `bga compare` on the same pair answered
    `within_observed_range` and declined the claim.

    One chain now: `classify_against_band`, the same function compare
    calls. The band is widened with the *median* as the reference
    total, because that is what "the baseline" means for a set rather
    than for one positional run - the widening reference differs, the
    classification does not.

    `None` below `MIN_BASELINE_RUNS`, where there is no band to judge
    against, and for any run that is not a measurement at all.

    `UX-4004`: the runs before it of its own build class and host, and of its kind (`counted`).
    `UX-4005`: the last `STORE_BAND_WINDOW` of them; `older` is what came before `rows`, newest first.
    """
    from bga.compare import classify_against_band, compute_band, widen_band

    for row in rows:
        row["verdict_kind"] = None
    for row, history in _histories(rows, older):
        band = compute_band(history)
        if band is not None:
            row["verdict_kind"] = classify_against_band(row["total_duration_us"], widen_band(band, band["median_us"]))


def _histories(rows: list[dict], older: Iterable[dict]) -> list[tuple[dict, list[float]]]:
    """Each finished row with the durations it is judged by; `older` is read only until every row has its own."""
    from bga import buildclass, counted
    from bga.compare import STORE_BAND_WINDOW

    waiting: dict[tuple, list[tuple]] = {}  # by class and host: each row that still lacks runs, and those it has
    histories = []

    def newest_first():
        yield from ((row, True) for row in reversed(rows))
        earlier = iter(older)
        while any(waiting.values()) and (row := next(earlier, None)) is not None:
            yield row, False

    for row, judged in newest_first():
        duration = row.get("total_duration_us")
        if duration is None or row.get("incomplete_reason"):
            continue
        was, empty = _kind_and_cached(row.get("cache_hit_rate"))
        population = waiting.setdefault((row.get("host_class"), buildclass.key(row.get("build_class"))), [])
        for kind, cached, history in population:
            if counted.kinds_match(kind, was) and (cached or not empty):
                history.append(duration)
        population[:] = [asker for asker in population if len(asker[2]) < STORE_BAND_WINDOW]
        if judged:
            history: list[float] = []
            population.append((was, empty, history))
            histories.append((row, history))
    return histories


def _kind_and_cached(hit_rate: Optional[float]) -> tuple[Optional[str], bool]:
    """A row's `run_mode`, and whether it built nothing, from the share of its elements that were cached."""
    if hit_rate is None:
        return None, False
    return ("incremental" if hit_rate else "full"), hit_rate == 1


def _incomplete_reason(snapshot: str):
    """Why this snapshot is not a measurement, or None.

    Read straight off the run context rather than recomputed, so the
    one accessor `UX-185` consolidated stays the only answer.

    The first version passed the *run directory* to `load_run_context`,
    which takes the run-context **file** - and caught bare `Exception`,
    so every row came back `None` and the listing quietly said no
    snapshot was ever incomplete. Both halves are fixed: the path is
    right, and the catch names the three failures a listing should
    survive (an unreadable file, a malformed one, an older schema)
    rather than hiding a typo.
    """
    from bga.exceptions import IngestionError
    from bga.ingest.loader import load_run_context

    context = os.path.join(snapshot, run_store.RUN_SUBDIR, "run-context.json")
    try:
        return load_run_context(context).incomplete_reason
    except (OSError, IngestionError, json.JSONDecodeError, KeyError, AttributeError, TypeError):
        return None  # the last two: a member of the wrong JSON type, which must cost one row


def _aggregate(project: str, blend: bool = False, as_json: bool = False) -> int:
    """UX-234: the store as a distribution.

    Exit `EXIT_CODE_MISMATCHED_RUNS` when the store mixes host classes
    and no blended figure was asked for - `UX-186`'s grammar, and the
    same code `bga compare` refuses a cross-host pair with, because it
    is the same refusal: these runs do not describe one thing.
    """
    from bga import store_aggregate
    from bga.cli import EXIT_CODE_MISMATCHED_RUNS

    document = store_aggregate.read(project, blend=blend)
    if as_json:
        print(json.dumps(document, indent=2))
    else:
        for line in store_aggregate.render(document):
            print(line)
    if document.get("refusal") and not blend:
        return EXIT_CODE_MISMATCHED_RUNS
    return 0


def _capacity(project: str, spec: str, fmt: str = "text") -> int:
    """`UX-595`: builders and the store's service times, as a model.

    Exit `EXIT_CODE_MISMATCHED_RUNS` on a store of more than one host
    class, for the reason `--aggregate` does: a queue over two service
    times is two queues, and no fleet-wide number is published.
    """
    from bga import capacity_model
    from bga.cli import EXIT_CODE_MISMATCHED_RUNS

    parsed = capacity_model.parse_capacity(spec)
    if parsed is None:
        print(
            f"Error: --capacity takes N,RATE - a builder count of at "
            f"least 1 and an arrival rate above 0. Got {spec!r}.",
            file=sys.stderr,
        )
        return 2
    document = capacity_model.read(project, *parsed)
    # `UX-613`: `capacity-model/v1`, so a pipeline can act on the answer
    # the printout gives a human. The exit code is the same either way -
    # a cross-host store is refused in both spellings.
    if fmt == "json":
        print(json.dumps(document, indent=2))
    else:
        for line in capacity_model.render(document):
            print(line)
    return EXIT_CODE_MISMATCHED_RUNS if document.get("refusal") else 0


def _tail_cell(row: dict) -> str:
    """`  build 34.7s + bga 5.6s, queued 665.0s`, each part where the capture has it."""
    build = row.get("build_wall_us")
    build = row.get("total_duration_us") if build is None else build
    tail, waited = row.get("bga_tail_us"), row.get("queue_wait_us")
    ran = " + ".join(f"{who} {us / 1e6:.1f}s" for who, us in (("build", build), ("bga", tail)) if us is not None)
    said = [part for part in (ran, f"queued {waited / 1e6:.1f}s" if waited is not None else "") if part]
    return f"  {', '.join(said)}" if said else ""


def _read_bundles(args: argparse.Namespace) -> int:
    """`UX-900`: a tree of bundles read as a store, from a copy deleted on exit."""
    from bga import bundle, scratch

    if args.capacity is None and not args.aggregate and not args.list:
        print("Error: --bundles reads a store: pass --list, --aggregate or --capacity N,RATE.", file=sys.stderr)
        return 2
    with scratch.directory("bga-bundles-") as project:
        try:
            bundle.Tree(args.bundles, project).read_all()
        except bundle.BundleError as error:
            print(f"Error: {error}", file=sys.stderr)
            return 2
        if args.capacity is not None:
            return _capacity(project, args.capacity, args.format)
        if args.aggregate:
            return _aggregate(project, blend=args.blend, as_json=args.format == "json")
        return _list(project, as_json=args.format == "json", where=args.bundles)


def _list(project: str, as_json: bool = False, where: Optional[str] = None) -> int:
    """Everything on disk, with the aliases resolution would give it."""
    listing = store_listing(project)
    if as_json:
        print(json.dumps(listing, indent=2))
        return 0

    where = where or project
    if not listing["snapshots"]:
        print(f"No snapshots in {where}. `bga snapshot -- bst build TARGET` takes one.")
        return 0
    print(f"{plural(listing['count'], 'snapshot')} in {where}:")
    for row in listing["snapshots"]:
        if row.get("in_progress"):
            suffix = f"  {row['alias'] or ''}".rstrip() + "  (this capture is still in progress)"
        elif not row["has_run"] and row["started"] is False:
            # UX-324: the build was never launched. Saying "produced no
            # elements" of a build that never ran sends the reader to
            # look at their project instead of at their machine.
            suffix = "  (the build never started - nothing was captured)"
        elif not row["has_run"]:
            suffix = "  (no run directory - the build produced no elements)"
        elif row["alias"]:
            suffix = f"  {row['alias']}"
        else:
            suffix = ""
        if row["incomplete_reason"] and not row.get("in_progress"):
            suffix += f"  ({row['incomplete_reason']})"
        # UX-159: the size belongs next to the name. Without it the user
        # is told the store is large and left to guess which snapshot is
        # the heavy one.
        print(f"  {row['stamp']:<18}{run_store.human_bytes(row['bytes']):>9}{_tail_cell(row)}{suffix}")
    print(f"  {'total':<18}{run_store.human_bytes(listing['total_bytes']):>9}")
    if not any(row["queue_wait_us"] is not None for row in listing["snapshots"]):
        late = any(row["queue_wait_absent_reason"] == "request_after_start" for row in listing["snapshots"])
        why = "a build was asked for later than it started, so check the clocks" if late else "not recorded"
        print(f"  Wait in the queue: {why}. Set BGA_REQUESTED_AT to when a build was asked for, and capture it.")
    return 0


def _protected(project: str) -> set:
    """Snapshots `prune` must never delete.

    `@last` and `@prev` because they are what the next `bga compare`
    resolves to - and, `UX-167`, **the newest healthy run**, because that
    is what `UX-156`'s walk-back will choose as the next comparison's
    baseline.

    Round 17 hit the contradiction live: in a store whose two newest
    run-bearing snapshots were a failed run and an interrupted one,
    `prune --keep 2` protected exactly those two and offered to delete
    the store's only healthy snapshot. The two features were arguing -
    the walk-back saying "the newest runs are not measurements", prune
    saying "the newest runs are the ones worth keeping". The walk-back
    is right about which one the next comparison needs.

    The extra directory is only kept when the aliased two are unhealthy,
    so a store of healthy runs prunes exactly as before.

    The `baseline` config key that used to be read here is gone: nothing
    in production ever wrote it, so it guarded a phantom (`UX-167`).
    Protecting the walk-back's actual target covers what it was for.
    """
    runs = run_store.list_runs(project)
    keep = set(runs[-2:])
    if all(_snapshot_failed(run) or _built_nothing(run) for run in runs[-2:]):
        healthy, _skipped = _healthy_baseline(runs)
        if healthy:
            keep.add(healthy)
    return keep


_SIZE_SUFFIXES = {"": 1, "K": 1024, "M": 1024**2, "G": 1024**3, "T": 1024**4}


def parse_size(text: str) -> int:
    """`"2G"` -> bytes. `UX-300`'s `--max-store`.

    Binary multiples, which is what `human_bytes` prints, so a figure
    read off one command can be typed into the other. A bare number is
    bytes.
    """
    cleaned = text.strip().upper().rstrip("B")
    suffix = cleaned[-1:] if cleaned[-1:] in _SIZE_SUFFIXES else ""
    number = cleaned[: len(cleaned) - len(suffix)] if suffix else cleaned
    try:
        value = float(number)
    except ValueError:
        raise ValueError(
            f"{text!r} is not a size. Write bytes, or a number with K, M, G or T - `--max-store 2G`."
        ) from None
    if value < 0:
        raise ValueError(f"{text!r} is negative; a store cannot be.")
    return int(value * _SIZE_SUFFIXES[suffix])


def over_budget(
    snapshots: list[str], budget: int, protected: set, size_of, in_flight: "set | frozenset" = frozenset()
) -> list[str]:
    """The oldest snapshots to delete to bring a store under `budget`.

    `UX-300`. The keep-set is not negotiable - `@last` and `@prev` are
    what the next comparison reads - so the budget is met out of what
    is left, oldest first, and a store whose protected snapshots alone
    exceed it is reported rather than emptied. Pricing, not policy:
    this returns a list, and the caller is the one that deletes.
    `in_flight` (a capture still writing) counts in the total and is never listed.
    """
    total = sum(size_of(path) for path in snapshots)
    doomed = []
    for path in snapshots:  # oldest first, as the store lists them
        if total <= budget:
            break
        if path in protected or path in in_flight:
            continue
        doomed.append(path)
        total -= size_of(path)
    return doomed


def _locked(handle) -> bool:
    try:
        fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    except OSError:
        return False
    return False


def _capture_alive(snapshot: str) -> bool:
    """True while the command that wrote this snapshot's marker runs: it holds the lock, or it had none and its pid lives.

    A missing, unreadable, absurd or dead-pid marker is a husk; `PermissionError` means alive.
    """
    try:
        with open(os.path.join(snapshot, CAPTURE_PID_NAME), encoding="utf-8") as handle:
            if _locked(handle):
                return True
            written = handle.read()
        if written.endswith("\n"):
            return False
        pid = int(written)
    except (OSError, ValueError):
        return False
    if pid <= 0:
        return False  # 0 and negatives name process groups, not a writer
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True
    except (OSError, OverflowError):
        return False
    return True


def _just_made(snapshot: str) -> bool:
    """A directory with nothing in it, by its stamp under 10 s old: its command is about to write the marker."""
    made = run_store.stamp_time(os.path.basename(snapshot))
    try:
        return made is not None and time.time() - made < 10 and not os.listdir(snapshot)
    except OSError:  # its command refused to build and removed it
        return False


#: UX-4021: how long a class that nobody builds any more keeps its last run, where `--older-than` does not say.
JUDGE_DAYS = 30


def _judged_by(project: str, older_than) -> set:
    """UX-4021: the last run of each class, host and kind that is young enough: what its next build is judged by."""
    from bga import counted

    since = time.time() - (JUDGE_DAYS if older_than is None else older_than) * 86400
    newest = {
        counted.population(os.path.join(run, RUN_SUBDIR)): run
        for run in run_store.list_runs(project)
        if _captured_at(run) >= since
    }
    newest.pop(None, None)
    return set(newest.values())


def _for_the_budget(snapshots: list, budget: int, kept: set, judges: set, in_flight: set) -> tuple[set, list]:
    """`judges` by age among what the budget would take, and what it takes: those only after everything else."""
    size_of = {s: run_store.snapshot_size_bytes(s) for s in snapshots}.__getitem__
    asked = judges & set(over_budget(snapshots, budget, kept, size_of, in_flight))
    taken: list = []
    for untouched in (kept | judges, kept):
        left = [s for s in snapshots if s not in taken]
        taken += over_budget(left, budget, untouched, size_of, in_flight)
    # One that had to go may have made room for what went before it: judges first, and the newest of each.
    room = budget - sum(size_of(s) for s in snapshots if s not in taken)
    for path in taken[::-1]:
        if size_of(path) <= room:
            taken.remove(path)
            room -= size_of(path)
    return asked, taken


def _baselines_in_use(project: str, in_flight: set) -> set:
    """UX-4003: the run each capture in progress will be compared with, whatever build it turns out to be."""
    from bga import counted

    keep, populations = set(), {}
    for snapshot in in_flight:
        before = _runs_before(project, snapshot)
        keep.update(_healthy_baseline(before, to_compare)[0] for to_compare in (True, False))
        newest = {}  # its class, host and kind are recorded at its end, so the last run of each may be its baseline
        for run in before:
            if run not in populations:
                populations[run] = counted.population(os.path.join(run, RUN_SUBDIR))
            newest[populations[run]] = run
        newest.pop(None, None)
        keep.update(newest.values())
    return keep - {None}


def _say_baselines(baselines: set, judges: set) -> None:
    for kept, why in (
        (baselines, "what a capture in progress may be compared with"),
        (judges, "what the next build of its class, kind and host would be judged by"),
    ):
        if kept:
            print(f"kept {', '.join(sorted(map(os.path.basename, kept)))} - {why}")


def _captured_at(snapshot: str) -> float:
    """UX-4002: when a snapshot was taken, by its stamp. A copied or restored directory has the copy's date."""
    stamped = run_store.stamp_time(os.path.basename(snapshot))
    return os.path.getmtime(snapshot) if stamped is None else stamped


def _say_kept(project: str, skipped: list[str]) -> None:
    """UX-4162: each kept snapshot beside the reason it was kept."""
    aliased = set(run_store.list_runs(project)[-2:])
    for kept, why in (
        ([s for s in skipped if s in aliased], "@last/@prev, which the next comparison needs"),
        (
            [s for s in skipped if s not in aliased],
            "the newest build that finished, which the next build is compared with",
        ),
    ):
        if kept:
            print(f"kept {', '.join(map(os.path.basename, kept))} - {why}")


def _prune(
    project: str, keep: Optional[int], older_than: Optional[float], dry_run: bool, max_store: Optional[int] = None
) -> int:
    """Delete snapshots by age, count or total size, never the ones
    still referred to.

    `UX-159` item 3. The store had exactly one management affordance - a
    note at 2 GB advising hand-deletion - and no command that deletes
    anything.

    `UX-300` added the third question. Age and count are proxies for the
    one a disk actually asks: a nightly capture that grew from 4 MB to
    2 GB makes `--keep 5` mean something different every month, and
    `--max-store 20G` means the same thing forever.
    """
    snapshots = run_store.list_snapshots(project)
    if not snapshots:
        print(f"No snapshots in {project}.")
        return 0
    protected = _protected(project)
    in_flight = {s for s in snapshots if _capture_alive(s) or _just_made(s)}
    baselines = _baselines_in_use(project, in_flight) - protected

    # UX-167: a snapshot with no run directory - an interrupted capture
    # from before UX-157, or a `--no-inject` session - is not in
    # `list_runs`, not aliased, and not useful to anything. `--keep 2`
    # used to leave those standing while deleting run-bearing snapshots,
    # which is the store keeping exactly the wrong things.
    # An in-flight capture has no run/ until extraction: neither husk nor live, but still in the budget.
    husks = [s for s in snapshots if not run_store.has_run(s) and s not in in_flight]
    live = [s for s in snapshots if run_store.has_run(s)]

    doomed = list(husks)
    if keep is not None:
        doomed.extend(live[:-keep] if keep > 0 else list(live))
    if older_than is not None:
        cutoff = time.time() - older_than * 86400
        doomed.extend(s for s in live if _captured_at(s) < cutoff)
    # Before the budget, which counts what stays on the disk.
    doomed = [s for s in dict.fromkeys(doomed) if s not in protected | baselines | in_flight]
    # UX-4021: spared from age and count; a budget takes these too, but last.
    judges = _judged_by(project, older_than) - protected - baselines - in_flight
    spared, doomed = judges & set(doomed), [s for s in doomed if s not in judges]
    if max_store is not None:
        # Applied to what the other rules leave, so `--keep 5
        # --max-store 20G` means "the newest five, and under 20 GiB" -
        # the stricter of the two, not the second overruling the first.
        surviving = [s for s in snapshots if s not in set(doomed)]
        asked, taken = _for_the_budget(surviving, max_store, protected | baselines, judges, in_flight)
        doomed.extend(taken)
        spared = (spared | asked) - set(taken)

    skipped = [s for s in snapshots if s in protected]
    if not doomed:
        print(
            f"Nothing to prune: {plural(len(snapshots), 'snapshot')}, "
            f"{len(skipped)} of them @last, @prev or the newest build that finished."
        )
        _say_baselines(baselines, spared)
        if max_store is not None:
            held = run_store.store_size_bytes(project)
            print(
                f"  {run_store.human_bytes(held)} on disk, "
                f"{'over' if held > max_store else 'within'} the "
                f"{run_store.human_bytes(max_store)} asked for."
                + (
                    " Everything above it is @last, @prev, the newest build that finished, still being captured, or the baseline of a capture in progress."
                    if held > max_store
                    else ""
                )
            )
        return 0

    freed = 0
    husk_count = sum(1 for path in doomed if path in set(husks))
    for path in doomed:
        size = run_store.snapshot_size_bytes(path)
        freed += size
        print(f"{'would delete' if dry_run else 'deleted'} {os.path.basename(path)}  {run_store.human_bytes(size)}")
        if not dry_run:
            shutil.rmtree(path, ignore_errors=True)
    print(f"{'would free' if dry_run else 'freed'} {run_store.human_bytes(freed)} from {run_store.runs_dir(project)}")
    if max_store is not None:
        # What the budget leaves, said plainly: a run still over it
        # after deleting everything deletable is a fact the caller
        # needs, not a silent partial success.
        remaining = sum(run_store.snapshot_size_bytes(path) for path in snapshots if path not in set(doomed))
        print(
            f"  {run_store.human_bytes(remaining)} would remain"
            if dry_run
            else f"  {run_store.human_bytes(remaining)} remains"
        )
        if remaining > max_store:
            print(
                f"  still over the {run_store.human_bytes(max_store)} "
                f"asked for - what is left is @last, @prev, the newest build that finished, "
                f"still being captured, or the baseline of a capture in progress."
            )
    if husk_count:
        # Counted separately because they are a different thing: not old
        # captures, but captures that never produced anything.
        print(f"  ({husk_count} of those held no run directory)")
    _say_kept(project, skipped)
    _say_baselines(baselines, spared)
    return 0


# Past this, the store is worth a word rather than a policy: the user
# deletes what they do not want, and a size warning is enough (UX-126's
# Out of Scope says so explicitly).
_SIZE_WARN_BYTES = 2 * 1024 * 1024 * 1024


def _say_what_it_weighs(snapshot: str, project: str) -> None:
    """What this capture cost on disk, and what the store now holds.

    `UX-300`. A field snapshot reached ~2 GB and nothing on the capture
    path said so: the size was discoverable by `bga snapshot --list`,
    which is a command you run *after* you have wondered. Five nightly
    captures are a quota incident scheduled in advance, and the first
    thing that makes it visible is the capture saying what it just
    wrote.

    Always, not only past a threshold. A number every time is what lets
    a reader notice the run that grew; a warning that fires once at
    2 GB tells them only that they are already there - which is the
    shape `_warn_if_large` keeps, one line further down, because "you
    are past the point where this matters" is a different sentence from
    "this one cost 4.7 MB".
    """
    try:
        size = run_store.snapshot_size_bytes(snapshot, use_cache=False)
        total = run_store.store_size_bytes(project)
        count = len(run_store.list_snapshots(project))
    except OSError:
        return
    print(
        f"\nThis snapshot: {run_store.human_bytes(size)}. "
        f"{run_store.runs_dir(project)}: "
        f"{run_store.human_bytes(total)} over {plural(count, 'snapshot')}.",
        file=sys.stderr,
    )
    raw = os.path.join(snapshot, RAW_LOG_NAME)
    if os.path.isfile(raw) and size:
        share = os.path.getsize(raw) / size
        if share >= 0.5:
            # UX-300 re-measured `UX-188`'s ratio at scale and found the
            # ratio unchanged (9.0% of the uncompressed log at 200,000
            # processes, against 8-12% then) while its *meaning* moved:
            # `UX-297` took the per-process records out of the report,
            # so the raw log is no longer a fraction of a snapshot
            # beside a large report - it is the snapshot. Said out loud
            # because `--no-keep-raw` looks like a small saving and is
            # now the whole one, at the price of a run whose timeline
            # can never be rendered again.
            print(
                f"  {share * 100:.0f}% of that is the raw Plane 2 log, "
                f"which is what the timeline is rendered from. "
                f"`--no-keep-raw` drops it and the timeline with it.",
                file=sys.stderr,
            )


def _warn_if_large(project: str) -> None:
    size = run_store.store_size_bytes(project)
    if size >= _SIZE_WARN_BYTES:
        print(
            f"\nNote: {run_store.runs_dir(project)} holds "
            f"{size / 1024**3:.1f} GB. `bga snapshot prune --keep 5` "
            f"deletes all but the newest five, and never @last or @prev.",
            file=sys.stderr,
        )


if __name__ == "__main__":
    sys.exit(main())
