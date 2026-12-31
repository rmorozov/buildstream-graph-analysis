#!/usr/bin/env python3
"""UX-11: real per-process visibility *inside* a single BuildStream
element's "Running commands" span - `bga`'s own element-level log never
records more than one START/SUCCESS pair per element, so a `make -j8`'s
own internal parallelism (or lack of it) is otherwise invisible from
outside the sandbox. See docs/backlog/scenarios/UX-0011-native-build-system-
profiler-tool.md for the full design history: five brainstormed
options, an external contribution's `LD_PRELOAD` + `bwrap` PATH-shadow
proxy design, a risk-reduction spike that resolved the cache-key risk
favorably and confirmed the static-binary coverage gap as real, and a
Deep Experiment that proved the interception mechanism end-to-end
against a real `cmake`+`make`+`gcc` build (119 real per-process traces,
including real evidence of `-j4` concurrency) - refuting a second
external review's unnecessary "nested proxy" elaboration in the
process (no `buildbox-run-bubblewrap` binary exists to shadow in real
BuildStream 2.7.0; the naive single-layer shadow already works).

This is deliberately a **separate, standalone tool** from `bga`'s own
`analyze` pipeline (same rationale as tools/bst_checkout_cost.py's own
Background: this data has no shared horizon with a BuildStream element
trace - it's a different timeline, one level down inside a single
element's sandbox).

Mechanism (validated for real, not theoretical - see UX-11's Deep
Experiment Findings):
- A `bwrap` shim (tools/native_trace/bwrap_shim.py) placed ahead of the
  real `/usr/bin/bwrap` in `$PATH` re-parses BuildStream's own generated
  bwrap argv and injects one `--bind` (a host-writable trace directory)
  plus `--setenv LD_PRELOAD <hook.so>`, positioned *after* BuildStream's
  own root-filesystem bind so it survives being overlaid.
- The injected shared library (compiled from the checked-in
  tools/native_trace/hook.c) records a real wall-clock START line at
  process load and an END line at process exit, for every dynamically-
  linked process the sandbox execs - including compiler-driver internals
  like `cc1plus`/`as`/`ld`/`collect2`, not just the outer `cmake`/`make`
  wrappers.
- Every timestamp is `CLOCK_MONOTONIC` - the same shared kernel clock
  for every process on the system, `bwrap --unshare-pid` sandbox or not
  (bwrap does not unshare `CLONE_NEWTIME` by default) - so no extra
  cross-process time correlation is needed.

Known, deliberately un-papered-over limitation (UX-11's Risk 2, real and
confirmed, not hypothetical): `LD_PRELOAD` only affects dynamically-
linked executables. A statically-linked toolchain component (musl-based
builds, some Rust/Go tooling, `busybox`) produces no trace entry and no
error - there is no reliable way for this tool to detect its own
absence from outside, so `run`'s report always carries a fixed
disclaimer rather than a false claim of complete coverage - see
`STATIC_BINARY_DISCLAIMER` below.

Usage:
    python3 -m tools.bst_native_build_tracer run PROJECT_DIR trace.json -- bst build core.bst
    python3 -m tools.bst_native_build_tracer report trace.json --raw-log trace.log
"""

HELP = """Trace what runs *inside* each element's sandbox (Plane 2).

A BuildStream log records one START/SUCCESS pair per element, so a
`make -j8`'s own parallelism is invisible from outside. This runs a real
`bst` command with an LD_PRELOAD hook and a PATH-shadowed `bwrap` shim and
reports the per-process picture: who ran, for how long, at what concurrency.

Full background:
https://github.com/rmorozov/buildstream-graph-analysis/blob/main/docs/guides/real-project.md
"""
import argparse
import array
import atexit
import bisect
import contextlib
import dataclasses
import errno
import fnmatch
import functools
import gzip
import hashlib
import heapq
import io
import itertools
import json
import math
import operator
import os
import platform
import posixpath
import re
import select
import shutil
import signal as _signal
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zlib
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence, Set
from typing import Any, NamedTuple, Optional, Union

from bga import progress

# `UX-297`: the report's contract, owned by the module that describes the
# shape rather than by the writer - which is how `bga.contracts` finds it.
from bga.plane2 import SCHEMA as PLANE2_SCHEMA
from bga.plane2 import name_decisions, shortfall
from bga.plural import plural

from . import cache_servers, cache_watch, capture_folder, capture_owner, process_tree, sandbox_daemons, stdio_sink
from .bst_run_wrapped import (
    LOGGED_ENV,
    NO_BST_BUILD_EXIT,
    WRAPPER_JOBSERVER_REFUSAL,
    Launched,
    LogIsNoFile,
    LogRefused,
    NoBstBuild,
    ShimWillNotRun,
    _bst_global_options,
    closed_after,
    is_bst_command,
    open_log,
    recorded_bst_argv,
    refuse_no_file,
    run_wrapped,
    run_wrapper_command,
    shutdown_build_group,
    sleep_held_off,
    start_build,
    tell_the_captures_around,
    wait_open,
)
from .bst_show_beside import ShowBeside, casd_log_dir, predict_max_jobs, ready_casd_logs, serial_reason
from .bst_show_to_graph import FIELD_SEP, RECORD_SEP, _parse_yaml_mapping
from .jobserver import (
    JOBSERVER_POOL_INTERVAL_S,
    JOBSERVER_SERIES_CAP,
    SPARE_FDS,
    BstPatchRefused,
    Pool,
    PoolSpec,
    PoolStopped,
    bind_cpu_sampler,
    bind_pid_to_element_reader,
    bst_patch_describe,
    bst_patch_preflight,
    capped_width,
    fit_proxies_under_fd_limit,
    follow_sandbox_roots,
    host_refused,
    iter_jsonl_rows,
    jobserver_auth_style,
    keeper_argv,
    kind_job_env,
    load_model_sensors,
    opening_seed,
    opening_share,
    read_build_memory,
    read_cgroup_limit_bytes,
    read_decision_rows,
    read_jobserver_decisions,
    read_plan_peak_rss,
    read_plan_slack,
    regular_file,
    report_block,
    sandbox_children,
    sandbox_tree,
    say_pool,
    subpool_fd,
    summarize_jobserver_ledger,
    summarize_jobserver_tokens_by_element,
    teardown_signals,
    tokens_by_element,
)

#: UX-901: re-exported so the tracer stays the boundary's one importer: tests resolve `tracer.<name>`,
#: and `tools/jobserver_preflight.py` reads `SPARE_FDS`, `kind_job_env` and `subpool_fd` here.
__all__ = [
    "JOBSERVER_SERIES_CAP",
    "SPARE_FDS",
    "kind_job_env",
    "summarize_jobserver_ledger",
    "subpool_fd",
    "summarize_jobserver_tokens_by_element",
    "tokens_by_element",
]
from .native_trace import bazel_clients, pool_escapes, recc_cost, recc_worth, slot_memory, source_subtree
from .native_trace import prebuilt as native_prebuilt
from .native_trace.bwrap_shim import (
    _AUTH_OVERRIDE_STYLES,
    _COMPILER_SAFE_POLICIES,
    _FD_DIRECT_POLICIES,
    build_root_key,
    digest_command_lines,
)
from .native_trace.bwrap_shim import __file__ as _bwrap_shim_source
from .reuse import log as reuse_log

STATIC_BINARY_DISCLAIMER = (
    "LD_PRELOAD only affects dynamically-linked executables. Any "
    "statically-linked process invoked inside the sandbox (e.g. a "
    "musl-based toolchain, busybox, some Rust/Go tooling) ran but "
    "produced no trace entry, silently — this tool cannot detect its "
    "own absence. Treat the process list below as a lower bound, not an "
    "exhaustive trace, unless the toolchain being profiled is known to "
    "be entirely dynamically-linked (the common case for a real C/C++ "
    "gcc/clang toolchain)."
)

_HOOK_C = os.path.join(os.path.dirname(__file__), "native_trace", "hook.c")
_SPINE_C = os.path.join(os.path.dirname(__file__), "native_trace", "spine.c")
_TOKEN_C = native_prebuilt.source_path("token.c")
_JSGATE_C = native_prebuilt.source_path("jsgate.c")


class TraceError(RuntimeError):
    pass


_HEAD: list[tuple[str, float, str]] = []  # UX-2354: (step, seconds, prebuilt|compiled|before) paid before bst execs


@contextlib.contextmanager
def head_printed():
    """At bst's exec, one line: each step paid before it, its seconds, and where its binary came from."""
    steps = ", ".join(f"{name} {how} {seconds:.2f}s" for name, seconds, how in _HEAD)
    print(f"bga head: {steps or 'none'}; total {sum(seconds for _, seconds, _ in _HEAD):.2f}s", file=sys.stderr)
    _HEAD.clear()
    yield


def _stage(build_dir: str, name: str, purpose: str, argv_of) -> str:
    """`name` in build_dir: the wheel's prebuilt one while its stamp matches (UX-1373), else compiled (UX-11)."""
    out, began = os.path.join(build_dir, name), time.monotonic()
    prebuilt = native_prebuilt.find(name)
    if prebuilt is not None:
        shutil.copy2(prebuilt, out)
    else:
        source = native_prebuilt.source_path(native_prebuilt.SOURCES[name])
        result = subprocess.run(argv_of(c_compiler(purpose), out), capture_output=True, text=True)
        if result.returncode != 0:
            raise TraceError(f"failed to compile {source}:\n{result.stderr}")
    how = "compiled" if prebuilt is None else "prebuilt"
    _HEAD.append((name.split(".")[0].removeprefix("bga-"), time.monotonic() - began, how))
    return out


_MODELLED_MARK = ".modelled."  # tools.vcpu.wrap.MARK, which is not imported without the flag
_MODELLED_OUTPUTS = ("output", "raw_log", "wrapped_log", "invocation_log", "cpu_samples", "argv_log", "host_samples")


class ModelRefusal(TraceError):
    """UX-2273: a modelled capture refused before its pool opens; `main` exits 2."""


def c_compiler(purpose: str) -> list:
    """The compiler argv a capture builds its hook and spine with; `bga doctor` asks the same."""
    cc, reason = native_prebuilt.compiler()
    if cc is None:
        raise TraceError(f"{reason} - required to build the {purpose}")
    return cc


def compile_hook(build_dir: str) -> str:
    """The hook in build_dir: the wheel's prebuilt one while its stamp matches hook.c (UX-1373), else compiled (UX-11)."""
    return _stage(build_dir, "hook.so", "LD_PRELOAD hook", native_prebuilt.hook_argv)


def compile_spine(build_dir: str) -> str:
    """UX-106: compile the ptrace spine, statically, fresh into
    `build_dir`.

    Static for the same reason the spine exists: it runs *inside* the
    sandbox, and a sandbox assembled from a project's own elements may
    have no dynamic loader at all - `examples/01`'s is busybox and
    nothing else. A dynamically-linked tracer would fail to start
    exactly where the static blind spot is worst.

    Compiled fresh, or the wheel's prebuilt one while it matches its
    source, the same rule `compile_hook` follows (UX-11, UX-1373).
    """
    return _stage(build_dir, "spine", "ptrace spine", native_prebuilt.spine_argv)


def compile_token(build_dir: str) -> str:
    """UX-1512: the jobserver token helper the wrappers exec, static and beside the spine, built like it."""
    return _stage(build_dir, "bga-token", "jobserver token helper", native_prebuilt.token_argv)


def compile_jsgate(build_dir: str) -> str:
    """UX-1854: the gate a minted make's pool is fed through, a preload built like the hook; UX-1856: the shim loads it
    when the bind holds it."""
    return _stage(build_dir, "jsgate.so", "jobserver gate", native_prebuilt.jsgate_argv)


def _bwrap_past_the_shims() -> Optional[str]:
    """The first `bwrap` on PATH that is no bga shim. The shim of a capture around this one reads the environment this one
    sets, where the real `bwrap` would be itself: it ran itself for ever (UX-2531)."""
    for entry in os.environ.get("PATH", os.defpath).split(os.pathsep):
        found = shutil.which("bwrap", path=entry or os.curdir)
        if found is None:
            continue
        with contextlib.suppress(OSError), open(found, "rb") as handle:
            if handle.read(2) == b"#!" and b"BST_TRACE_REAL_BWRAP" in handle.read():
                continue
        return os.path.abspath(found)
    return None


def install_bwrap_shim(shim_dir: str) -> str:
    """Copy the checked-in shim script into shim_dir as a file literally
    named `bwrap`, executable - PATH lookup only cares about the
    filename, not where it lives.

    UX-147: the shebang is rewritten to this interpreter's absolute path.
    It shipped as `#!/usr/bin/env python3`, which makes the exec depend
    on the PATH of whatever process `buildbox-run` hands the sandbox -
    and if that PATH has no `python3`, the exec fails inside a layer that
    reports only `returncode 1`. `sys.executable` is the interpreter
    already running this capture, so there is no lookup left to fail.
    """
    real_bwrap = _bwrap_past_the_shims()
    if real_bwrap is None:
        raise TraceError("no real bwrap found on PATH - required for the shim to fall back to")
    write_bwrap_shim(shim_dir)
    return real_bwrap


#: UX-1519: the shim's jobserver policy, spliced whole into the written shim - which ships as one file.
_SHIM_POLICY_SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobserver", "shim_policy.py")
SHIM_POLICY_BEGIN, SHIM_POLICY_END = "# >>> shim_policy", "# <<< shim_policy\n"


def splice_shim_policy(shim: str, policy: str) -> str:
    """`shim` with the lines from its `# >>> shim_policy` marker to its end marker replaced by `policy`, markers kept."""
    head, begin, rest = shim.partition(SHIM_POLICY_BEGIN)
    marked, end, tail = rest.partition(SHIM_POLICY_END)
    if not begin or not end:
        raise TraceError("the bwrap shim has no shim_policy markers to splice its jobserver policy into")
    policy = policy if policy.endswith("\n") else policy + "\n"
    return head + begin + marked.split("\n", 1)[0] + "\n" + policy + end + tail


def write_bwrap_shim(shim_dir: str) -> str:
    """Materialize the shim as `<shim_dir>/bwrap`, executable.

    Split out of `install_bwrap_shim` (`UX-147` follow-up): resolving the
    *real* bwrap and writing the shim are two different things, and only
    the first needs bubblewrap installed. The tests for what this file
    contains - an absolute shebang, an exec that answers its own probe, a
    fall-through when the environment is missing - are about this half,
    and requiring a bwrap binary made all four fail in the one CI matrix
    that has none, which is exactly where they most needed to run.
    """
    shim_path = os.path.join(shim_dir, "bwrap")
    with open(_bwrap_shim_source, encoding="utf-8") as handle:
        source = handle.read()
    with open(_SHIM_POLICY_SOURCE, encoding="utf-8") as handle:
        source = splice_shim_policy(source, handle.read())
    if source.startswith("#!"):
        source = f"#!{sys.executable}\n" + source.split("\n", 1)[1]
    with open(shim_path, "w", encoding="utf-8") as handle:
        handle.write(source)
    st = os.stat(shim_path)
    # bst runs the shim as this user; the owner's bit is all PATH needs.
    os.chmod(shim_path, st.st_mode | stat.S_IXUSR)
    return shim_path


def _fit_proxy_fds(elements: int) -> None:
    """UX-1464: refuse before any FIFO exists, not EMFILE mid-creation."""
    try:
        fit_proxies_under_fd_limit(elements)
    except ValueError as error:
        raise TraceError(str(error)) from error


class CaptureInterrupted(TraceError):
    """The user stopped the capture; whatever was traced was kept.

    `UX-157`. A distinct class rather than a return code because the
    caller has a different job in this case - salvage and say so - and
    because `130` arriving as an ordinary exit status is exactly how
    an interrupt got mistaken for a build failure before.
    """

    def __init__(
        self,
        message: str,
        raw_log_refused: Optional[str] = None,
        fault: Optional[OSError] = None,
        kept: Optional[str] = None,
    ):
        super().__init__(message)
        self.kept = kept  # UX-2682: where the refused raw log still is, unless the user cut its copy
        self.raw_log_refused = raw_log_refused  # set when no Plane 2 trace survived the copy-out
        self.fault = fault  # the first teardown write the OS refused, when one did


class BookRefused(OSError):
    """UX-1827: the build finished with `returncode` and a teardown write failed; the raw log is out, so a report can follow."""

    def __init__(self, first: Exception, returncode: int):
        if isinstance(first, OSError):
            super().__init__(first.errno, first.strerror or str(first), first.filename)
        else:
            super().__init__(f"{type(first).__name__}: {first}")
        self.returncode = returncode


def _trace_disk_filled(lost_books: list, project_dir: str) -> bool:
    """UX-2682: a book on the trace's own disk was refused for space, as a line of the hook's may have been."""
    device = _TRACE_DEVICE.get(os.path.abspath(project_dir))
    for target, error in lost_books:
        if isinstance(error, TraceCutShort):
            return True
        if getattr(error, "errno", None) not in (errno.ENOSPC, errno.EDQUOT):
            continue
        with contextlib.suppress(OSError):
            if device is not None and os.stat(os.path.dirname(os.path.abspath(target))).st_dev != device:
                continue
        return True
    return False


def _books_note(stop: CaptureInterrupted, output: str) -> str:
    """Where the interrupted capture's books are, and the teardown write the OS refused, when one was."""
    note = f"The books the capture copied out are beside {output}."
    fault = stop.fault
    if fault is not None:
        code = f" (errno {fault.errno})" if fault.errno else ""  # a wrapped non-OSError carries none
        note += (
            f" The OS refused {fault.filename or 'a teardown write'}: {fault.strerror or fault}{code};"
            " that book is short or absent."
        )
    return note


_CAPTURE_INTERRUPTED = "the capture was interrupted; the trace captured so far was kept"


#: UX-1496: the exit statuses a capture stopped by a signal returns; `bga snapshot` reads them.
INTERRUPT_EXIT_STATUSES = frozenset(
    128 + int(sig) for sig in (_signal.SIGHUP, _signal.SIGINT, _signal.SIGQUIT, _signal.SIGTERM)
)


#: The status this process's last capture returned for its own interrupt; a `bst` exiting 143 by itself never sets it.
last_interrupt_status: Optional[int] = None

#: UX-1827: the build's own exit when this process's last capture finished it and lost a record, so returned 1 for 0.
last_short_build_exit: Optional[int] = None

#: UX-2682: that build was stopped because its log was refused, whatever exit it (or its wrapper) then gave.
last_build_stopped = False


def _readable_log(path: Optional[str]) -> Optional[str]:
    """UX-1931: `path`, or None for a FIFO or a terminal: its bytes went to whoever read it, and opening it would wait."""
    if path is None:
        return None
    if not os.path.lexists(path):  # none was made for a `bst` that no shim saw, or the script removed it
        print(f"{path} is not there, so nothing is read back from the build's log.", file=sys.stderr)
        return None
    with contextlib.suppress(OSError):
        mode = os.stat(path).st_mode
        if not (stat.S_ISREG(mode) or os.path.samefile(path, os.devnull)):
            print(f"{path} is no regular file, so nothing is read back from the build's log.", file=sys.stderr)
            return None
    return path


def _interrupt_name() -> str:
    """The signal that stopped this capture: the owner's first, SIGINT for a KeyboardInterrupt no signal raised."""
    return _signal.Signals(capture_owner.current().first or _signal.SIGINT).name


def _interrupt_status() -> int:
    global last_interrupt_status
    last_interrupt_status = 128 + int(_signal.Signals[_interrupt_name()])
    return last_interrupt_status


def _owned(run):
    """UX-1931: `run` under this process's signal owner - the entry point's, or its own for a library caller."""

    @functools.wraps(run)
    def wrapped(*args, **kwargs):
        if capture_owner.current().live or threading.current_thread() is not threading.main_thread():
            return run(*args, **kwargs)
        owner = capture_owner.Owner()
        try:
            owner.install()
            returned = owner.opened(run, *args, **kwargs)
        finally:
            owner.leave()
        if owner.first is not None:  # recorded after `run`'s last look
            raise CaptureInterrupted(_CAPTURE_INTERRUPTED)
        return returned

    return wrapped


@contextlib.contextmanager
def _naming(target: str):
    """A teardown error names the file it was writing: an OSError in `filename` (ENOSPC carries none), any other in a note."""
    try:
        yield
    except OSError as error:
        if error.filename is None:
            error.filename = target
        raise
    except Exception as error:  # UX-1978: any other teardown error names its file too
        getattr(error, "add_note", len)(f"while writing {target}")  # 3.11+ always has it; pyright reads 3.9
        raise


@contextlib.contextmanager
def _book(target: str, failed: Optional[list]):
    """UX-1827: one write of the teardown; `(target, error)` is kept in `failed` (None raises it), ending no other.

    A failed one leaves no file: neither half of this run's book nor an earlier run's may be read as the whole."""
    try:
        with _naming(target):
            yield
    except Exception as error:
        _discard(target)
        if failed is None:
            raise
        failed.append((target, error))


@contextlib.contextmanager
def _lost_when_refused(target: str, failed: list):
    """`_book` for a write that leaves what is at `target` as it is."""
    try:
        yield
    except OSError as error:
        failed.append((target, error))


def _special(path: str) -> bool:
    """Whether `path` is there and is no regular file: a device or a FIFO is opened once, by its writer."""
    return os.path.exists(path) and not os.path.isfile(path)


def _discard(target: str) -> None:
    """Remove a regular file, through a link; never a device."""
    with contextlib.suppress(OSError):
        if stat.S_ISREG(os.stat(target).st_mode):
            try:
                os.remove(os.path.realpath(target))
            except OSError:  # its directory is not ours to write in: emptied, no half of it reads as the whole
                os.truncate(target, 0)


def _gone(target: str) -> None:
    """No earlier build's rows at `target`; raises where the OS lets it be neither removed nor emptied."""
    _discard(target)
    if os.path.isfile(target) and os.path.getsize(target):
        open(target, "w").close()


class NoBuildStarted(TraceError):
    """UX-2802: the capture was refused after its pool opened and before `bst` ran."""


class _Husks:
    """UX-2802: the outputs a capture opens early, to refuse what cannot be written, without a change to one that is there;
    those this made and nobody filled go again when no build began."""

    def __init__(self, begun: Callable[[], bool]):
        self.begun, self.made = begun, {}

    def __enter__(self):
        return self

    def check(self, path: str) -> None:
        try:
            with open(path, "x") as handle:
                self.made[path] = os.fstat(handle.fileno())
        except FileExistsError:
            open(path, "a").close()

    def __exit__(self, *_exc):
        for path, made in self.made.items() if not self.begun() else ():
            with contextlib.suppress(OSError):
                now = os.lstat(path)
                if os.path.samestat(now, made) and not now.st_size:
                    os.unlink(path)
        return False


def _books_beside(invocation_log_path: Optional[str], diagnostics_path: Optional[str]) -> list:
    """Those two, and what an earlier capture put beside each: recc's sidecar, and what each sandbox said."""
    said = f"{diagnostics_path}.stderr" if diagnostics_path else ""
    names = os.listdir(said) if os.path.isdir(said) else []
    beside = [recc_cost.sidecar_path(invocation_log_path)] if invocation_log_path else []
    beside += [path for name in names if (path := os.path.join(said, name)).endswith(".stderr") or os.path.islink(path)]
    return [invocation_log_path, diagnostics_path, *beside]


def _sidecars(report: str) -> list:
    """Each file a capture may put at `report`'s own name, whatever its flags."""
    from bga.run_store import RESOURCE_NAME

    return [f"{report}{end}" for end in (*capture_folder.SIDECARS, f".{RESOURCE_NAME}")]


def _anyones(path: str) -> bool:
    """Whether captures that share nothing may all name `path`: a device, or what this process was given open."""
    return _special(path) or capture_folder.is_callers(path)


def _locked_names(args, direct: bool, invocation_log: Optional[str], cpu_samples: Optional[str]) -> tuple:
    """What `_earlier_files` moves for `args`, those written through a link and those made anew.

    `plane2-resource.json` is shared by the captures of one directory, and a name beside a device by those that write none."""
    names = [args.output, args.run_dir, args.raw_log, args.argv_log, invocation_log, args.host_samples, cpu_samples]
    if not _anyones(args.output):
        names += _sidecars(args.output)
    else:  # UX-3961: the refusal names one of them, so only what this run writes
        ends = [".diagnostics.jsonl"] if args.diagnose or args.no_inject else []
        ends += [".jobserver_ledger.jsonl", ".jobserver_status.json"] if args.jobserver else []
        ends += [".jobserver_broker_status.json"] if args.jobserver and args.plan else []
        names += [f"{args.output}{end}" for end in ends]
    if invocation_log and not _anyones(invocation_log):
        names.append(recc_cost.sidecar_path(invocation_log))
    anew = _run_files(args.run_dir)
    (names if direct else anew).append(args.wrapped_log)
    return names, anew


def _earlier_files(books: list, anew: list, raw_log_path: str, report: Optional[str], again) -> capture_folder.Earlier:
    """UX-3752: what an earlier capture may have left at this one's names, whatever flags either was given."""
    beside = []
    if report and not _anyones(report):
        from bga.run_store import RESOURCE_NAME

        beside = [*_sidecars(report), os.path.join(os.path.dirname(os.path.abspath(report)), RESOURCE_NAME)]
        said = f"{report}{capture_folder.SIDECARS[0]}.stderr"
        names = {capture_folder.base_of(name) for name in os.listdir(said)} if os.path.isdir(said) else set()
        beside += [os.path.join(said, name) for name in sorted(names) if name.endswith(".stderr")]
    # a link beside the diagnostics is a sandbox's, and what it leads to is anyone's
    books = [path for path in (*books, *beside) if path and not (_in_said(path) and os.path.islink(path))]
    books, anew, again = (
        [path for path in some if path and os.path.dirname(path) not in _OUR_SCRATCH] for some in (books, anew, again)
    )
    return capture_folder.Earlier(books, anew, raw_log_path, report, again)


def _in_said(path: str) -> bool:
    return os.path.dirname(path).endswith(".stderr")


def _run_files(run_dir: Optional[str]) -> list:
    """UX-3020: the files an extraction writes in `run_dir`."""
    from .bst_extract_run import RUN_FILES

    return [os.path.join(run_dir, name) for name in RUN_FILES] if run_dir else []


def _clear_run(run_dir: Optional[str]) -> None:
    """Remove each run file there: a link itself, never what it leads to; one that may not be removed is emptied."""
    for path in _run_files(run_dir):
        with contextlib.suppress(OSError):
            found = os.lstat(path)
            if not (stat.S_ISREG(found.st_mode) or stat.S_ISLNK(found.st_mode)):
                continue
            try:
                os.unlink(path)
            except OSError:
                if stat.S_ISREG(found.st_mode) and found.st_nlink == 1:  # else it is a file elsewhere too
                    os.truncate(path, 0)


def _missing_parents(path: str) -> list:
    """The directories that `os.makedirs(path)` will make, the deepest first."""
    missing = []
    while path and not os.path.lexists(path):
        missing.append(path)
        path = os.path.dirname(path)
    return missing


def _move_in(new: str, run_dir: str) -> None:
    """The run files of `new` into `run_dir`, which is there: `graph.json` last, for no run is read without it."""
    for path in reversed(_run_files(run_dir)):
        if os.path.lexists(path) and not os.path.islink(path) and not os.path.isfile(path):
            raise FileExistsError(errno.EEXIST, "not a regular file", path)
        with contextlib.suppress(FileNotFoundError):
            os.replace(os.path.join(new, os.path.basename(path)), path)


@contextlib.contextmanager
def _extracting(near: str, run_dir: str, owner):
    """A directory in `near` for the extraction of `run_dir`, whose lock this capture holds: one that is there already is a
    killed capture's (UX-3774)."""
    of = hashlib.sha256(os.fsencode(os.path.basename(os.path.realpath(run_dir)))).hexdigest()[:16]  # a name may be long
    named = f".extracting-{of}-"
    for name in os.listdir(near):
        if name.startswith(named) and re.fullmatch(r"[0-9a-f]{32}", name[len(named) :]):
            shutil.rmtree(os.path.join(near, name), ignore_errors=True)
    made = os.path.join(near, named + uuid.uuid4().hex)
    try:
        os.mkdir(made, 0o700)
        yield made
    finally:
        with owner.held():
            shutil.rmtree(made, ignore_errors=True)


@contextlib.contextmanager
def _whole_run_or_none(run_dir: str):
    """UX-3020: a new directory for an extraction, whose files are renamed into `run_dir` once it has ended: they write
    through no link. One that did not end leaves none, nor a directory it made, and `run_dir` is made at the end, in one
    rename: being there is being whole (UX-3752)."""
    asked, run_dir = run_dir, os.path.realpath(run_dir)  # `..` as the kernel reads it
    was_there, owner = os.path.isdir(run_dir), capture_owner.current()
    near = run_dir if was_there else os.path.dirname(run_dir)
    parents, whole = _missing_parents(near), False
    try:
        os.makedirs(near, exist_ok=True)
        with _extracting(near, run_dir, owner) as made:
            new = os.path.join(made, "run")  # the extraction drops the `.size` beside it, which here is no one's
            yield new
            with owner.held():  # a signal waits for all of it, and undoes no whole run
                if was_there:
                    _move_in(new, run_dir)
                else:
                    os.makedirs(new, exist_ok=True)
                    os.rename(new, run_dir)  # over no other capture's: a directory that holds anything refuses it
                whole = True
        os.makedirs(asked, exist_ok=True)  # `missing/../run` is read again under that name
    except BaseException:
        with owner.held():
            if not whole and was_there:
                _clear_run(run_dir)
            for path in parents if not whole else ():
                with contextlib.suppress(OSError):
                    os.rmdir(path)
        raise


@contextlib.contextmanager
def _claimed(owner, raw_log_path: str, books: list, earlier: capture_folder.Earlier):
    """The last step before the build: a signal seen by now starts none, and from here no row at a named path is an earlier
    build's (UX-2803), whatever ends this process."""
    owner.opened(bool)
    earlier.set_aside()
    if earlier.emptied:
        said = ", ".join(earlier.emptied)
        print(
            f"Warning: the disk has no room for an earlier capture's log beside this one's, so it is gone: {said}",
            file=sys.stderr,
        )
    if not _special(raw_log_path):
        open(raw_log_path, "w").close()
    for path in filter(None, books):
        if _in_said(path) and os.path.islink(path):
            with contextlib.suppress(OSError):
                os.unlink(path)  # a sandbox made it, and what it leads to is anyone's
        else:
            _discard(path)  # a file alone: a directory of the user's is no record of ours
    yield


@contextlib.contextmanager
def _a_cut_after_the_books_is_an_interrupt(state):
    """A KeyboardInterrupt leaving the capture once its teardown began (the scratch's removal) is `CaptureInterrupted`."""
    try:
        yield
    except KeyboardInterrupt as cut:
        torn, fault, refused = state()
        if not torn:
            raise
        raise CaptureInterrupted(_CAPTURE_INTERRUPTED, raw_log_refused=refused, fault=fault) from cut


class ScratchError(TraceError):
    """`.bga/tmp` could not be created, and no fallback was usable."""


@contextlib.contextmanager
def capture_scratch(project_dir: str, prefix: str):
    """A temporary directory under the project's `.bga/tmp`, removed after.

    UX-155, filed from a real report: this used to be
    `tempfile.TemporaryDirectory()`, so the shim, `hook.so` and the
    spine landed wherever `TMPDIR` pointed - and the shim has to be
    *executed* from there. On a machine whose temp mount is `noexec`
    that fails inside `buildbox-run`, where the error is swallowed.

    `TMPDIR` is the wrong knob to reach for, in both directions. It is
    inherited by every service `bst` starts, so changing it to suit one
    directory bga owns also reconfigures `buildbox-casd` and the
    sandbox. The user who reported this was told by our own error text
    to set it, set it to a *relative* path, and got

        error in mkdtemp, errno: no such file or directory

    out of `buildbox-casd` - because Python's `tempfile` treats an
    unusable `TMPDIR` as a candidate and silently falls back, while the
    C++ `mkdtemp` underneath takes it literally after the daemon has
    `chdir`'d away.

    So: bga's scratch goes where bga's other state already goes. The
    fallback to `TMPDIR` remains for a project directory that cannot be
    written to, but it is now the exception and it announces itself,
    rather than being the default nobody could see.
    """
    from bga.run_store import ensure_store_ignored, scratch_dir

    # `UX-405`: the choke point. Every path this yields is joined onto,
    # and two of the results leave the process - the shim directory on
    # `PATH` and `BST_TRACE_BIND_SRC` - to be read by `bst` and by
    # `buildbox-casd` after they have chdir'd. A relative `--project`
    # made all of them relative, so nothing found the shim: the
    # documented invocation traced 0 of 87 processes and exited 0.
    #
    # Absolutised here as well as at `run_traced_build`'s entry,
    # because `scratch_mkdtemp` reaches this by a second path that
    # never passes through there.
    project_dir = os.path.abspath(project_dir)
    root = scratch_dir(project_dir)
    try:
        os.makedirs(root, exist_ok=True)
        ensure_store_ignored(project_dir)
        tmp = tempfile.mkdtemp(prefix=prefix, dir=root)
    except OSError as error:
        try:
            tmp = tempfile.mkdtemp(prefix=prefix)
        except OSError as fallback_error:
            raise ScratchError(
                f"could not create a scratch directory in {root} "
                f"({error.strerror}) and the fallback to the system temp "
                f"directory failed too ({fallback_error.strerror})."
            ) from fallback_error
        print(
            f"Note: {root} is not writable ({error.strerror}); using {tmp} "
            f"instead. bga executes a shim from this directory, so a noexec "
            f"mount here will fail the capture inside the sandbox layer.",
            file=sys.stderr,
        )
    if prefix == "trace-":
        _TRACE_DEVICE[project_dir] = os.stat(tmp).st_dev
    try:
        yield tmp
    finally:
        kept = _KEPT_SCRATCH.pop(os.path.abspath(tmp), None)
        if kept is None:
            shutil.rmtree(tmp, ignore_errors=True)
        else:
            _prune_except(tmp, kept)  # an unpublished trace outlives the capture, in its private 0700 directory


class RawLogRefused(TraceError):
    """No Plane 2 trace was published: the scratch's log was refused, or could not be written out; then `kept` is where the
    whole trace still is, and `returncode` the build's, so a report can follow."""

    def __init__(self, reason: str, kept: Optional[str] = None, returncode: Optional[int] = None):
        super().__init__(reason)
        self.kept, self.returncode = kept, returncode


# Errors that say the kernel copy is unsupported here, so chunks can succeed; ENOSPC or EIO would fail again.
_KERNEL_COPY_UNSUPPORTED = frozenset(
    {errno.ENOSYS, errno.EXDEV, errno.EINVAL, errno.EOPNOTSUPP, getattr(errno, "ENOTSUP", errno.EOPNOTSUPP)}
)


def _copy_into(fd: int, writer) -> None:
    """`fd` from its start into `writer`: in the kernel (a reflink where the filesystem has them), else by chunks."""
    os.lseek(fd, 0, os.SEEK_SET)
    try:
        while os.copy_file_range(fd, writer.fileno(), 64 * 1024 * 1024):
            pass
        return
    except AttributeError:
        pass
    except OSError as error:
        if error.errno not in _KERNEL_COPY_UNSUPPORTED:
            raise
    writer.seek(0)
    writer.truncate()
    os.lseek(fd, 0, os.SEEK_SET)
    with os.fdopen(os.dup(fd), "rb") as reader:
        shutil.copyfileobj(reader, writer, length=8 * 1024 * 1024)


def move_out(source: str, target: str) -> bool:
    """UX-1434: the scratch log written into `target`'s own inode; False when `source` is refused.

    `source` sits in a directory the sandbox could write, so it is opened without following a
    link or waiting on a FIFO, and must be a regular file. Writing into `target` rather than
    renaming over it keeps everything the destination already has - owner, group, mode, ACLs,
    hard links, a symlink to it - and a new one gets the caller's umask, as a copy always did.
    """
    try:
        fd = os.open(source, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError as error:
        if error.errno == errno.ELOOP:
            print(f"Warning: {source} is a symlink; the raw Plane 2 log was not moved out.", file=sys.stderr)
            return False
        raise
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            print(f"Warning: {source} is not a regular file; the raw Plane 2 log was not moved out.", file=sys.stderr)
            return False
        with open(target, "wb") as writer:
            _copy_into(fd, writer)
        return True
    finally:
        os.close(fd)


class PublishInterrupted(Exception):
    """Ctrl-C while the raw log was being published; `reason` says where the trace is kept."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


_TRACE_DEVICE: dict[str, int] = {}  # a project -> the disk its last capture's trace was on, `TMPDIR`'s after a fallback
_KEPT_SCRATCH: dict[str, str] = {}  # a capture's private scratch -> the unpublished trace `capture_scratch` must spare


def keep_scratch_log(captured_log: str, scratch: str, name: str) -> Optional[str]:
    """The complete log renamed inside its own capture's private scratch, owner-only, which `capture_scratch` then keeps."""
    try:
        fd = os.open(captured_log, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        os.fchmod(fd, 0o600)
    except OSError:
        return None
    finally:
        os.close(fd)
    kept = os.path.join(scratch, name)
    try:
        os.rename(captured_log, kept)  # inside the scratch: one filesystem, a name no other capture holds
    except OSError:
        kept = captured_log
    _KEPT_SCRATCH[os.path.abspath(scratch)] = os.path.abspath(kept)
    return kept


def _prune_except(directory: str, kept: str) -> None:
    """Everything under `directory` removed but `kept` and the directories leading to it."""
    for entry in os.scandir(directory):
        if entry.path == kept:
            continue
        if entry.is_dir(follow_symlinks=False):
            if kept.startswith(entry.path + os.sep):
                _prune_except(entry.path, kept)
            else:
                shutil.rmtree(entry.path, ignore_errors=True)
        else:
            with contextlib.suppress(OSError):
                os.remove(entry.path)


#: The hook's empty file for a sandbox some line of which the log refused; a sandbox may leave any name beside it.
_REFUSED_FILE_RE = re.compile(r"opens-refused-(\d+)")


#: How the lines `say_the_refused` adds begin: the hook's log ends before the first.
_SAID_AFTER = "OPENS pid=0 "


class TraceCutShort(OSError):
    """UX-3001: lines of the trace were refused, and the log cannot say whose."""


def say_the_refused(captured_log: str, bind_dir: str, invocations: str) -> None:
    """UX-3001: for each sandbox a line of which the log refused, the header its next block would have said so with.

    A pid of 0 is no process's, so `OpensReader` tells it apart. `TraceCutShort` when the log takes none of it."""
    lost = [
        found[1]
        for name in sorted(os.listdir(bind_dir))
        if (found := _REFUSED_FILE_RE.fullmatch(name)) and os.path.isfile(os.path.join(bind_dir, name))
    ]
    if not lost:
        return
    tags: dict[str, set] = {}
    for row in iter_jsonl_rows(invocations):
        if isinstance(row, dict):
            tags.setdefault(str(row.get("invocation_id")), set()).add(str(row.get("dir_tag") or "unknown"))
    said = "".join(
        f"{_SAID_AFTER}element={tag} inv={pid} unique=1 dropped=0\n"
        for pid in lost
        for tag in sorted(tags.get(pid, {"unknown"}))
    ).encode("utf-8", "surrogateescape")
    try:
        with open(regular_file(captured_log, os.O_WRONLY | os.O_APPEND), "ab", buffering=0) as log:
            # an empty log is no trace to add to: all of it was refused
            if log.seek(0, os.SEEK_END) and log.write(said) == len(said):
                return
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
    except OSError as error:
        raise TraceCutShort(error.errno, error.strerror) from error


def publish_raw_log(captured_log: str, raw_log_path: str, scratch: Optional[str] = None) -> Optional[str]:
    """`copy_out`'s raw log: moved and signalled ready, or why not, the placeholder or partial copy removed."""
    if not os.path.lexists(captured_log):
        return None
    try:
        with progress.timed("raw log copy-out", say="Moving the raw Plane 2 log out of the scratch..."):
            moved = move_out(captured_log, raw_log_path)
    except (OSError, KeyboardInterrupt) as error:
        with contextlib.suppress(OSError):
            os.remove(raw_log_path)  # a partial copy must not be parsed as the whole trace
        kept = keep_scratch_log(captured_log, scratch or os.path.dirname(captured_log), os.path.basename(raw_log_path))
        where = f"the trace is kept at {kept}" if kept else "the trace could not be kept either"
        if isinstance(error, KeyboardInterrupt):
            raise PublishInterrupted(f"the raw Plane 2 log's copy to {raw_log_path} was interrupted; {where}") from None
        return f"the raw Plane 2 log could not be written to {raw_log_path} ({error.strerror or error}); {where}"
    if moved:
        try:
            progress.raw_log_ready()  # UX-1430's gzip may read it from here on, not before
        except Exception as error:  # UX-1836: the log is out; only its reader is missing
            print(
                f"Warning: a reader of {raw_log_path} could not start ({error}); the log itself is whole.",
                file=sys.stderr,
            )
        return None
    with contextlib.suppress(OSError):
        os.remove(raw_log_path)  # the up-front placeholder must not read as a capture of nothing
    return f"{captured_log} was not a regular file, so no Plane 2 trace was captured; Plane 1 is kept"


_OUR_SCRATCH: set[str] = set()  # each directory `scratch_mkdtemp` made


def scratch_mkdtemp(project_dir: str, prefix: str) -> str:
    """A scratch directory that has to outlive its `with` block.

    UX-155's other half. `run`'s unnamed intermediates - the raw trace
    log, the Plane 1 log written only to be parsed, the invocation
    record - are read at several points across `main` and so cannot sit
    in a context manager without wrapping the whole command in one.
    They went to `tempfile.mkdtemp()` and were never removed at all,
    which put them in `TMPDIR` *and* left them there.

    Same directory as everything else bga owns, removed at exit. The
    `atexit` hook is what buys the second half without re-shaping
    `main` around a stack of context managers whose only job is
    deletion.
    """
    root = scratch_dir_or_fallback(project_dir) if project_dir else None
    tmp = tempfile.mkdtemp(prefix=prefix, dir=root)
    _OUR_SCRATCH.add(tmp)
    atexit.register(shutil.rmtree, tmp, ignore_errors=True)
    return tmp


def scratch_dir_or_fallback(project_dir: str) -> Optional[str]:
    """`<project>/.bga/tmp`, or `None` meaning "let tempfile decide".

    `None` rather than a raise: a scratch directory bga cannot create is
    a reason to fall back, not a reason to refuse to capture. The one
    place that genuinely needs the directory to be executable
    (`capture_scratch`) says so when it falls back; these callers write
    data files and do not care.
    """
    from bga.run_store import ensure_store_ignored, scratch_dir

    root = scratch_dir(project_dir)
    try:
        os.makedirs(root, exist_ok=True)
        ensure_store_ignored(project_dir)
    except OSError:
        return None
    return root


def absolute_tmpdir_env(env: dict[str, str]) -> dict[str, str]:
    """Make an inherited relative `TMPDIR` absolute before `bst` sees it.

    UX-155. Python tolerates a relative `TMPDIR` - `tempfile` treats it
    as one candidate among several and falls back when it is not usable
    from the current directory. `buildbox-casd` does not: it is C++, it
    `chdir`s, and its `mkdtemp` fails with `ENOENT` on a path that was
    only ever meaningful relative to the directory the user typed it in.

    That asymmetry is invisible from the outside - bga appears to accept
    the setting, and the build dies several layers down with an error
    that names neither `TMPDIR` nor bga. Resolving it here costs nothing
    and means the value every process in the build sees is the one the
    user meant.
    """
    value = env.get("TMPDIR")
    if not value or os.path.isabs(value):
        return env
    resolved = os.path.abspath(value)
    env["TMPDIR"] = resolved
    print(
        f"Note: TMPDIR was set to the relative path {value!r}; using {resolved} "
        f"instead. BuildStream's helper daemons resolve it after changing "
        f"directory - `buildbox-casd` runs from the cache directory - where a "
        f"relative value fails as `mkdtemp, errno: no such file or directory`.",
        file=sys.stderr,
    )
    return env


def normalize_tmpdir() -> None:
    """Fix a relative `TMPDIR` in this process, so every child inherits it.

    UX-155. Doing this to the child `env` dict alone was not enough, and
    the measurement that showed it is worth keeping: a wrapper on
    `buildbox-casd` recording its own environment logged **two** casd
    starts per capture,

        casd TMPDIR=/tmp/ux155/p6/.bga_tmp cwd=/tmp/ux155/p6
        casd TMPDIR=/tmp/ux155/p6/.bga_tmp cwd=/root/.cache/buildstream
        casd TMPDIR=.bga_tmp              cwd=/tmp/ux155/p6
        casd TMPDIR=.bga_tmp              cwd=/root/.cache/buildstream

    - the traced build with the corrected value, and a second `bst` with
    the raw one, because it spawns from `os.environ` and never saw the
    fixed dict. Measured, that second one is `bst show`, run by
    `extract_run` to build the run directory after the build; the census
    and the `--diagnose` fingerprint probe shell out the same way. The
    `cwd` column is the mechanism: casd really does run from the cache
    directory, so a path that was only ever meaningful in the project
    directory is gone by the time it resolves.

    With the call removed, the capture still traced all nine sandboxes
    and then failed at extraction with
    `bst show failed (exit 255) ... buildbox-casd process died` - which
    is why fixing only the build's environment looked like it worked.

    Assigning through `os.environ` calls `putenv`, so this reaches every
    subsequent child however it is spawned - which is the property the
    per-call dict could not have.
    """
    absolute_tmpdir_env(os.environ)


def probe_bwrap_shim(shim_path: str) -> None:
    """Exec the installed shim once, here, before the build starts.

    UX-147 item 1: three different environment faults - a `noexec`
    temp mount, an AppArmor denial on executing from `/tmp`, an
    interpreter the sandbox layer cannot find - all fail this exec
    *inside* `buildbox-run`, which reports `returncode 1` with the
    stderr swallowed. The capture then finishes with an empty
    diagnostics record and a summary calling the build unmodified.

    Ten milliseconds here turns all three into one sentence with the
    real errno, before an hour of build.
    """
    from .native_trace.bwrap_shim import SELF_TEST_ARGV

    began = time.monotonic()
    try:
        result = subprocess.run([shim_path, SELF_TEST_ARGV], capture_output=True, text=True, timeout=120)
        _HEAD.append(("selftest", time.monotonic() - began, "before"))
    except OSError as error:
        if error.errno == errno.ENOENT:
            # Either the shim or the interpreter its shebang names. Both
            # are bga's own doing, and neither is the user's TMPDIR.
            raise TraceError(
                f"the bwrap shim at {shim_path} could not be run: {error.strerror}. "
                f"Either it was not installed or the interpreter its first line "
                f"names is gone - both are bga bugs; please report this."
            ) from error
        raise TraceError(
            f"the bwrap shim at {shim_path} cannot be executed "
            f"({error.strerror}). That is the filesystem it sits on, not bga: a "
            f"noexec mount or an AppArmor rule on executing from it will fail "
            f"the same way inside the sandbox layer, where the error is "
            f"swallowed. bga writes this shim under the project's `.bga/tmp`"
            f", so mounting the project - or wherever `--run-dir` "
            f"points - with exec permitted is what fixes it. Do not reach for "
            f"TMPDIR: `bst` starts helper daemons that inherit it, and this "
            f"error text used to say otherwise."
        ) from error
    if result.returncode != 0 or "bga-shim-ok" not in result.stdout:
        raise TraceError(
            f"the bwrap shim at {shim_path} ran but did not answer its own probe "
            f"(exit {result.returncode}). stderr: {result.stderr.strip()[:400]}"
        )


def read_scalar_key(path: str, key: str) -> Optional[str]:
    """One top-level scalar out of a YAML-ish config, tolerantly.

    `UX-162` item 4 wrote this for `element-path:` and `UX-166` found the
    same naive `startswith` had been copied for `cachedir:` - the same
    lesson, the next key. One implementation, so the third key does not
    repeat it: indentation, quoting and trailing comments are all
    tolerated, because a config that BuildStream reads and bga does not
    is a silent wrong answer.

    Read textually rather than with a YAML parser, for the reason the
    rest of this file does: it has to work against a project whose
    plugins are not installed and without importing BuildStream.
    """
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                stripped = line.strip()
                if not stripped.startswith(key + ":"):
                    continue
                value = stripped.split(":", 1)[1].strip()
                value = value.split("#", 1)[0].strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                return value or None
    except OSError:
        pass
    return None


def element_path(project_dir: str) -> str:
    """The project's declared `element-path`, or BuildStream's default.

    UX-142 taught doctor's load probe to read this; UX-153 found the same
    assumption surviving in seven places here, where it costs something:
    `bga snapshot` defaults to `--trace-spine=auto`, and a census that
    finds no elements reports every element as unassessed - so the
    fail-safe traces *everything*, silently at full spine price, on
    exactly the nonstandard-layout projects UX-142 was filed for.

    Read straight out of `project.conf` rather than through BuildStream,
    for the same reason `read_declared_build_deps` is: this has to work
    on a project whose plugins are not installed. UX-2510: absent, it is
    the project's own directory, as BuildStream reads it.
    """
    return os.path.normpath(read_scalar_key(os.path.join(project_dir, "project.conf"), "element-path") or ".")


def walk_elements(project_dir: str):
    """UX-2510: `os.walk` over the element path; at the project root, no dot directory and no project nested in it."""
    at_root = element_path(project_dir) == "."
    for directory, below, files in os.walk(elements_dir_for(project_dir)):
        if at_root:
            below[:] = [
                name
                for name in below
                if not name.startswith(".") and not os.path.isfile(os.path.join(directory, name, "project.conf"))
            ]
        yield directory, below, files


CASD_NAME = "buildbox-casd"


def buildstream_cache_dir() -> str:
    """The cache directory `bst` will use, resolved the way `bst` does.

    `UX-161`. `XDG_CACHE_HOME` if set, else `~/.cache`, plus
    `buildstream` - and a `cachedir` in the user configuration wins over
    both, which is how anyone with a large project moves the cache off
    the root filesystem. Read textually for the same reason
    `element_path` is: this has to work without importing BuildStream.
    """
    config_home = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    # UX-166: bst 2.x tries `buildstream2.conf` *first* and falls back to
    # `buildstream.conf` (`buildstream/_context.py`, confirmed in the
    # installed source). Reading only the second pointed this check at
    # the wrong directory for anyone following bst's own docs - a silent
    # false negative on the real daemon, or a false positive against one
    # sitting on the XDG default.
    # UX-177 item 2: the *file* is selected by existence, and the search
    # stops there - which is what bst does. Falling through on a missing
    # *key* instead would read `cachedir` out of `buildstream.conf` when
    # bst is using a `buildstream2.conf` that simply does not set one,
    # and answer a directory bst is not using.
    for name in ("buildstream2.conf", "buildstream.conf"):
        path = os.path.join(config_home, name)
        if not os.path.exists(path):
            continue
        value = read_scalar_key(path, "cachedir")
        if value:
            return os.path.abspath(os.path.expanduser(value))
        break
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return os.path.join(os.path.abspath(base), "buildstream")


def _process_start_age(pid: str, proc_root: str = "/proc") -> Optional[float]:
    """How many seconds ago this process started, or `None`.

    From `/proc/<pid>/stat` field 22 against `/proc/uptime`, which is
    the canonical answer. The `)` split is because a process name can
    itself contain spaces and parentheses.
    """
    try:
        with open(f"{proc_root}/{pid}/stat", encoding="utf-8") as handle:
            fields = handle.read().rsplit(")", 1)[1].split()
        started_ticks = int(fields[19])
        with open(f"{proc_root}/uptime", encoding="utf-8") as handle:
            uptime = float(handle.read().split()[0])
        return uptime - started_ticks / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError):
        return None


def detect_stale_casd(cache_dir: Optional[str] = None, proc_root: str = "/proc") -> list[dict]:
    """Running `buildbox-casd` processes already serving this cache.

    `UX-161`, completing `UX-147`'s deferred item 2. A `casd` started
    before the capture was started by a `bst` that never saw the
    capture's `PATH`, so a build that reuses it can miss the shim
    entirely - and that produces a zero-invocation capture whose summary
    could previously only list it as one of three guesses, after the
    build.

    Detection is evidence-shaped and deliberately not clever: `casd`
    takes the cache directory as its last argument (measured -
    `... --jobs=16 /tmp/x/cache/buildstream`), so a process named
    `buildbox-casd` carrying this build's cache directory is one that
    would be reused. What it does *not* claim is that reuse definitely
    bypasses the shim on every `bst` version; `UX-147`'s caution stands
    and the wording stays "this is running", not "this is your bug".

    `proc_root` is a test seam. Nothing in production passes it, and a
    process's `comm` cannot be faked any other way - the alternative
    was to leave these matching rules unguarded.
    """
    cache_dir = os.path.normpath(os.path.abspath(cache_dir or buildstream_cache_dir()))
    found = []
    try:
        pids = [name for name in os.listdir(proc_root) if name.isdigit()]
    except OSError:
        return []
    for pid in pids:
        try:
            with open(f"{proc_root}/{pid}/comm", encoding="utf-8") as handle:
                if handle.read().strip() != CASD_NAME:
                    continue
            with open(f"{proc_root}/{pid}/cmdline", "rb") as handle:
                argv = [part.decode("utf-8", "replace") for part in handle.read().split(b"\0") if part]
        except OSError:
            continue  # it exited while we looked; that is not staleness
        # UX-166: `abspath` on the daemon's argv resolved relative paths
        # against *bga's* cwd, not the daemon's - a different directory,
        # and a match derived from it would be a coincidence. A daemon
        # started with a relative cache path is unmatchable evidence, so
        # it is skipped rather than guessed at.
        # `normpath`, not `abspath`: normalising an *absolute* path is
        # unambiguous, while resolving a relative one uses bga's cwd
        # rather than the daemon's - a different directory, so a match
        # derived from it would be a coincidence.
        if not any(os.path.normpath(arg) == cache_dir for arg in argv if arg.startswith("/")):
            continue
        found.append({"pid": int(pid), "age_s": _process_start_age(pid, proc_root), "cache_dir": cache_dir})
    return sorted(found, key=lambda entry: entry["pid"])


def format_stale_casd_warning(found: list[dict]) -> Optional[str]:
    """The up-front warning, or `None` when there is nothing to say.

    Silent on a quiet machine is a requirement, not an oversight: a
    warning that fires on every capture is one nobody reads by the
    third.
    """
    if not found:
        return None
    lines = []
    for entry in found:
        age = entry["age_s"]
        when = f", started {age / 60:.0f}m ago" if age and age >= 60 else (f", started {age:.0f}s ago" if age else "")
        lines.append(
            f"Warning: a {CASD_NAME} serving {entry['cache_dir']} was already "
            f"running when this capture started (pid {entry['pid']}{when}). It "
            f"was started by a `bst` that never saw this capture's PATH, so a "
            f"build that reuses it can miss the shim entirely and capture "
            f"nothing. Stop it first - `bst shutdown`, or `kill "
            f"{entry['pid']}` - and `bst` will start a fresh one."
        )
    return "\n".join(lines)


def discover_element_names(project_dir: str) -> list[str]:
    """Every element in the project, by the name BuildStream calls it.

    `UX-160`. Discovery was `os.listdir(...).endswith(".bst")` in four
    places here and one in doctor - non-recursive, every one of them.
    Every example in this repository keeps its elements at the top of
    the element directory, so every test passed; essentially every real
    project nests them (`elements/components/foo.bst` is
    freedesktop-sdk's whole layout), and there the census assessed
    nothing below the top level.

    The bill lands through `UX-113`'s fail-safe: an unassessed element
    is traced. With most elements unassessed, `--trace-spine=auto` -
    snapshot's default - quietly becomes `--trace-spine=on` for the
    whole build, at a per-process ptrace cost `UX-108` has still never
    measured on a real workload.

    Names are project-relative with `/` separators, which is what
    BuildStream calls them, what Plane 1 records, and - since `UX-160`
    also fixed the shim's recovery - what the shim reports per sandbox.
    That agreement is the point: a census keyed differently from the
    lookups is a census nobody reads.

    This is `UX-142`'s lesson one directory deeper, and `UX-153`'s left
    half: that item routed *which* directory through `element_path()`
    and left *how it is walked* alone.
    """
    root = elements_dir_for(project_dir)
    if not os.path.isfile(os.path.join(project_dir, "project.conf")) or not os.path.isdir(root):
        return []
    names = []
    for dirpath, dirnames, filenames in walk_elements(project_dir):
        dirnames.sort()
        for filename in filenames:
            if filename.endswith(".bst"):
                names.append(os.path.relpath(os.path.join(dirpath, filename), root))
    return sorted(names)


def elements_dir_for(project_dir: str) -> str:
    return os.path.normpath(os.path.join(project_dir, element_path(project_dir)))


#: How often the host is sampled while the build runs. One sample costs
#: 37 microseconds (measured: 1,000 reads of both files in 0.037 s), so
#: the interval is set by how fast the thing being watched moves rather
#: than by cost - memory pressure builds over seconds, and a 2-second
#: series over a four-hour build is 7,200 lines.
HOST_SAMPLE_INTERVAL_S = 2.0

HOST_SAMPLES_SCHEMA = "host-samples/v1"

#: `/proc/meminfo` keys kept, and the name each takes. Everything here
#: is in kB as that file reports it; the reader converts.
_MEMINFO_KEYS = {
    "MemTotal": "mem_total_kb",
    "MemFree": "mem_free_kb",
    "MemAvailable": "mem_available_kb",
    "Cached": "cached_kb",
    "SwapTotal": "swap_total_kb",
    "SwapFree": "swap_free_kb",
}

#: `/proc/vmstat` counters kept. All three are monotonic totals since
#: boot, so a reader takes differences; publishing the raw value keeps
#: that decision with the reader rather than baking a window in here.
_VMSTAT_KEYS = ("pgmajfault", "pswpin", "pswpout")

#: `UX-897`: the interfaces a build's transfer does *not* cross.
#: Loopback carries this host talking to itself - a local `buildbox-casd`
#: is on the other end of most of it - and counting it as network would
#: make a cache that never left the machine look like a saturated link.
_NET_SKIP_PREFIXES = ("lo",)

#: `/proc/net/dev`'s columns after the interface name: receive bytes is
#: the first, transmit bytes the ninth. Positional because the header is
#: two lines of ASCII art and has been these columns since 2.6.

#: `UX-675`: which of `/proc/stat`'s first-line jiffy fields are a busy
#: core. Positions after the `cpu` label, in the order the kernel writes
#: them - user, nice, system, idle, iowait, irq, softirq, steal, guest,
#: guest_nice. `idle` and `iowait` are out because a core waiting on I/O
#: is a core another job could have had, which is the whole distinction
#: the item exists for; `guest` and `guest_nice` are out because the
#: kernel already counts them inside `user` and `nice`.
_STAT_BUSY_FIELDS = (0, 1, 2, 5, 6, 7)


def _busy_jiffies(fields) -> int:
    """The busy sum, as its own function so a guard can feed it a line.

    The exclusions are a correctness claim no reading of this host can
    settle - `guest` and `iowait` are both 0 on a machine that is
    neither a hypervisor nor waiting on a disk - so the clause that
    holds them constructs the line instead of sampling one.
    """
    return sum(fields[index] for index in _STAT_BUSY_FIELDS if index < len(fields))


#: UX-3744: the same line's columns for a core that did not work: idle with a disk's answer owed, and taken by the hypervisor.
_STAT_LOST_FIELDS = {"cpu_iowait_jiffies": 4, "cpu_stolen_jiffies": 7}

#: Jiffies per second, so a delta becomes cores. 100 on every Linux this
#: runs on, read rather than assumed.
try:
    _TICKS_PER_S = float(os.sysconf("SC_CLK_TCK"))
except (ValueError, OSError, AttributeError):  # pragma: no cover
    _TICKS_PER_S = 100.0

#: The shortest interval over which "cores busy" is a reading rather
#: than noise: one tick. Below it the jiffy delta is 0 or 1 whatever the
#: machine was doing. Above it the quantisation is `1 / (_TICKS_PER_S *
#: elapsed)` cores - 0.005 at the 2-second default - and the trace
#: dictionary states it.
_CPU_MIN_INTERVAL_S = 1.0 / _TICKS_PER_S


def read_net_sample() -> dict:
    """Bytes in and out since boot, summed over every real interface.

    `UX-897`: `cache_effectiveness` names transfer as a *share of wall
    clock* and `cache_trend`'s own docstring opens on "a remote that
    slows from 40MB/s to 5MB/s" - a throughput nothing could compute,
    because no byte count was captured anywhere. BuildStream does not
    supply one either: `_artifactcache.py` logs `Pulled artifact <key>
    <- <remote>` and no size, per element or per session, so the log
    seam this row was filed against has nothing to read.

    The host's own counters do, at the cost of one more small file per
    sample. **They are the host's, not the build's**: anything else
    running on the machine is inside them. On a dedicated build agent
    that is the build, and the caveat rides with the number all the way
    to the report rather than being resolved by a model here.
    """
    try:
        with open("/proc/net/dev") as handle:
            return sum_net_dev(handle)
    except (OSError, ValueError, IndexError):
        return {}


def sum_net_dev(lines) -> dict:
    """`/proc/net/dev`'s two byte columns, summed over real interfaces.

    Split from the read so a guard can feed it a constructed file: the
    exclusion below is a claim no reading of *this* host can settle,
    since whether dropping `lo` changes the total depends on what the
    host happens to be doing. Same shape as `_busy_jiffies` above, for
    the same reason.
    """
    rx, tx = 0, 0
    for line in lines:
        name, _, rest = line.partition(":")
        name = name.strip()
        if not rest or name.startswith(_NET_SKIP_PREFIXES):
            continue
        fields = rest.split()
        rx += int(fields[0])
        tx += int(fields[8])
    return {"net_rx_bytes": rx, "net_tx_bytes": tx}


def network_bytes(read: dict) -> dict:
    """`{rx_bytes, tx_bytes, span_s}` across a written series, or `{}`.

    The counters are cumulative since boot, so the build's own traffic
    is the last sample's reading less the first's. Two samples are the
    minimum: one reading is a number with nothing to subtract, and a
    build too short to be sampled twice gets an empty dict rather than a
    zero that reads as "this build moved nothing".
    """
    carrying = [row for row in (read or {}).get("samples") or [] if "net_rx_bytes" in row and "net_tx_bytes" in row]
    if len(carrying) < 2:
        return {}
    first, last = carrying[0], carrying[-1]
    span = (last.get("t") or 0) - (first.get("t") or 0)
    return {
        # A counter that went backwards is an interface that was reset
        # or removed mid-build, not negative traffic.
        "rx_bytes": max(0, last["net_rx_bytes"] - first["net_rx_bytes"]),
        "tx_bytes": max(0, last["net_tx_bytes"] - first["net_tx_bytes"]),
        "span_s": span if span > 0 else None,
    }


#: UX-3744: block devices whose traffic is another device's, or memory's.
_NOT_A_DISK = ("loop", "ram", "zram", "zd")
_NVME_PATH = re.compile(
    r"(nvme\d+)c\d+(n\d+)$"
)  # one path of a multipath disk; the disk is beside it under both numbers alone
_SECTOR_BYTES = 512  # `/proc/diskstats` counts these whatever the disk's own sector is


def _is_whole_disk(block: str, name: str) -> bool:
    """A disk of its own: in `/sys/block` (a partition is not), and on top of no other (dm, md and bcache name theirs in `slaves`)."""
    if name.startswith(_NOT_A_DISK) or not os.path.isdir(os.path.join(block, name)):
        return False
    try:
        return not os.listdir(os.path.join(block, name, "slaves"))
    except OSError:
        return True


def read_disk_counters(stats: str = "/proc/diskstats", block: str = "/sys/block") -> dict:
    """`{disk: (bytes read, bytes written, ms busy)}` since boot. The host's, not the build's; `{}` where none can be read."""
    disks = {}
    try:
        with open(stats) as handle:
            for line in handle:
                fields = line.split()
                name = fields[2].replace("/", "!")  # as `/sys/block` spells `cciss/c0d0`
                if _is_whole_disk(block, name):
                    disks[name] = (int(fields[5]) * _SECTOR_BYTES, int(fields[9]) * _SECTOR_BYTES, int(fields[12]))
    except (OSError, ValueError, IndexError):
        return {}
    for path in [
        name for name in disks if _NVME_PATH.match(name)
    ]:  # old kernels count on the paths alone, new ones on both
        disks.pop(_NVME_PATH.sub(r"\1\2", path), None)
    return disks


class DiskSeries:
    """UX-3744: the disks' counters as bytes since the first reading and the busiest disk's share of each gap.

    Each disk is differenced on its own: one that appears mid-build adds only what it did after, and one whose counters fell adds nothing.
    """

    def __init__(self, read=read_disk_counters, clock=time.monotonic):
        self._read, self._clock = read, clock
        self._was, self._at = read(), clock()
        self._moved = [0, 0]

    def sample(self, least_s: float = _CPU_MIN_INTERVAL_S) -> dict:
        now, at = self._read(), self._clock()
        if not now:
            return {}
        busy = 0
        for name in now.keys() & self._was.keys():
            read, written, busy_ms = (max(0, new - old) for new, old in zip(now[name], self._was[name]))
            self._moved[0] += read
            self._moved[1] += written
            busy = max(busy, busy_ms)
        elapsed, compared = at - self._at, bool(self._was)
        self._was, self._at = now, at
        if not compared:
            return {}
        sample: dict = {"disk_read_bytes": self._moved[0], "disk_write_bytes": self._moved[1]}
        if elapsed >= least_s:
            sample["disk_busy_share"] = min(1.0, round(busy / 1000 / elapsed, 3))
        return sample


def _add_affine(sample: dict, fields: list) -> None:
    """The pool's view: busy, total and count over only the CPUs this job may run on."""
    for key, value in (
        ("affine_busy_jiffies", _busy_jiffies(fields)),
        ("affine_total_jiffies", sum(fields)),
        ("affine_cores", 1),
    ):
        sample[key] = sample.get(key, 0) + value


def read_cpu_sample(path: str = "/proc/stat") -> dict:
    """Busy jiffies since boot, the core count, and the 1-minute load.

    `UX-675`. `traced processes running` is not cores busy - a process
    blocked on I/O or a lock holds a slot and no core - so the question
    "were the cores the binding resource" had no series to be answered
    from. Jiffies are cumulative and become a rate in `HostSampler`,
    which is the only place holding the pair that defines one.

    `cores` is counted per sample rather than kept in the header beside
    `mem_total_kb`: a cgroup resize or a hotplug moves it mid-build, and
    installed memory does not.
    """
    sample = {}
    try:
        allowed = os.sched_getaffinity(0)
    except (AttributeError, OSError):
        allowed = None
    try:
        with open(path) as handle:
            for line in handle:
                if line.startswith("cpu "):
                    fields = [int(value) for value in line.split()[1:]]
                    sample["cpu_busy_jiffies"] = _busy_jiffies(fields)
                    # `UX-796`: the same kernel counter as the window,
                    # so busy/total cannot exceed one per core.
                    sample["cpu_total_jiffies"] = sum(fields)
                    # An old kernel's shorter line leaves the key out: absent, not 0.
                    sample.update({key: fields[at] for key, at in _STAT_LOST_FIELDS.items() if at < len(fields)})
                elif line.startswith("cpu"):
                    sample["cores"] = sample.get("cores", 0) + 1
                    if allowed is not None and int(line.split(None, 1)[0][3:]) in allowed:
                        _add_affine(sample, [int(value) for value in line.split()[1:]])  # UX-1662
                        sample.setdefault("affine_ids", []).append(int(line.split(None, 1)[0][3:]))
                elif sample:
                    break
    except (OSError, ValueError, IndexError):
        return {}
    with contextlib.suppress(OSError):
        sample["load1"] = round(os.getloadavg()[0], 2)
    return sample


# UX-901: `PoolController` samples `/proc/stat` through this same reader
# too - bound here rather than imported, since `tools/jobserver/` never
# reaches back into this module.
bind_cpu_sampler(read_cpu_sample)


def read_host_sample() -> dict:
    """One reading of what the host's memory is doing.

    `UX-378`. Everything bga said about swapping - and it says it in
    four separate places - was a model over `host_memory_mb` and a sum
    of per-process peaks. This is the measurement.
    """
    sample = {}
    try:
        with open("/proc/meminfo") as handle:
            for line in handle:
                key, _, rest = line.partition(":")
                name = _MEMINFO_KEYS.get(key)
                if name:
                    sample[name] = int(rest.split()[0])
    except (OSError, ValueError, IndexError):
        return {}
    try:
        with open("/proc/vmstat") as handle:
            for line in handle:
                key, _, value = line.partition(" ")
                if key in _VMSTAT_KEYS:
                    sample[key] = int(value)
    except (OSError, ValueError):
        pass
    sample.update(read_cpu_sample())
    sample.update(read_net_sample())
    return sample


def read_host_memory_bound() -> dict:
    """`UX-1282`: the cgroup cap the build runs under, and whether it or `MemAvailable` binds; `UX-3041`: what the pool gets."""
    limit = read_cgroup_limit_bytes()
    bound_by = read_build_memory()[1]
    free = read_build_memory(active=True)[0]  # the patched pool's gate counts active page cache as free
    return {
        "mem_limit_kb": None if limit is None else limit // 1024,
        "mem_bound_by": bound_by,
        "mem_headroom_kb": None if free is None else free // 1024,
        "usable_cpus": usable_cpus(),
    }


def _started(sampler, series: str) -> Optional[threading.Thread]:
    """UX-2650: the sampler's thread, or None and one line said: a host at its thread limit still runs the build."""
    thread = threading.Thread(target=sampler._run, daemon=True)
    try:
        process_tree.quiet_start(thread)
    except RuntimeError as error:
        print(f"Warning: no {series} for this capture: its sampler could not start ({error}).", file=sys.stderr)
        return None
    return thread


class NotOurs(OSError):
    """UX-2633: a samples file this capture could not open: what is there, if anything, another build wrote."""


class _Samples:
    """A sampler's file: the first error the OS gave it is kept (UX-2684)."""

    path: str
    refused: Optional[OSError] = None
    _handle = None
    _closed = False
    _own: Optional[int] = None  # the descriptor of a FIFO or a terminal, whose reader may have stopped (UX-3772)

    def __init__(self):
        self._lock = threading.Lock()  # UX-2440: the sandbox daemons' thread writes a file of samples too
        self.waits: list = []  # when each series of this capture began to wait: they wait together

    def claim(self) -> bool:
        """Open the file, once: from here no row in it is an earlier build's."""
        if self._handle is None and self.refused is None:
            try:
                if _special(self.path):
                    self._own = self._reached()
                self._handle = open(self.path if self._own is None else self._own, "w", encoding="utf-8")
            except OSError as error:
                self._refuse(NotOurs(error.errno, error.strerror))
        return self._handle is not None

    def _reached(self) -> int:
        """A descriptor that no write waits on. A FIFO is given `STALL_S` to be opened by a reader, or until a signal."""
        self.waits.append(time.monotonic())
        until, owner = self.waits[0] + stdio_sink.STALL_S, capture_owner.current()
        while True:
            try:
                fd = os.open(self.path, os.O_WRONLY | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC)
                self.waits.clear()  # the next series has a reader too, it seems, and all of the time
                return fd
            except OSError as error:
                if error.errno != errno.ENXIO or not stat.S_ISFIFO(os.stat(self.path).st_mode):
                    raise
            if owner.seen or time.monotonic() >= until:
                raise OSError(errno.ENXIO, "nothing reads it")
            time.sleep(0.05)

    def _write(self, row: dict) -> bool:
        """One row, whole or, where its reader takes nothing for `STALL_S`, not at all; none after that or after the close."""
        line = json.dumps(row, separators=(",", ":")) + "\n"
        with self._lock:
            if self._handle is None or self._closed or self._own is not None and self.refused is not None:
                return False
            try:
                if self._own is None:
                    self._handle.write(line)
                    self._handle.flush()
                else:
                    self._push(self._own, line.encode())
            except OSError as error:
                self._refuse(error)
                return False
        return True

    @staticmethod
    def _push(to: int, data: bytes) -> None:
        room = select.poll()
        room.register(to, select.POLLOUT)
        until = time.monotonic() + stdio_sink.STALL_S
        while data:
            try:
                data = data[os.write(to, data) :]  # whole: a row is shorter than PIPE_BUF
            except BlockingIOError:
                if (left := until - time.monotonic()) <= 0:
                    raise OSError(errno.EAGAIN, f"its reader took nothing for {stdio_sink.STALL_S:g} s") from None
                room.poll(left * 1000)

    def _close(self) -> None:
        """Under the writers' lock: a number that is free again may be another file's by the time one writes."""
        with self._lock:
            self._closed = True
            if self._handle is not None:
                try:
                    self._handle.close()
                except OSError as error:
                    self._refuse(error)

    def _refuse(self, error: OSError) -> None:
        if self.refused is None:
            error.filename = self.path  # a refused write names none
            self.refused = error


class HostSampler(_Samples):
    """A background thread writing one JSON object per sample.

    **The clock is the trace's own.** `hook.c` stamps every record with
    `clock_gettime(CLOCK_MONOTONIC)` and `time.monotonic()` is the same
    clock on Linux, so a sample and a process record can be put on one
    timeline without an offset - which is the whole point, because the
    question is *how many processes were alive when the memory ran out*.

    **JSON Lines, flushed per sample**, for `UX-157`'s reason: a capture
    killed partway keeps every sample it had taken, and the file a
    reader gets is the file that was being written.

    Best-effort throughout. A host with no `/proc/meminfo` writes a
    header saying so and no samples; nothing here may change whether the
    build itself succeeds.
    """

    _lost: Optional[dict] = None  # UX-3744: the lost columns at the last reading
    _disks: Optional[DiskSeries] = None

    def __init__(self, path: str, interval_s: float = HOST_SAMPLE_INTERVAL_S):
        super().__init__()
        self.path = path
        self.interval_s = interval_s
        self._stop = threading.Event()
        self._thread = None
        self.samples = 0
        # `UX-675`/`UX-796`: the (busy, total, t) triple `cpu_busy_cores`
        # is a delta over.
        self._cpu = None

    def __enter__(self):
        if not self.claim():
            return self
        first = read_host_sample()
        self._disks = DiskSeries()
        header = {
            "schema": HOST_SAMPLES_SCHEMA,
            "interval_s": self.interval_s,
            "clock": "CLOCK_MONOTONIC",
            # The pair that puts this series on a wall clock, the same
            # way `UX-185`'s `bga-clocks` line does for the build.
            "wall_at_start": time.time(),
            "monotonic_at_start": time.monotonic(),
            "mem_total_kb": first.get("mem_total_kb"),
            "swap_total_kb": first.get("swap_total_kb"),
            **read_host_memory_bound(),
            # Named rather than inferred from an empty file: "this host
            # exposes no /proc/meminfo" and "the build was too short to
            # sample" are different facts.
            "available": bool(first),
        }
        self._cpu = (first.get("cpu_busy_jiffies"), first.get("cpu_total_jiffies"), header["monotonic_at_start"])
        self._lost = {key: first[key] for key in _STAT_LOST_FIELDS if key in first}
        self._write(header)
        if first:
            self._thread = _started(self, "host CPU and memory series")
        return self

    def __exit__(self, *exc):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=self.interval_s + 1.0)
        self._close()
        return False

    def _run(self) -> None:
        last = False
        while not last:
            last = self._stop.is_set()  # one more reading as the build ends: its last writes are a build's too
            sample = read_host_sample()
            if sample:
                sample["t"] = round(time.monotonic(), 3)
                # `mem_total_kb` is in the header and does not move.
                sample.pop("mem_total_kb", None)
                sample.pop("swap_total_kb", None)
                sample.pop("affine_ids", None)  # the pool's key, not a series column
                # a rate over a sliver would weigh as much as a whole gap's
                least = self.interval_s / 2 if last else _CPU_MIN_INTERVAL_S
                self._to_cores(sample, least)
                sample.update(self._disks.sample(least) if self._disks else {})
                self._write(sample)
                self.samples += 1
            self._stop.wait(self.interval_s)

    def _to_cores(self, sample: dict, least_s: float = _CPU_MIN_INTERVAL_S) -> None:
        """`cpu_busy_jiffies` in, `cpu_busy_cores` out (`UX-675`); the two lost columns alike (`UX-3744`).

        `UX-796`: the window is `cpu_total_jiffies`, not the wall clock
        beside it - under load this process can be descheduled between
        the `/proc/stat` read and the `time.monotonic()` stamp, so the
        wall gap it reports can be shorter than the jiffy gap it
        actually spans. `total` is read by the same kernel counter as
        `busy` at the same instant, so busy/total cannot exceed one per
        core by construction; `t` still gates presence and still rides
        in the sample for the timeline join.
        """
        busy = sample.pop("cpu_busy_jiffies", None)
        total = sample.pop("cpu_total_jiffies", None)
        lost = {key: sample.pop(key) for key in _STAT_LOST_FIELDS if key in sample}
        if busy is None or total is None:
            return
        was_lost, self._lost = self._lost or {}, lost
        was_busy, was_total, at = self._cpu or (None, None, None)
        self._cpu = (busy, total, sample["t"])
        elapsed = sample["t"] - at if at is not None else 0.0
        window = total - was_total if was_total is not None else 0
        if was_busy is None or elapsed < least_s or window <= 0:
            return
        sample["cpu_busy_cores"] = round((busy - was_busy) * sample["cores"] / window, 3)
        for key in lost.keys() & was_lost.keys():  # the kernel's iowait can fall
            sample[key.replace("_jiffies", "_cores")] = round(
                max(0, lost[key] - was_lost[key]) * sample["cores"] / window, 3
            )


#: `UX-893`: how many points one element's CPU curve may publish. The
#: same bound, for the same reason, as `JOBSERVER_SERIES_CAP` - the
#: report carries reductions and the samples stay in their own file.
ELEMENT_CPU_SERIES_CAP = 200


def read_pid_cpu_us(pid: int, proc_root: str = "/proc") -> Optional[int]:
    """`utime + stime` for one pid, in microseconds, from
    `/proc/<pid>/stat` - the same two fields `spine.c`'s
    `read_cpu_times` reads once at exit, read here on a tick.

    `None` - absent, never zero - where the file could not be read. The
    rule `hook.c:523-528` already states for an unmeasured CPU time: a
    process whose `/proc` entry is gone is unmeasured, not idle.

    Self only, not the `c`-prefixed children's totals: every child is
    sampled in its own right.
    """
    pair = read_pid_cpu_pair_us(pid, proc_root)
    return None if pair is None else pair[0]


def read_pid_cpu_pair_us(pid: int, proc_root: str = "/proc") -> Optional[tuple[int, int]]:
    """UX-1358: `(utime + stime, cutime + cstime)` in microseconds, one read; `None` where `stat` is unreadable.

    The second is what the pid's reaped children spent, so a tree's sum over both holds a child that lived
    and was reaped between two ticks - which `read_pid_cpu_us` alone never sees.
    """
    try:
        with open(f"{proc_root}/{int(pid)}/stat", encoding="utf-8") as handle:
            raw = handle.read()
    except (OSError, ValueError):
        return None
    tail = raw.rpartition(")")[2]
    fields = tail.split()
    # After the comm's closing paren: state ppid pgrp session tty_nr
    # tpgid flags minflt cminflt majflt cmajflt utime stime cutime cstime.
    if len(fields) < 13:
        return None
    try:
        jiffies = int(fields[11]) + int(fields[12])
        reaped = int(fields[13]) + int(fields[14]) if len(fields) >= 15 else 0
    except ValueError:
        return None
    return int(jiffies * 1_000_000 / _TICKS_PER_S), int(reaped * 1_000_000 / _TICKS_PER_S)


def element_cpu_series(rows: list, cap: int = ELEMENT_CPU_SERIES_CAP) -> dict:
    """`UX-893`: `{element: [[t_us, cores], ...]}` from the sampler's rows.

    Per-element CPU was read once, at exit, so everything downstream was
    a total divided by a span: a build that pinned four cores for
    seventeen seconds and idled for twenty-six reported the same
    `cores_busy` as one half-busy throughout. This is the rate between
    consecutive samples - a **curve**, published beside the total and
    never instead of it.

    A pid alive across several ticks contributes a rate; a pid shorter
    than one tick has no second sample and is absent from the curve
    while still in the total. A `/proc` read that failed wrote no row,
    so the series ends rather than reading zero.
    """
    by_pid: dict = {}
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        pid, element = row.get("pid"), row.get("element")
        t, cpu_us = row.get("t"), row.get("cpu_us")
        if pid is None or not element or t is None or cpu_us is None:
            continue
        own = row.get("root") if isinstance(row.get("root"), str) else None  # UX-3200: `_own_samples`' two of one pid
        by_pid.setdefault((element, pid, own), []).append((float(t), int(cpu_us)))
    deltas: dict = {}
    for (element, _pid, _own), samples in by_pid.items():
        samples.sort()
        for (t0, cpu0), (t1, cpu1) in zip(samples, samples[1:]):
            window = t1 - t0
            if window <= 0:
                continue
            bucket = deltas.setdefault(element, {})
            bucket[t1] = bucket.get(t1, 0.0) + (cpu1 - cpu0) / 1e6 / window
    return {
        element: [[int(t * 1_000_000), round(cores, 3)] for t, cores in sorted(bucket.items())][:cap]
        for element, bucket in sorted(deltas.items())
        if bucket
    }


class ElementCpuSampler(_Samples):
    """`UX-893`/`UX-1314`: utime+stime of every host process under each sandbox, per tick.

    A sandbox's root is the host pid the shim execs `bwrap` with (its
    decision row's `pid`); the trace log's pids are namespace-local and
    every sandbox's start at 2, so they never key a read. Rows are per
    host pid, so `element_cpu_series` sums rates and an exited
    descendant ends its own series. No decisions file (no
    `--jobserver`) is no series. Best-effort, like `HostSampler`.
    """

    def __init__(
        self,
        path: str,
        decisions_path: str,
        interval_s: float = HOST_SAMPLE_INTERVAL_S,
        proc_root: str = "/proc",
        invocations_path: Optional[str] = None,
    ):
        super().__init__()
        self.path = path
        self.decisions_path = decisions_path
        # UX-1358: the shim's invocation log names the same host roots on every capture, `--jobserver` or not.
        self.invocations_path = invocations_path
        self.interval_s = interval_s
        self.proc_root = proc_root
        self._stop = threading.Event()
        self._thread = None
        self._offset = 0
        self._invocations_offset = 0
        self._live: dict = {}
        self.samples = 0

    def __enter__(self):
        if not self.claim():
            return self
        # No contract id: an intermediate read only by `attach_element_cpu_series`.
        self._write(
            {
                "kind": "element cpu samples",
                "interval_s": self.interval_s,
                "clock": "CLOCK_MONOTONIC",
                "wall_at_start": time.time(),
                "monotonic_at_start": time.monotonic(),
            }
        )
        self._thread = _started(self, "per-element CPU series")
        return self

    def __exit__(self, *exc):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=self.interval_s + 1.0)
        self._close()
        return False

    def _follow(self) -> None:
        roots, self._offset = follow_sandbox_roots(self.decisions_path, self._offset)
        self._live.update(roots)
        if self.invocations_path:
            named, self._invocations_offset = follow_sandbox_roots(
                self.invocations_path, self._invocations_offset, "invocation_id", "dir_tag", unnamed="unknown"
            )
            for root, element in named.items():
                self._live.setdefault(root, element)

    def tick(self, at: float) -> None:
        self._follow()
        if self._live:
            # UX-1358: the host's own busy jiffies on the same tick - a low rate on a saturated host is contention.
            host = read_cpu_sample(f"{self.proc_root}/stat")
            if "cpu_total_jiffies" in host:
                self._write(
                    {
                        "t": at,
                        "host_busy_jiffies": host["cpu_busy_jiffies"],
                        "host_total_jiffies": host["cpu_total_jiffies"],
                        "host_cores": host.get("cores"),
                    }
                )
        children = None
        for root, element in list(self._live.items()):
            if read_pid_cpu_us(root, self.proc_root) is None:
                self._live.pop(root, None)  # that sandbox has exited
                continue
            if children is None:
                children = sandbox_children(root, self.proc_root)
            for pid in sandbox_tree(root, children):
                pair = read_pid_cpu_pair_us(pid, self.proc_root)
                if pair is None:
                    continue  # absent, not zero: the series ends where the readings do
                self._write(
                    {"t": at, "pid": pid, "root": root, "element": element, "cpu_us": pair[0], "reaped_us": pair[1]}
                )
                self.samples += 1

    def _run(self) -> None:
        while not self._stop.is_set():
            self.tick(round(time.monotonic(), 3))
            self._stop.wait(self.interval_s)


def read_element_cpu_samples(path: str) -> list:
    """The sampler's rows back. Tolerates a truncated last line, which
    is what an interrupted capture leaves."""
    rows = []
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict) and ("pid" in row or "host_total_jiffies" in row):
                    rows.append(row)
    except OSError:
        return []
    return rows


def attach_element_cpu_series(report: dict, samples: list, resolved: Optional[dict] = None) -> None:
    """`UX-893`: the curve beside the total, when the sampler wrote one.

    `cpu_time.total_cpu_us` and every per-element total stay the
    exit-time sum - this says what shape that total had, which "four
    cores for seventeen seconds then idle" and "1.6 cores throughout"
    could not be told apart by. Nothing published when no sampler ran,
    which is every re-render of a saved report.
    """
    named = resolved or {}  # UX-4462: a sample's root is its sandbox, whose tag may be a shared build root
    series = element_cpu_series(
        [{**row, "element": named.get(str(row.get("root")), row.get("element"))} for row in samples]
    )
    if series:
        report.setdefault("cpu_time", {})["per_element_series"] = series


def _host_idle_windows(rows: list) -> list[tuple[float, float, float, int]]:
    """UX-1358: `[(t0, t1, idle cores, host cores)]` from the sampler's host rows, tick to tick."""
    ticks = sorted(
        (float(row["t"]), row["host_busy_jiffies"], row["host_total_jiffies"], row.get("host_cores") or 0)
        for row in rows or []
        if isinstance(row, dict) and row.get("t") is not None and "host_total_jiffies" in row
    )
    out = []
    for (t0, busy0, total0, _), (t1, busy1, total1, cores) in zip(ticks, ticks[1:]):
        if t1 > t0 and total1 > total0:
            out.append((t0, t1, cores * (1.0 - (busy1 - busy0) / (total1 - total0)), cores))
    return out


def _idle_over(host: list[tuple[float, float, float, int]], ends: list[float], a: float, b: float) -> Optional[float]:
    """Time-weighted idle cores of `host` (window ends `ends`) over [a, b]; `None` where none overlaps it."""
    seconds = weighted = 0.0
    for start in range(bisect.bisect_right(ends, a), len(host)):
        h0, h1, idle, _cores = host[start]
        if h0 >= b:
            break
        overlap = min(b, h1) - max(a, h0)
        if overlap > 0:
            seconds += overlap
            weighted += overlap * idle
    return (weighted / seconds) if seconds > 0 else None


def element_cpu_windows(rows: list, resolved: Optional[dict] = None) -> dict[str, list[tuple]]:
    """UX-1358: `{element: [(t0_s, t1_s, cores, host idle cores, host cores)]}`, disjoint and sorted, from the sampler's rows.

    A root's level at a tick is its tree's `cpu_us + reaped_us`, so a child reaped between ticks stays in it;
    the rate is the level's rise over the window, never a count of live processes. A root is keyed by
    `resolved` (its invocation id) before the row's own name. Roots of one element are summed on the union
    of their ticks; a window no root spans is unsampled, not idle. Host idle is `None` where unsampled.
    """
    resolved = resolved or {}
    host = _host_idle_windows(rows)
    # UX-1571 review: the host's logical cores, so a window knows what other work held beside it.
    logical: Optional[int] = max((cores for _a, _b, _idle, cores in host), default=0) or None
    ends = [window[1] for window in host]
    levels: dict = {}
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        root, at, cpu_us = row.get("root"), row.get("t"), row.get("cpu_us")
        if root is None or at is None or cpu_us is None:
            continue
        key = (resolved.get(str(root)) or row.get("element") or "unknown", root)
        ticks = levels.setdefault(key, {})
        ticks[float(at)] = ticks.get(float(at), 0) + int(cpu_us) + int(row.get("reaped_us") or 0)
    spans: dict[str, list[tuple[float, float, float]]] = {}
    for (element, _root), ticks in levels.items():
        points = sorted(ticks.items())
        for (t0, l0), (t1, l1) in zip(points, points[1:]):
            if t1 > t0:
                spans.setdefault(element, []).append((t0, t1, max(0, l1 - l0) / 1e6 / (t1 - t0)))
    windows: dict[str, list[tuple]] = {}
    for element, parts in sorted(spans.items()):
        events = sorted([(a, 1, rate) for a, _b, rate in parts] + [(b, -1, rate) for _a, b, rate in parts])
        out: list[tuple] = []
        active, rate, at = 0, 0.0, None
        for ts, delta, part_rate in events:
            if active > 0 and at is not None and ts > at:
                idle = _idle_over(host, ends, at, ts)
                out.append((at, ts, rate, idle, None if idle is None else logical))
            active += delta
            rate = rate + delta * part_rate if active else 0.0
            at = ts
        windows[element] = out
    return windows


def read_host_samples(path: str) -> dict:
    """A written series back, as `{header, samples}`.

    Tolerates a truncated last line, which is what an interrupted
    capture leaves.
    """
    header, samples = {}, []
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if row.get("schema") == HOST_SAMPLES_SCHEMA:
                    header = row
                else:
                    samples.append(row)
    except OSError:
        return {"header": {}, "samples": []}
    return {"header": header, "samples": samples}


def qualify_decisions(rows: list, build_roots: Optional[dict], kinds: Optional[dict] = None) -> tuple[list, dict]:
    """UX-2187: `rows` copied with `element` re-keyed to the full name its `build_root` has in `build_roots`.
    Every row gets `dir_tag`, the shim's own spelling; a root one name owns sets `element` to it; a shared one
    gives `element` null and `candidates` the owners; a missing, non-string or absent one, null and `[]`. No roots
    at all leaves each row as written, `qualified: false`. `(rows, {shared, missing, rootless, kind_mismatch})`."""
    counts = {"shared": 0, "missing": 0, "rootless": 0, "kind_mismatch": 0}
    host_only = ("candidates", "dir_tag")  # a sandbox-written owner list never reaches a host reader
    if not build_roots:
        return [{k: v for k, v in row.items() if k not in host_only} | {"qualified": False} for row in rows], counts
    out = []
    for source in rows:
        tag, root = source.get("element"), source.get("build_root")
        row: dict = {k: v for k, v in source.items() if k not in host_only}
        row["dir_tag"] = tag if isinstance(tag, str) else None
        if root is None:  # no --dir: an integration or script sandbox
            row["element"], row["candidates"] = None, []
            counts["rootless"] += 1
            out.append(row)
            continue
        owners = build_roots.get(build_root_key(root)) if isinstance(root, str) else None
        if owners and len(owners) == 1:
            row["element"] = owners[0]
            if kinds and kinds.get(owners[0]) not in (None, row.get("kind")):
                row["kind_mismatch"] = True
                counts["kind_mismatch"] += 1
        else:
            row["element"], row["candidates"] = None, list(owners or [])
            counts["shared" if owners else "missing"] += 1
        out.append(row)
    return out, counts


def qualify_warnings(counts: Optional[dict]) -> list[str]:
    """UX-2187: one line per kind of row `qualify_decisions` could not key to one element, with its count."""
    counts = counts or {}
    lines = []
    if counts.get("shared"):
        lines.append(
            f"Warning: {counts['shared']} sandbox(es) share a build root with another element; their decision rows "
            "name no element (`candidates` lists the owners) and an annotation forces them only when every owner agrees"
        )
    if counts.get("missing"):
        lines.append(
            f"Warning: {counts['missing']} sandbox(es) ran in a build root the pre-build bst show did not list; "
            "their decision rows name no element"
        )
    if counts.get("kind_mismatch"):
        lines.append(
            f"Warning: {counts['kind_mismatch']} decision row(s) carry a kind other than the show's for their element "
            "(`kind_mismatch`); the shim reads kinds by short name"
        )
    return lines


#: UX-3771: what no other line says where the show named elements behind a junction and no build root.
SHORT_NAMES_ONLY = (
    "Warning: the pre-build bst show gave no build directories, so the jobserver's rows and tokens go by an element's name "
    "without its junction: two elements of one short name share them"
)


def write_decisions_with_sandbox_make(
    captured: str,
    destination: str,
    build_roots: Optional[dict] = None,
    kinds: Optional[dict] = None,
) -> dict:
    """UX-916: the shim's decisions file copied out. Each row names the sandbox `make` it was probed on and the auth
    style that version implies, as the shim wrote them (UX-3360); a row of a sandbox no make was asked in has neither.

    This re-serialises rather than copying bytes: a row `read_decision_rows` leaves out is written as `null`, so the
    report still counts it (UX-3087). UX-2187: with `build_roots` given (`{}` when the show produced none) the rows
    are re-keyed by `qualify_decisions`; the counts come back."""
    rows, left_out = read_decision_rows(captured)
    counts: dict = {}
    if build_roots is not None:
        rows, counts = qualify_decisions(rows, build_roots, kinds)
    with open(destination, "w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
        handle.write("null\n" * left_out)
    for line in qualify_warnings(counts):
        print(line, file=sys.stderr)
    if build_roots == {} and rows and any(":" in name for name in kinds or ()):
        print(SHORT_NAMES_ONLY, file=sys.stderr)
    return counts


def _auth_map_globs(auth_map_str: Optional[str]) -> list[str]:
    """UX-1310: every glob `resolve_auth_override` would try, in order, once each."""
    globs = []
    for group in (auth_map_str or "").split(";"):
        style, sep, rest = group.partition(":")
        if sep and style.strip() in _AUTH_OVERRIDE_STYLES:
            globs += [glob.strip() for glob in rest.split(",") if glob.strip()]
    return list(dict.fromkeys(globs))


def _row_label(row: dict) -> str:
    """UX-2187: the element a decision row names, else its `dir_tag` and why no element is named."""
    if row.get("element"):
        return row["element"]
    return f"{row.get('dir_tag')} ({'shared root' if row.get('candidates') else 'root not in show'})"


def _annotation_lines(rows: list, element_auth_map: Optional[dict], build_roots: dict, no_inject: bool) -> list[str]:
    """UX-2187: per annotated full name - outside the four, never ran, or ran and was not forced by it (skipped
    when the row is pinned or forced by the command line, or the capture injects nothing)."""
    known = {name for owners in build_roots.values() for name in owners}
    ran: dict = {}
    for row in rows:
        for name in [row["element"]] if row.get("element") else row.get("candidates") or []:
            if name not in ran or (row.get("forced_by") and not ran[name].get("forced_by")):
                ran[name] = row
    lines = []
    annotated = element_auth_map or {}
    for name, style in annotated.items():
        if name not in known:
            lines.append(
                f"Warning: {name}'s jobserver-auth annotation cannot apply: its sandbox has no build directory"
            )
        elif style not in _AUTH_OVERRIDE_STYLES:
            lines.append(
                f"Warning: {name} annotates jobserver-auth: {style}, not one of "
                f"{', '.join(sorted(_AUTH_OVERRIDE_STYLES))}; ignored"
            )
        elif name not in ran:
            lines.append(f"Warning: {name}'s jobserver-auth annotation names an element this build never ran")
        elif not (ran[name].get("forced_by") or ran[name].get("decision") == "pinned" or no_inject):
            lines.append(
                f"Warning: {name} annotates jobserver-auth: {style} but {_row_label(ran[name])} was not forced by it "
                "(its build root is shared with an owner that declares another style, or none)"
            )
    return lines


def _legacy_annotation_lines(element_auth_map: Optional[dict], ran: set) -> list[str]:
    """UX-1311: the annotation warnings over unqualified rows - one per short spelling, its first full name."""
    named = {}
    for name, style in (element_auth_map or {}).items():
        named.setdefault(name.rsplit(":", 1)[-1], (name, style))
    lines = []
    for short, (name, style) in named.items():
        if style not in _AUTH_OVERRIDE_STYLES:
            lines.append(
                f"Warning: {name} annotates jobserver-auth: {style}, not one of "
                f"{', '.join(sorted(_AUTH_OVERRIDE_STYLES))}; ignored"
            )
        elif short not in ran:
            lines.append(f"Warning: {name}'s jobserver-auth annotation names an element this build never ran")
    return lines


def _forced_lines(rows: list) -> list[str]:
    """One line per element (UX-2187: per label) a per-element override forced."""
    lines, seen = [], set()
    for row in rows:
        label = _row_label(row)
        if row.get("forced_by") and label not in seen:
            seen.add(label)
            how = "--jobserver-auth-override" if row["forced_by"] == "command_line" else "its public: annotation"
            style = row.get("forced_style") or "a style its row does not say"
            lines.append(f"Jobserver auth: {label} forced to {style} by {how}")
    return lines


def annotations_by_name(element_auth_map: Optional[dict], elements) -> dict:
    """UX-2187: the auth map less `_with_short_names`' shim spellings - a short key no element `bst show` named."""
    return {name: style for name, style in (element_auth_map or {}).items() if ":" in name or name in elements}


def forced_auth_summary(
    decisions: list,
    auth_map_str: Optional[str],
    element_auth_map: Optional[dict],
    build_roots: Optional[dict] = None,
    no_inject: bool = False,
) -> list[str]:
    """UX-1310: one line per element a per-element override forced, then one
    warning per override glob no decision row matched, per annotation naming
    an element that never ran, and per annotation style outside the four.

    UX-2187: with `build_roots`, the rows are qualified first (`qualify_decisions`); a forced row naming no
    element is named `<dir_tag> (shared root)` or `(root not in show)`, a glob matches the shim's `dir_tag`,
    and an annotation on an element that ran unforced is warned, by full name."""
    qualified = bool(build_roots)
    rows = list(qualify_decisions(decisions or [], build_roots)[0]) if qualified else list(decisions or [])
    if not qualified:
        rows = [row for row in rows if row.get("element")]
    ran = {(row.get("dir_tag") if qualified else None) or row.get("element") for row in rows}  # host-set tags only
    lines = _forced_lines(rows)
    for glob in _auth_map_globs(auth_map_str):
        if not any(fnmatch.fnmatch(element, glob) for element in ran if element):
            lines.append(f"Warning: --jobserver-auth-override glob {glob!r} matched no element in this build")
    if qualified:
        return lines + _annotation_lines(rows, element_auth_map, build_roots or {}, no_inject)
    return lines + _legacy_annotation_lines(element_auth_map, ran)


WHEEL_SCRUBBED = "wheel_scrubbed"


def lto_preflight_warnings(decisions: list) -> list[str]:
    """UX-883: one line per element that is both on a sub-4.4 sandbox
    make and drives a compiler directly (`_COMPILER_SAFE_POLICIES`,
    UX-878's own scrub target) - the scrub is silent otherwise, so this
    names the element and the make-4.4 remedy. The row's own `auth_style`
    is `fd` only where that sandbox's make answered below 4.4 (UX-3360).
    A forced row is `forced_auth_summary`'s to say: nothing scrubbed it.
    Each line once: under a shared build root one name is many elements.

    UX-913: a `_FD_DIRECT_POLICIES` element is no longer scrubbed, so it
    gets the other line instead of none - silence would leave a reader
    unable to tell an engaged mode from a broken warning, which is how
    eight CI pairs carried `peak 2` unread."""
    lines = []
    for row in decisions or []:
        element = row.get("element")
        policy = WHEEL_SCRUBBED if row.get("wheel_scrubbed") else row.get("policy")
        if (
            not element
            or policy not in (*_COMPILER_SAFE_POLICIES, WHEEL_SCRUBBED)
            or row.get("auth_style") != "fd"
            or row.get("forced_by")
        ):
            continue
        if policy == WHEEL_SCRUBBED:
            lines.append(
                f"Warning: {element} builds a Python wheel outside the pool (sandbox make <4.4): Python closes the "
                "descriptors that make would read; make >=4.4 in the sandbox joins it"
            )
            continue
        if policy in _FD_DIRECT_POLICIES:
            lines.append(
                f"Note: {element} keeps its jobserver auth (sandbox make "
                f"<4.4, {policy}); make reads the fd directly. An element "
                f"that also drives LTO needs the flto override"
            )
            continue
        lines.append(
            f"Warning: {element} scrubbed to recipe -jN (sandbox make <4.4); "
            f"move it to make >=4.4 for fifo pool-fill, or force fd/flto"
        )
    return list(dict.fromkeys(lines))


@contextlib.contextmanager
def _open_regular_log(path: str, errors: str = "ignore"):
    """`_open_maybe_gzipped` for a log in the sandbox's rw bind: a regular file opened without waiting or
    following a link, else OSError (UX-1528 review 2)."""
    with open(path, "rb", opener=regular_file) as raw:
        gzipped = raw.read(2) == b"\x1f\x8b"
        raw.seek(0)
        with io.TextIOWrapper(gzip.GzipFile(fileobj=raw) if gzipped else raw, "utf-8", errors) as text:
            yield text


#: What `regular_file` raises for a link, a directory, a FIFO, a socket or no file at all.
_NOT_REGULAR = frozenset({errno.EINVAL, errno.ELOOP, errno.EISDIR, errno.ENXIO, errno.ENOENT})


def _copy_regular(source: str, target: str) -> bool:
    """`shutil.copyfile` for a file in the sandbox's rw bind: False, nothing written, unless it is a regular file."""
    try:
        fd = regular_file(source, os.O_RDONLY)
    except OSError as error:
        if error.errno in _NOT_REGULAR:
            return False
        raise  # UX-1827: an fd limit is a failed copy, never a file the sandbox did not write
    with open(fd, "rb") as handle, open(target, "wb") as out:
        try:
            shutil.copyfileobj(handle, out)
            out.flush()
        except OSError:
            _discard(target)  # UX-1827: one of a directory's files, which `_book` does not name
            raise
    return True


def _copied_or_gone(source: str, target: str) -> None:
    """UX-2803: what the sandboxes left at `source`, or no file: never an earlier build's."""
    if not (os.path.lexists(source) and _copy_regular(source, target)):
        _gone(target)


def _ours(lost_books: list, cpu_samples_path: str, invocation_log_path: Optional[str]) -> tuple:
    """The two, each None when the rows there are another build's (UX-2633, UX-2803), or a samples device without an end."""
    lost = dict(lost_books)
    foreign = isinstance(lost.get(cpu_samples_path), NotOurs) or not os.path.isfile(cpu_samples_path)
    old_rows = invocation_log_path in lost and os.path.exists(str(invocation_log_path))
    return None if foreign else cpu_samples_path, None if old_rows else invocation_log_path


def _copy_invocation_log(metrics_dir: str, captured: str, target: Optional[str]) -> None:
    """The shim's invocation rows out of the bind, and recc's statsd sidecar beside them (UX-1808)."""
    if target is None:
        return
    with contextlib.suppress(OSError):
        recc_cost.forget_sidecar(target)  # UX-1974: before a copy that can fail
    _copied_or_gone(captured, target)
    with contextlib.suppress(Exception):  # UX-1984: any error costs the metrics half, never a later copy-out
        recc_cost.write_sidecar(metrics_dir, target, regular_file)


def read_pid_to_element(raw_log_path: str) -> dict:
    """UX-847: pid -> element, from the same raw log `load_and_summarize`
    already folds - `stream_records`' own `pid`/`element` fields
    (`Plane2Fold.add` reads the same two). A second streaming pass
    rather than threading a second output through the fold's whole call
    graph, the same move `bga_timeline.element_spans` already makes for
    its own second reading of one log. `{}` on any failure -
    best-effort, the posture every other jobserver reader takes.
    """
    pid_to_element: dict = {}
    try:
        # UX-1546: the ledger's names are `surrogateescape` (UX-1512); this map joins them, so it decodes alike.
        with _open_regular_log(raw_log_path, "surrogateescape") as handle:
            for record in stream_records(stream_trace_events(handle)):
                pid, element = record.get("pid"), record.get("element")
                if pid is not None and element and element != "unknown":
                    pid_to_element[pid] = element
    except OSError:
        return {}
    return pid_to_element


# UX-901: `Broker`'s own live refresh (`_maybe_refresh_pid_to_element`)
# reads through this same reader - bound here rather than imported, for
# the same reason as `cpu_sampler` above.
bind_pid_to_element_reader(read_pid_to_element)


#: The binaries that can hold a jobserver token at all. The denominator
#: of `UX-892`'s wrapped share: a real `make` reads the pipe itself and
#: writes no ledger row, so its holdings are in nobody's series.
JOBSERVER_TOOLS = frozenset({"make", "gmake", "ninja"})


def read_jobserver_tool_pids(raw_log_path: str) -> tuple:
    """`UX-892`: `({element: {pid, ...}}, {element: end_t_us})`.

    The first is over `JOBSERVER_TOOLS` and is the denominator of the
    wrapped share; the second is where each element's last observed
    process exited, in the same epoch-microsecond clock
    `PoolController.tick` stamps, which is what closes an interval a
    killed wrapper never released (`UX-852`).

    A second streaming pass over the same raw log `read_pid_to_element`
    walks, for the same reason that one is a second pass: threading a
    third output through the fold's whole call graph costs more than
    re-reading a log the snapshot already has. `({}, {})` on failure.
    """
    tool_pids: dict = {}
    ends: dict = {}
    try:
        with _open_maybe_gzipped(raw_log_path, "surrogateescape") as handle:  # UX-1546: as the ledger's names
            for record in stream_records(stream_trace_events(handle)):
                pid, element = record.get("pid"), record.get("element")
                if pid is None or not element or element == "unknown":
                    continue
                if _binary_name(record.get("cmd") or "") in JOBSERVER_TOOLS:
                    tool_pids.setdefault(element, set()).add(pid)
                end = record.get("end_ts")
                if end is not None:
                    end_us = int(float(end) * 1_000_000)
                    if end_us > ends.get(element, 0):
                        ends[element] = end_us
    except OSError:
        return {}, {}
    return tool_pids, ends


def _copy_gate_state(captured: str, path: Optional[str]) -> None:
    """UX-1859: the shim's one line out of the bind, when a sandbox wrote it."""
    if path is not None and os.path.exists(captured):
        with _naming(path):
            _copy_regular(captured, path)


#: The most of the shim's one line read back: a sandbox may replace the file with anything.
GATE_STATE_MAX = 256


def read_gate_state(path: Optional[str]) -> str:
    """UX-1859: the shim's one line (`staged`, or why not), `unrecorded` when no sandbox wrote one."""
    try:
        with open(path or os.devnull, encoding="utf-8", errors="replace") as handle:
            return handle.readline(GATE_STATE_MAX).strip() or "unrecorded"
    except OSError:
        return "unrecorded"


def read_jobserver_escapes(
    raw_log_path: str, ledger_path: Optional[str] = None, ceiling: Optional[int] = None, gate=None, notes=None
) -> Optional[dict]:
    """UX-1542: `{element: [escape, ...]}` (`pool_escapes`), or None when no START carried `jsauth=`.

    UX-1543, UX-1856: a relay's pipe, named by its ledger rows, is inside the pool below the image they name.
    UX-1859: `ceiling` is the injected N, `gate` the shim's state; `notes`, when given, takes `Fold.notes()`."""
    fold = escape_fold(ledger_path, ceiling)
    try:
        with _open_maybe_gzipped(raw_log_path) as handle:
            number = 0
            for line in handle:
                if line[:1] == "/" and " pid=" not in line:
                    continue  # an opened path
                line, _cut = _last_record(line)  # UX-1610: `stream_trace_events` counts it
                if not line.startswith(("START ", "END ")) or line[-1:] != "\n":
                    continue  # UX-1564: a record without its newline was cut short
                number += not _is_no_hooks_step(line)
                line = line.rstrip("\r\n")
                head = _parse_event_head_fast(line) or _parse_event_head(line)
                if head is not None:
                    feed_escapes(fold, head, number)
    except OSError:
        return None
    return said_escapes(fold, gate, notes)


def escape_fold(ledger_path: Optional[str], ceiling: Optional[int], shard: int = 0, shards: int = 1):
    """A `pool_escapes.Fold` that knows the ledger's relay rows, the shard's own sandboxes' alone."""
    rows = iter_jsonl_rows(ledger_path)
    if shards > 1:
        rows = (r for r in rows if isinstance(r, dict) and _shard_of_sandbox(str(r.get("inv")), shards) == shard)
    return pool_escapes.Fold(pool_escapes.relay_bindings(rows), pool_escapes.SLACK, ceiling)


def _is_no_hooks_step(line: str) -> bool:
    """Whether the spine wrote this START or END, or a shell's fork did (UX-4463): such a line ages no sandbox of `pool_escapes.Fold`."""
    return line.endswith((" src=spine", " src=fork"), 0, line.find(" cmd="))


def feed_escapes(fold, head: tuple, number: int) -> None:
    """UX-3781: one parsed START or END, `number` the hook's lines so far, into `fold`: the one reading both passes share."""
    event, fields, element, invocation, rusage, source, _exit, cmd, jsauth, framing = head
    if source != "hook":
        return  # the spine's record of the same pid carries no auth and is no exec
    sandbox = invocation or element
    try:
        pid, ppid, ts = int(fields["pid"]), int(fields["ppid"]), float(fields["ts"])
    except (KeyError, ValueError):
        return
    if not _in_range({"pid": pid, "ppid": ppid, "ts": ts}, rusage):
        return  # UX-1682
    if event == "START":
        start = _start_word(fields).get("start")
        fold.start(sandbox, (element, pid, ppid, ts, cmd, jsauth, framing, start), invocation, number)
    else:
        cpu = rusage["utime"] + rusage["stime"] if {"utime", "stime"} <= rusage.keys() else None
        fold.end(sandbox, pid, ts, None if cpu is None else int(round(cpu * 1e6)), number)


def said_escapes(fold, gate, notes: Optional[dict]) -> Optional[dict]:
    """The rows of a fold that has read every line, `notes` filled beside them; None where no START carried an auth."""
    fold.gate = gate
    if notes is not None:
        notes.update(fold.notes())
    return fold.escapes() if fold.authed else None


def report_escapes(report: dict, jobserver, raw_log_path: str, ledger_path, gate_state_path, fold=None) -> None:
    """UX-1859: `jobserver_escapes`, and `jobserver_gate` (the ceiling, the gate's state, the residue read) beside it:
    null both where no `jsauth=` was read. `fold` (UX-3781) is the shards' own, read beside their records."""
    notes: dict = {}
    escapes = None
    if jobserver and fold is not None:
        escapes = said_escapes(fold, read_gate_state(gate_state_path), notes)
    elif jobserver:
        escapes = read_jobserver_escapes(raw_log_path, ledger_path, jobserver, read_gate_state(gate_state_path), notes)
    report["jobserver_escapes"] = escapes
    report["jobserver_gate"] = notes if escapes is not None else None


_SURROGATE = re.compile("[\udc80-\udcff]")


class JobserverReads:
    """UX-1440: `read_jobserver_tool_pids`' and `read_pid_to_element`' answers, taken from the records a shard pairs.

    `pids` is `{pid: (rank, element)}`: a rank is the record's place in the serial pass's yield order, so
    merging shards of any partition keeps the serial last writer. `tool_pids` and `ends` are a union and a max.
    """

    def __init__(self, asks: Optional[tuple] = None):
        self.asks = asks  # UX-3781: the ledger's path and the ceiling, when the shards read the escapes too
        self.escapes: Optional[pool_escapes.Fold] = None
        self.tool_pids: dict = {}
        self.ends: dict = {}
        self.pids: dict = {}
        self.raw: dict = {}  # UX-1600: `(sandbox, pid, ignore form)` -> the `surrogateescape` form, off its own line
        self.invocations: dict = {}  # UX-2187: raw-log name -> the invocation ids its records carry
        self.sandboxes_of: dict = {}  # UX-3088: a shim pid several sandboxes had -> how many
        self.named: dict = {}  # UX-3940: a sandbox -> its element, as the report's own records are named

    def name(self, line: str) -> str:
        """UX-1600: `line`, read with `surrogateescape`, in the `ignore` form the parse keys on; a raw-byte element's
        own form is kept per pid, so the maps join the ledger's (UX-1512) as `read_pid_to_element` does."""
        if line.isascii() or not _SURROGATE.search(line):
            return line
        tokens = line.split(" ", 5)
        if len(tokens) > 5 and tokens[1][4:].isdigit() and tokens[4].startswith("element="):
            raw = tokens[4][8:]
            plain = raw.encode("utf-8", "surrogateescape").decode("utf-8", "ignore")
            self.raw[(_sandbox_of(line), int(tokens[1][4:]), plain)] = raw  # a reused pid is another sandbox's
        return line.encode("utf-8", "surrogateescape").decode("utf-8", "ignore")

    def add(self, record: dict, rank: int) -> None:
        pid, element = record.get("pid"), record.get("element")
        if pid is None or not element or element == "unknown":
            return
        if self.raw:
            written = str(record["invocation"]).partition(".")[0] if record.get("invocation") is not None else None
            element = self.raw.get((written, pid, element), element)  # the line's own `inv=`, before `own_sandbox`
        if record.get("invocation") is not None:
            self.invocations.setdefault(element, set()).add(str(record["invocation"]))
        if _binary_name(record.get("cmd") or "") in JOBSERVER_TOOLS:
            self.tool_pids.setdefault(element, set()).add(pid)
        end = record.get("end_ts")
        if end is not None:
            end_us = int(float(end) * 1_000_000)
            if end_us > self.ends.get(element, 0):
                self.ends[element] = end_us
        held = self.pids.get(pid)
        if held is None or rank > held[0]:
            self.pids[pid] = (rank, element)

    def merge(self, other: "JobserverReads") -> None:
        if self.escapes is None:
            self.escapes = other.escapes
        elif other.escapes is not None:
            self.escapes.absorb(other.escapes)
        for element, pids in other.tool_pids.items():
            self.tool_pids.setdefault(element, set()).update(pids)
        for element, ids in other.invocations.items():
            self.invocations.setdefault(element, set()).update(ids)
        for element, end_us in other.ends.items():
            if end_us > self.ends.get(element, 0):
                self.ends[element] = end_us
        for pid, held in other.pids.items():
            mine = self.pids.get(pid)
            if mine is None or held[0] > mine[0]:
                self.pids[pid] = held

    def finish(self) -> tuple:
        """`(tool_pids, element_ends, pid_to_element)`, as the two readers return them."""
        return self.tool_pids, self.ends, {pid: element for pid, (_rank, element) in self.pids.items()}

    def held(self) -> dict:
        """What `report_block` credits the held tokens by: `held_invocations` and `sandboxes_of`."""
        ids = {name: sorted(found) for name, found in self.invocations.items()}
        return {"held_invocations": ids, "sandboxes_of": self.sandboxes_of}

    def name_decisions(self, rows: list) -> list:
        """UX-3940: the shim's rows, one that names no element named by its sandbox."""
        named = {sandbox: element for sandbox, element in self.named.items() if element != "unknown"}
        return name_decisions(rows, named, self.sandboxes_of)


def count_memory_psi_withdraws(path: str) -> int:
    """UX-850: `withdraw` rows the memory-PSI bound caused, in the same
    ledger `summarize_jobserver_ledger` reads - distinguished only by
    `_handle_overload`'s own `memory psi ...` reason text, so no schema
    change to the row itself was needed. Read as every ledger reader reads it: a raw byte raises nothing."""
    return sum(
        1
        for row in iter_jsonl_rows(path)
        if isinstance(row, dict)
        and row.get("action") == "withdraw"
        and str(row.get("reason", "")).startswith("memory psi")
    )


def hash_cache_key_lines(text: str) -> dict:
    """UX-844: an order-independent digest of `bst show --format
    '%{name} %{full-key}'` output - `{"sha256": ..., "elements": N}`.

    Sorted before hashing so two runs that resolved elements in a
    different order still compare equal; a later capture's own
    `cache_key_set` is comparable against this one only when both
    hashed the same shape.
    """
    lines = sorted(line for line in text.splitlines() if line.strip())
    digest = hashlib.sha256("\n".join(lines).encode()).hexdigest()
    return {"sha256": digest, "elements": len(lines)}


#: UX-1082: one `Pipeline` block element line is
#: `%{state: >12} %{full-key} %{name} %{workspace-dirs}` - the key is
#: 64 hex chars, or 64 `?` while a source is not yet resolved.
_PIPELINE_ELEMENT_RE = re.compile(r"([0-9a-f]{64}|\?{64})\s+(\S+)\s*$")


def read_cache_key_set_from_plane1_log(plane1_log_path: Optional[str]) -> Optional[dict]:
    """UX-1082: the pre-build key set, read from the build's own Plane 1
    `Pipeline` block instead of a second, option-blind `bst show` - the
    block already reflects the options this build ran with. `None`
    ("unread") when the block is absent, empty, or any key has not
    resolved yet, rather than hashing a guessed subset.
    """
    if not plane1_log_path or not os.path.exists(plane1_log_path):
        return None
    lines = []
    in_block = False
    try:
        with open(plane1_log_path, encoding="utf-8", errors="replace") as handle:
            for raw in handle:
                stripped = raw.rstrip("\n")
                if not in_block:
                    if stripped.endswith("Pipeline"):
                        in_block = True
                    continue
                if "=" * 20 in stripped:
                    break
                match = _PIPELINE_ELEMENT_RE.search(stripped)
                if not match:
                    continue
                key, name = match.group(1), match.group(2)
                if key.startswith("?"):
                    return None
                lines.append(f"{name} {key}")
    except OSError:
        return None
    if not lines:
        return None
    return hash_cache_key_lines("\n".join(lines))


#: UX-846: the tools this *held-token* wrapper covers - none of them
#: reads `MAKEFLAGS`. Cargo is pass-through by construction (no wrapper
#: directory entry), so it is not probed. UX-880's GCC-driver shim (also
#: in the wrapper directory) is a different mechanism - it never holds a
#: token, so it is not in this probe either.
JOBSERVER_WRAPPED_TOOLS = ("ld.lld", "lld", "lld-link", "ld.gold", "mold", "ninja", "make")  # UX-1543: make relays

#: The wrapper scripts, bind-mounted read-only ahead of `PATH` (UX-846).
JOBSERVER_WRAPPERS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobserver", "client", "wrappers")


def admission_refusal(jobserver) -> Optional[str]:
    """UX-2611: the line refusing a pool asked for with the removed `BGA_ADMISSION=1` set, else `None`."""
    if not jobserver or os.environ.get("BGA_ADMISSION") != "1":
        return None
    return (
        "bga: BGA_ADMISSION=1 was removed: it could hang and was slower than --jobserver auto alone; unset "
        "it (without --plan, --bst-patch jobserver gives one pool over builders and recipes); nothing was captured"
    )


def missing_positionals(project_dir, output, cmd) -> Optional[str]:
    """UX-2199: the line naming the positionals left out, when `bst` itself was read as one of them."""
    if is_bst_command(cmd):
        return None
    if is_bst_command([project_dir]) and not os.path.isdir(project_dir):
        missing, took, role = "PROJECT_DIR and OUTPUT are", project_dir, "PROJECT_DIR"
    elif is_bst_command([output]) and not os.path.isdir(output):
        missing, took, role = "OUTPUT is", output, "OUTPUT"
    else:
        return None
    return f"{missing} missing: `{took}` was read as {role}; write `run PROJECT_DIR OUTPUT -- bst ...`"


BST_PATCH_CHANGED = "bga: --bst-patch: BuildStream was {} when the capture began and is {} now; nothing was captured"


def bst_patch_refusal(jobserver, pool, plan, cmd, cwd=None) -> Optional[str]:
    """UX-2212: the line refusing `--bst-patch jobserver` for a capture it cannot serve, else `None`."""
    why = None
    if not jobserver:
        why = "needs --jobserver auto|N, which is off"
    elif pool == "fixed":
        why = "needs the dynamic pool: --jobserver-pool fixed has no audit to bring a dead bst's tokens home"
    elif not is_bst_command(cmd):
        what = bst_patch_describe(cmd[0], os.environ, cwd)
        why = f"needs `bst` itself after --, not a wrapper command ({what}); name the venv's bin/bst after --"
    elif plan:
        why = "does not run with --plan: its Broker moves the vault into proxies every 0.1 s"
    elif not _own_proc():
        why = "needs this pid namespace's /proc: bst's keeper finds its orphans there"
    return f"bga: --bst-patch: {why}; nothing was captured" if why else None


def _own_proc() -> bool:
    try:
        return os.readlink("/proc/self") == str(os.getpid())
    except OSError:
        return False


def probe_jobserver_wrapper_policy(tools: tuple[str, ...] = JOBSERVER_WRAPPED_TOOLS) -> list[dict]:
    """UX-846: one row per wrapped tool name, `{tool, version, policy}`.

    Run once, host-side, before the build - one `--version` per tool,
    not two: its first output line is the version, and the same output
    is checked for a `jobserver` mention (`pass-through`, routed around
    the wrapper - the wrapper checks the same fact again at run time,
    belt and braces). `absent`: not on the host `PATH`. `held`: found
    and silent about the protocol - the wrapper sizes it. Bounded at 2s;
    a tool that hangs is reported `held`, the safe assumption, rather
    than blocking the capture.
    """
    rows = []
    tick = progress.ticker("jobserver wrapper policy", total=len(tools))
    for index, tool in enumerate(tools, 1):
        tick.step(index)
        path = shutil.which(tool)
        if not path:
            rows.append({"tool": tool, "version": None, "policy": "absent"})
            continue
        version, policy = None, "held"
        try:
            probed = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=2, check=False)
            out = probed.stdout.strip()
            version = out.splitlines()[0] if out else None
            if "jobserver" in (probed.stdout + probed.stderr).lower():
                policy = "pass-through"
        except (OSError, subprocess.TimeoutExpired):
            pass
        rows.append({"tool": tool, "version": version, "policy": policy})
    tick.done()
    return rows


# BuildStream subcommands whose trailing non-flag tokens name elements -
# what `_cmd_target` scans a `bst [OPTS] SUBCOMMAND [OPTS] TARGET...`
# argv for (UX-842's real shape: `bst --config bst-b.conf build all.bst`).
_BST_TARGET_SUBCOMMANDS = frozenset({"build", "show", "track", "checkout"})

# UX-873: each subcommand's own valued options, read off
# `buildstream._frontend.cli.cli.commands[name].params` (BuildStream
# 2.8.0, this box) the same way UX-870 read the global group's - every
# one of them takes exactly one value, so one arity is enough. `track`
# and `checkout` are not top-level commands in this installed bst (only
# `source track`/`source checkout`, out of scope), so carry no entry -
# `_cmd_target` skips nothing extra for either, as before this task.
_BST_SUBCOMMAND_OPTIONS_ONE_VALUE = {
    "build": frozenset({"--deps", "-d", "--artifact-remote", "--source-remote"}),
    "show": frozenset({"--except", "--deps", "-d", "--order", "--format", "-f"}),
}


def _cmd_targets(cmd: list[str]) -> list[str]:
    """UX-842/873/1356: every element name in the `bst` command about to
    run, in argv order and spelled as typed (`j.bst:x.bst` intact) - a
    subcommand option's own value (`_BST_SUBCOMMAND_OPTIONS_ONE_VALUE`)
    is skipped rather than read as a target, so `bst build --deps all
    t.bst` reads `t.bst`, not `all`. An invocation shaped unlike this
    project's own captures degrades to `[]`."""
    for i, tok in enumerate(cmd):
        if tok in _BST_TARGET_SUBCOMMANDS:
            valued = _BST_SUBCOMMAND_OPTIONS_ONE_VALUE.get(tok, frozenset())
            targets = []
            skip_value = False
            for later in cmd[i + 1 :]:
                if skip_value:
                    skip_value = False
                    continue
                if later in valued:
                    skip_value = True
                    continue
                if not later.startswith("-"):
                    targets.append(later)
            return targets
    return []


def _cmd_target(cmd: list[str]) -> Optional[str]:
    """UX-842: the first of `_cmd_targets`, or `None`, which
    `read_project_max_jobs` turns into an unknown `project_max_jobs`
    rather than a wrong one."""
    targets = _cmd_targets(cmd)
    return targets[0] if targets else None


def _parse_max_jobs_from_vars(vars_raw: str) -> Optional[int]:
    """UX-842: `%{vars}`'s own `max-jobs:` line. `None` on any
    unparseable shape - a future bst version changing it must degrade,
    not raise (same posture as `bst_show_to_graph._parse_yaml_mapping`)."""
    try:
        import yaml
    except ImportError:
        return None
    try:
        data = yaml.safe_load(vars_raw)
    except yaml.YAMLError:
        return None
    if not isinstance(data, dict):
        return None
    value = data.get("max-jobs")
    if value is None:
        return None
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def read_project_max_jobs(project_dir: str, cmd: list[str]) -> Optional[int]:
    """UX-842: the project's own `max-jobs`, read once before the build
    via `bst show --format '%{vars}'` on the build's own target - the
    same value BuildStream composes into every non-pinned sandbox's
    `-j`. `None` on any failure (no target recoverable, `bst` missing, a
    non-zero exit, an unparseable value) - the shim then treats every
    `-jK` as `joined`, this mode's behavior before this row."""
    target = _cmd_target(cmd)
    if target is None:
        return None
    try:
        proc = subprocess.run(
            [cmd[0], "show", "--format", "%{vars}", target],
            cwd=project_dir,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    return _parse_max_jobs_from_vars(proc.stdout)


class _ElementKindsMap(dict):
    """UX-871: `_parse_element_kinds`'s return - a `{name: kind}` dict
    (compares equal to a plain one) plus `.junctions`/`.collisions`,
    the summary of what a junction-qualified `bst show` resolved. UX-2187: `.build_roots` is
    `{work-directory key: [full names]}` from the show's `%{vars}`, `{}` when it produced none."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.junctions = 0
        self.collisions = 0
        self.build_roots: dict[str, list[str]] = {}


def _parse_element_kinds(show_output: str) -> "_ElementKindsMap":
    """UX-843/871: `%{name} %{kind}` lines -> `{name: kind}`, under
    both the full spelling `bst show` prints (`Plugin._get_full_name`,
    junction-qualified) and, when it carries a `:`, the bit after its
    last one too - the shim derives only that from bwrap's `--dir`
    (`element_from_build_root`), never the junction prefix. The first
    junction to claim a given short spelling wins; a later one shipping
    the same relative name is a collision, counted, not stored. A line
    that does not split into exactly two tokens is skipped, not raised
    on - the same degrade-not-raise posture as `_parse_max_jobs_from_vars`."""
    kinds = _ElementKindsMap()
    for line in show_output.splitlines():
        parts = line.split()
        if len(parts) == 2:
            kinds[parts[0]] = parts[1]
    owners, kinds.junctions, kinds.collisions = _claim_short_names(list(kinds))
    for short, owner in owners.items():
        kinds.setdefault(short, kinds[owner])
    return kinds


def _claim_short_names(names) -> tuple[dict, int, int]:
    """UX-1311: `({short: owning full name}, junctions, collisions)` over
    every element name. A top-level name owns itself; among junction-
    qualified names the first claimant of a short spelling wins and a
    later different one is a collision, counted, not stored. UX-1320: a
    junctioned name whose short spelling a top-level name owns counts too."""
    owners = {name: name for name in names if ":" not in name}
    junctions = collisions = 0
    for name in names:
        if ":" not in name:
            continue
        junctions += 1
        short = name.rsplit(":", 1)[-1]
        owner = owners.setdefault(short, name)
        if owner != name:
            collisions += 1
    return {k: v for k, v in owners.items() if k != v}, junctions, collisions


def jobserver_kinds_warning(
    jobserver: Optional[int],
    element_kinds: Optional[dict],
    diagnostic: Optional[dict] = None,
    kinds_read_path: Optional[str] = None,
) -> Optional[str]:
    """UX-843's verifier: a failed kinds read must not switch the mode
    off silently - no sandbox kind is resolved, so only a recipe whose
    own env still carries `JOBS` joins (`jobs_env`, UX-859); every
    other decision reads `unknown_kind`. The line to print, or `None`
    when there is nothing to say. UX-870: `diagnostic`'s `reason` and
    `kinds_read_path` (the written `kinds_read.json`) are named too,
    when given, so the warning is answerable without a second run."""
    if not jobserver or element_kinds is not None:
        return None
    line = (
        "Warning: bst show gave no element kinds - only a recipe that "
        "itself spends JOBS joins the jobserver this capture (every "
        "other decision reads unknown_kind)"
    )
    if diagnostic and diagnostic.get("reason"):
        line += f" ({diagnostic['reason']}"
        line += f", see {kinds_read_path})" if kinds_read_path else ")"
    return line


def read_element_kinds_for_jobserver(project_dir: str, cmd: list[str]) -> tuple[Optional[dict], dict]:
    """UX-843/UX-870: every element's own kind, one `bst show --format
    '%{name} %{kind}'` before the build - the *user's own* global
    options (`_bst_global_options`) placed before `show`, since `-o`,
    `--config`, `--directory` change what a project resolves to; no
    target runs with none (BuildStream's own default-target rule), same
    shape as `read_project_max_jobs` otherwise: one call, one timeout.

    Returns `(kinds, diagnostic)`. `kinds` is `None` on any failure -
    the shim then treats every element as `unknown_kind`. `diagnostic`
    is always given back (`caller` writes it to `kinds_read.json`):
    `{"argv": [...], "count": N, "junctions": N, "collisions": N}` on
    success (UX-871: the junctioned names stored under both
    spellings, and the short spellings that collided), `{"argv": [...] or None,
    "returncode": N or None, "stderr_tail": "...", "reason":
    "no-target"|"exit"|"no-lines"|"timeout"|"oserror"}` on failure -
    `no-target` only when `cmd` carries no subcommand at all, so there
    is nowhere to graft `show` onto; a real command with a subcommand
    but no positional element still runs, per the rule above.

    Not `read_element_kinds` (below): that one reads `.bst` files
    directly, for UX-68's project-directory-only use; this reads `bst
    show`, the same way `read_project_max_jobs` does, so the two agree
    on what a `bst show`-composed sandbox actually saw.
    """
    global_opts, has_subcommand = _bst_global_options(cmd)
    if not has_subcommand:
        return None, {"argv": None, "returncode": None, "stderr_tail": "", "reason": "no-target"}
    target = _cmd_target(cmd)
    argv = [cmd[0], *global_opts, "show", "--format", "%{name} %{kind}"]
    if target is not None:
        argv.append(target)
    try:
        proc = subprocess.run(
            argv,
            cwd=project_dir,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
    except subprocess.TimeoutExpired:
        return None, {"argv": argv, "returncode": None, "stderr_tail": "", "reason": "timeout"}
    except OSError as exc:
        return None, {"argv": argv, "returncode": None, "stderr_tail": str(exc)[-2000:], "reason": "oserror"}
    if proc.returncode != 0:
        return None, {"argv": argv, "returncode": proc.returncode, "stderr_tail": proc.stderr[-2000:], "reason": "exit"}
    kinds = _parse_element_kinds(proc.stdout)
    if not kinds:
        return None, {
            "argv": argv,
            "returncode": proc.returncode,
            "stderr_tail": proc.stderr[-2000:],
            "reason": "no-lines",
        }
    return kinds, {"argv": argv, "count": len(kinds), "junctions": kinds.junctions, "collisions": kinds.collisions}


_PROJECT_NAME_RE = re.compile(r"^project-name:\s*['\"]?([^'\"\s]+)", re.M)


class _ElementProjects(dict):
    """UX-1320: `{full name: project-name}` plus `.build_deps`, each element's direct build dependencies."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.build_deps: dict[str, list[str]] = {}


def _parse_element_projects(stdout: str) -> "_ElementProjects":
    """UX-1320: `%{name}<US>%{vars}[<US>%{build-deps}]<RS>` records -> `{full name: project-name}`;
    a record lacking either is skipped."""
    projects = _ElementProjects()
    for record in stdout.split(RECORD_SEP):
        parts = record.split(FIELD_SEP, 2)
        match = _PROJECT_NAME_RE.search(parts[1]) if len(parts) >= 2 else None
        if match and parts[0].strip():
            projects[parts[0].strip()] = match.group(1)
            if len(parts) == 3:
                projects.build_deps[parts[0].strip()] = _parse_dep_list(parts[2])
    return projects


def read_element_projects(project_dir: str, cmd: list[str]) -> Optional[dict[str, str]]:
    """UX-1320: every element's own `project-name`, one `bst show` over the
    build's target with the user's global options - `read_element_kinds_for_jobserver`'s
    posture: one call, one timeout, `None` on any failure rather than a raise."""
    global_opts, has_subcommand = _bst_global_options(cmd)
    if not has_subcommand:
        return None
    target = _cmd_target(cmd)
    argv = [
        cmd[0],
        *global_opts,
        "show",
        "--format",
        FIELD_SEP.join(["%{name}", "%{vars}", "%{build-deps}"]) + RECORD_SEP,
    ]
    if target is not None:
        argv.append(target)
    try:
        proc = subprocess.run(argv, cwd=project_dir, capture_output=True, text=True, check=False, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return (_parse_element_projects(proc.stdout) or None) if proc.returncode == 0 else None


def junction_name_map(element_projects: dict[str, str]) -> tuple[dict[tuple[str, str], str], list[str]]:
    """UX-1320: `({(project, project-relative name): Plane 1 name}, ambiguous projects)`.
    A project two junction prefixes resolve to is ambiguous: its elements keep
    `<project>/<element>`, never one prefix's full name."""
    prefixes: dict[str, set] = defaultdict(set)
    for full, project in element_projects.items():
        prefixes[project].add(full.rsplit(":", 1)[0] if ":" in full else "")
    ambiguous = sorted(project for project, seen in prefixes.items() if len(seen) > 1)
    names = {}
    for full, project in element_projects.items():
        short = full.rsplit(":", 1)[-1]
        names[(project, short)] = f"{project}/{short}" if project in ambiguous else full
    return names, ambiguous


_NOTHING_UNREAD = {"trace_lines": 0, "opens_blocks": 0, "invocation_rows": 0}


def read_json_rows(path: str) -> tuple[list[dict], int]:
    """UX-2632: a row-per-line JSON log's rows, and how many lines hold none: a killed writer or a full disk tears one."""
    rows, unreadable = [], 0
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except (ValueError, RecursionError):
                row = None
            if isinstance(row, dict):
                rows.append(row)
            else:
                unreadable += 1
    return rows, unreadable


#: The fields of an invocation row that are not text, and what each is.
_ROW_NUMBERS = {"invocation_id": (int, str), "started_at": (int, float), "started_monotonic": (int, float)}


def read_sandbox_rows(path: str) -> tuple[list[dict], int]:
    """UX-1976: `read_json_rows` of the shim's invocation log, which a sandbox can write to: a field of another type
    than the shim gives it is absent, so no reader of a row meets one it cannot hash, compare or add."""
    rows, unreadable = read_json_rows(path)
    whole = [{key: value for key, value in row.items() if _is_shim_value(key, value)} for row in rows]
    return whole, unreadable


def _is_shim_value(key: str, value) -> bool:
    if key in ("spine_traced", "leavers_read", "forks_read"):
        return True
    if key not in _ROW_NUMBERS:
        return isinstance(value, str)
    if isinstance(value, bool) or not isinstance(value, _ROW_NUMBERS[key]):
        return False
    return isinstance(value, str) or abs(value) < recc_cost.MAX_VALUE  # an infinity, a NaN, or no clock's reading


#: A CPU sample is stamped before the rows of its tick are read: one this close before a sandbox's row is that sandbox's.
_SAMPLE_BEFORE_ROW_S = 0.02


def split_shared_pids(rows: list) -> tuple[list, dict]:
    """UX-3200: `(rows, {shim pid: [the instant each of its sandboxes began]})` for each pid several rows carry, all with
    the hook's clock: its first row is `PID.1`, the next `PID.2`. No such pid: the same rows and `{}`."""
    windows = recc_cost.reused_windows([row for row in rows if row.get("invocation_id") is not None])
    own = {id(row): f"{pid}.{at}" for pid, found in windows.items() for at, (_since, row) in enumerate(found, 1)}
    renamed = [{**row, "invocation_id": own[id(row)]} if id(row) in own else row for row in rows] if own else rows
    return renamed, {pid: [since for since, _row in found] for pid, found in windows.items()}


def own_sandbox(windows: dict, invocation: Optional[str], at: float) -> Optional[str]:
    """The sandbox of `invocation` that had begun at `at`; the bare pid where its own row was lost or none shares it."""
    began = bisect.bisect_right(windows.get(invocation) or (), at)
    return f"{invocation}.{began}" if began else invocation


def _own_samples(rows: list, windows: dict) -> list:
    """UX-3200: the CPU sampler's rows, a root that several sandboxes had replaced by its own sandbox."""
    if not windows:
        return rows
    out = []
    for row in rows:
        root, at = row.get("root"), row.get("t")
        if root is not None and isinstance(at, (int, float)) and str(root) in windows:
            row = {**row, "root": own_sandbox(windows, str(root), at + _SAMPLE_BEFORE_ROW_S)}
        out.append(row)
    return out


def _name_the_split(
    rows: list, windows: dict, resolved: Optional[dict], named_by_tag: Callable[[dict], bool]
) -> tuple[Optional[dict], dict]:
    """UX-3200: `(resolved, {sandbox: [(since, row, element or None)]})` for the sandboxes `split_shared_pids` told apart.
    One its commands and project do not name is its `dir_tag`'s, when `named_by_tag` says that is a name."""
    if not windows:
        return resolved, {}
    named, found = dict(resolved or {}), {}
    for row in rows:
        own, tag = str(row.get("invocation_id")), row.get("dir_tag")
        if own.partition(".")[0] not in windows or row.get("started_monotonic") is None:
            continue
        if own not in named and tag and named_by_tag(row):
            named[own] = tag
        found[own] = [(row["started_monotonic"], row, named.get(own))]
    return named, found


def needs_element_projects(invocation_log_path: Optional[str], project_dir: Optional[str]) -> bool:
    """UX-1320: whether any sandbox ran in a project other than the top one - the only case `bst show` is paid for."""
    if not invocation_log_path or not project_dir or not os.path.exists(invocation_log_path):
        return False
    top = read_scalar_key(os.path.join(project_dir, "project.conf"), "name")
    projects = {row.get("project") for row in read_sandbox_rows(invocation_log_path)[0]}
    return bool(projects - {None, top})


def _reused_shim_pids(rows: list, spans: list, logs, element_projects) -> dict:
    """UX-1973: `{shim pid: the one element all its rows name, or None}` for the pids several sandboxes had and no clock
    tells apart. A row is named by its own commands or its project; by timing never, for the pid's duration is both
    sandboxes'."""
    count = Counter(str(row["invocation_id"]) for row in rows if row.get("invocation_id") is not None)
    shared = [row for row in rows if count[str(row.get("invocation_id"))] > 1]
    if not shared:
        return {}
    alone = [{**row, "invocation_id": str(at)} for at, row in enumerate(shared)]  # each row an id of its own
    found: dict = {}
    if logs is not None:
        said = [row for row in alone if logs.digests.get(row.get("commands_digest") or "")]
        found = correlate_invocations(said, spans, command_digests=logs.digests, settled=logs.settled)["resolved"]
    named = resolve_junction_names(alone, element_projects, found)[0] or {}
    element = {id(row): named.get(str(at)) for at, row in enumerate(shared)}
    names: dict = {}
    for row in shared:
        names.setdefault(str(row.get("invocation_id")), set()).add(element[id(row)])
    return {key: next(iter(found)) if len(found) == 1 else None for key, found in names.items()}


def _never_by_timing(rows: list, windows: dict, digests: dict) -> list:
    """UX-3200: `rows` for `correlate_invocations`, a sandbox of a shared pid with a start only when its commands are known."""
    out = [dict(row) for row in rows]
    for row in out:
        if str(row.get("invocation_id")).partition(".")[0] in windows and not digests.get(
            row.get("commands_digest") or ""
        ):
            row["started_at"] = None
    return out


#: How far before its element's logged BUILD START a sandbox may begin and still raise a doubt; 0.46 s was measured.
_DOUBT_BEFORE_START_S = 30.0


def _could_be(row: dict, spans: list, logs) -> set:
    """UX-3088: the elements a sandbox that nothing names may belong to: those building when it started, less one whose
    whole logs hold other commands than some log does: a plugin may run one that no log describes (UX-3581)."""
    at, digest = row.get("started_at"), row.get("commands_digest")
    building = {
        span["element"]
        for span in spans
        if at is None or span["start"] - _DOUBT_BEFORE_START_S <= at <= span["end"] + DIGEST_SPAN_TOLERANCE_S
    }
    if not digest or not logs.digests.get(digest):
        return building
    return {el for el in building if el not in logs.settled} | set(logs.digests[digest])


@functools.lru_cache(maxsize=4)
def _by_ending(elements: frozenset) -> dict:
    """`{tag: {element: whether it is the whole name}}` for each run of last segments of the names in `elements`."""
    found: dict = {}
    for element in elements:
        end = element.rsplit(":", 1)[-1]
        found.setdefault(end, {})[element] = True
        while "/" in end:
            end = end.partition("/")[2]
            found.setdefault(end, {}).setdefault(element, False)
    return found


def _spelled_by(tag: str, elements: Iterable[str], whole: bool = False) -> set:
    """The `elements` whose name `tag` spells, whole or its last segments: a `build-root` need not hold the whole name.
    `whole`: under BuildStream's own root it does."""
    return {
        element for element, all_of_it in _by_ending(frozenset(elements)).get(tag, {}).items() if all_of_it or not whole
    }


def _holds_the_whole_name(row: dict, elements: Iterable[str]) -> bool:
    """UX-3582: whether `row`'s tag came from BuildStream's own root. `/buildstream/%{element-name}` looks like one too: its
    `project` is then the first folder of a listed name."""
    project = row.get("project")
    return bool(project) and not _spelled_by(f"{project}/{row.get('dir_tag')}", elements)


def _tag_is_a_name(row: dict, elements: Set, sole: Set) -> bool:
    """UX-3582: whether `row`'s `dir_tag` is one element's name and could be no other's: under a root of the project's own
    it may be the last segments of a longer one."""
    tag = row.get("dir_tag")
    return tag in sole and (_holds_the_whole_name(row, elements) or len(_spelled_by(str(tag), elements)) == 1)


def _not_a_name(nameless: Iterable[dict], elements: Set, rows: Iterable[dict] = ()) -> dict:
    """`{sandbox: "unknown"}` for each of `nameless` whose tag two elements' names end in: the shim wrote on its records
    what is the whole name of one (UX-3582). And for one whose tag, on each of its `rows`, is a folder's name: the shared
    build root's, or a source folder's (UX-4467)."""
    if not elements:
        return {}
    named = {str(row.get("invocation_id")) for row in rows if ".bst" in str(row.get("dir_tag"))}
    out = {}
    for row in nameless:
        tag, sandbox = str(row.get("dir_tag") or "unknown"), str(row.get("invocation_id"))
        shared = tag in elements and not _holds_the_whole_name(row, elements) and len(_spelled_by(tag, elements)) > 1
        if shared or (tag != "unknown" and ".bst" not in tag and sandbox not in named):
            out[sandbox] = "unknown"
    return out


def _rows_of_the_rowless(rows: list, left: dict) -> list:
    """UX-3580: a row for each sandbox of `left`, `{sandbox: {tag: first instant}}` of the trace, that none of `rows` is of:
    a full disk lost it. Its start is put on the rows' own clock; no commands are known.

    A pid with a row had another sandbox too where a record has another tag, or is older than the row."""
    known = {str(row.get("invocation_id")): row for row in rows}
    ahead = [
        row["started_at"] - row["started_monotonic"]
        for row in rows
        if row.get("started_at") is not None and row.get("started_monotonic") is not None
    ]
    offset = sorted(ahead)[len(ahead) // 2] if ahead else None

    def of_its_row(sandbox: str, tag: str, at: Optional[float]) -> bool:
        row = known.get(sandbox)
        if row is None:
            return False
        early = at is not None and row.get("started_monotonic") is not None and at < row["started_monotonic"]
        return tag == (row.get("dir_tag") or "unknown") and not early

    return [
        {
            "invocation_id": f"{sandbox}.0",
            "dir_tag": None if tag == "unknown" else tag,
            "started_at": None if offset is None or at is None else at + offset,
        }
        for sandbox, tags in left.items()
        for tag, at in tags.items()
        if not of_its_row(sandbox, tag, at)
    ]


def _nameless_sandboxes(rows: list, resolved: Optional[dict], elements: Set, sole: Set, reused: set) -> list:
    """UX-3430: the rows of the sandboxes whose records carry no element's name: nothing resolved one, and its `dir_tag`
    is not one element's alone. A pid of its own with the `.bst` tag of an element the run does not list has that name:
    under BuildStream's own root, though a listed name ends in it (UX-3582)."""
    return [
        row
        for row in rows
        if str(row.get("invocation_id")) not in (resolved or {})
        and not _tag_is_a_name(row, elements, sole)
        and (
            _shim_pid(row) in reused
            or not str(row.get("dir_tag")).endswith(".bst")
            or _spelled_by(str(row.get("dir_tag")), elements, whole=_holds_the_whole_name(row, elements))
        )
    ]


def _shim_pid(row: dict) -> str:
    return str(row.get("invocation_id")).partition(".")[0]


def _why_nameless(rows: list, reused: set) -> str:
    """What `rows`, sandboxes that nothing names, say of themselves in a reason."""
    if all(_shim_pid(row) in reused for row in rows):
        return "of this capture had the same process id as another and could not be named"
    return "of this capture could not be named"


def _owners_of(row: dict, spans: list, logs, elements: Set) -> Set:
    """The elements `row`, a sandbox that nothing names, may belong to: the one its tag spells, else those `_could_be` says,
    else any that was building: a sandbox no label describes is in no log. With no Plane 1 that is any of `elements`."""
    if spelled := re.match(r"(.*?\.bst)(?:/|$)", str(row.get("dir_tag"))):
        return _spelled_by(spelled[1], elements, whole=_holds_the_whole_name(row, elements)) or {spelled[1]}
    if not spans:
        return elements
    return _could_be(row, spans, logs) or _could_be({**row, "commands_digest": None}, spans, logs)


def _doubt_the_opens(
    opens_by_element: dict,
    nameless: list,
    owners: Callable[[dict], Set],
    reused: set,
    coverage: dict,
) -> None:
    """UX-3088, UX-3430: an element that may own a sandbox no name was found for has reads that stand under none.
    A sandbox with no `--dir` ran an integration or a script: what it opened, when it is whole, stands under `unknown`."""
    loose = opens_by_element.get("unknown")
    seen = coverage.get("unknown") or {"processes": 0, "opens_covered": 0}
    whole = seen["opens_covered"] == seen["processes"]
    whole = whole and not (loose and (loose["dropped"] or loose["cut"] or loose["unended"]))
    mine: dict = {}
    for row in nameless:
        for element in owners(row) & opens_by_element.keys():
            if row.get("dir_tag") is None and whole and _shim_pid(row) not in reused:
                opens_by_element[element]["beside"] = loose["paths"] if loose else set()
            else:
                mine.setdefault(element, []).append(row)
    for element, rows in mine.items():
        opens_by_element[element]["nameless"] = _why_nameless(rows, reused)


def _doubt_the_silent(opens_by_element: dict, silent: Iterable[tuple], owners: Callable[[dict], Set]) -> None:
    """UX-3580: `silent`, `(row, element)` of each sandbox that left no record; the element is None where nothing names it."""
    for row, named in silent:
        for element in (owners(row) if named is None else {named}) & opens_by_element.keys():
            opens_by_element[element].setdefault("nameless", "of this capture left no record of what it ran")


def _left_out_for_a_nameless(left_out: set, nameless: list, reused: set) -> list[dict]:
    """UX-3088: `uncovered_elements` rows for `left_out`, the built elements no opened path stands under, when `nameless`,
    the sandboxes that nothing names, may have been theirs."""
    if not nameless:
        return []
    count, why = plural(len(nameless), "sandbox", "sandboxes"), _why_nameless(nameless, reused)
    reason = f"no opened path is on record under this name, and {count} {why}: it may have been this element's"
    return [{"element": element, "reason": reason} for element in sorted(left_out)]


def _without_the_shared(resolved: Optional[dict], shared: dict) -> Optional[dict]:
    """`resolved` less each shim pid several sandboxes had, unless its rows all name one element: the last row's
    would relabel every process of the others (UX-1973), and their own tag is at worst the build root's."""
    return resolved and {
        **{k: el for k, el in resolved.items() if k not in shared},
        **{k: el for k, el in shared.items() if el},
    }


def resolve_junction_names(
    invocations: list[dict], element_projects: Optional[dict[str, str]], correlated: Optional[dict[str, str]] = None
) -> tuple[Optional[dict[str, str]], Optional[dict]]:
    """UX-1320: `({invocation_id: Plane 1 name}, summary)` from each sandbox's
    recorded `project` and `dir_tag`. A sandbox recorded without a project (a
    log older than this, or a `build-root` override) is left to `correlated`
    (UX-56); in an ambiguous project `correlated`'s own answer wins when it
    names the same element, else the qualified key stands. `(correlated, None)`
    when no project map was read."""
    if not element_projects or not invocations:
        return correlated, None
    names, ambiguous = junction_name_map(element_projects)
    resolved = dict(correlated or {})
    relabelled = 0
    for invocation in invocations:
        key, project, element = (
            str(invocation.get("invocation_id")),
            invocation.get("project"),
            invocation.get("dir_tag"),
        )
        name = names.get((project, element)) if project and element else None
        if name is None:
            continue
        if project in ambiguous and resolved.get(key, "").rsplit(":", 1)[-1] == element:
            continue
        resolved[key] = name
        relabelled += name != element
    summary = {
        "projects": len(set(element_projects.values())),
        "relabelled_sandboxes": relabelled,
        "ambiguous_projects": ambiguous,
    }
    return resolved, summary


def _public_auth_raw(public_raw: str) -> Optional[str]:
    """UX-1310: `%{public}`'s `bga: jobserver-auth:` as written, in the four or not;
    `None` for no `bga:` key or a non-mapping `bga:` block."""
    bga_block = _parse_yaml_mapping(public_raw).get("bga")
    if not isinstance(bga_block, dict) or "jobserver-auth" not in bga_block:
        return None
    style = bga_block.get("jobserver-auth")
    if style is False:  # YAML 1.1: unquoted "off" loads as a bool
        style = "off"
    return str(style)


def _public_auth_style(public_raw: str) -> Optional[str]:
    """UX-882: `%{public}`'s own `bga: jobserver-auth:` sub-domain -
    `yaml.safe_load` via `_parse_yaml_mapping`, so a malformed or absent
    block degrades to `{}` rather than raising. `None` for no `bga:`
    key, a non-mapping `bga:` block, or a value outside the four
    override styles `resolve_auth_override` already accepts."""
    style = _public_auth_raw(public_raw)
    return style if style in _AUTH_OVERRIDE_STYLES else None


def read_element_auth_map_for_jobserver(project_dir: str, cmd: list[str]) -> dict:
    """UX-882: a *separate* `bst show --format '%{name}<US>%{public}<RS>'`
    call (the RS/US-delimited scheme `bst_show_to_graph.py` already
    uses) - never appended to `read_element_kinds_for_jobserver`'s
    `%{name} %{kind}` line read, whose `line.split()` parse breaks on
    `%{public}`'s multi-line YAML. Returns `{element: style}` for every
    element whose `public: bga: jobserver-auth:` names one of the four
    override styles; `{}` on any failure (no subcommand, timeout,
    non-zero exit, unparseable output) - the build must not depend on
    this succeeding, so this never raises.
    """
    global_opts, has_subcommand = _bst_global_options(cmd)
    if not has_subcommand:
        return {}
    target = _cmd_target(cmd)
    fmt = FIELD_SEP.join(["%{name}", "%{public}"]) + RECORD_SEP
    argv = [cmd[0], *global_opts, "show", "--format", fmt]
    if target is not None:
        argv.append(target)
    try:
        proc = subprocess.run(
            argv,
            cwd=project_dir,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {}
    if proc.returncode != 0:
        return {}
    auth_map = {}
    for record in proc.stdout.split(RECORD_SEP):
        if not record.strip():
            continue
        parts = record.split(FIELD_SEP, 1)
        if len(parts) != 2:
            continue
        name, public_raw = parts
        name = name.strip()
        style = _public_auth_style(public_raw)
        if name and style is not None:
            auth_map[name] = style
    return auth_map


def _parse_dep_list(raw: str) -> list[str]:
    """UX-1005 track C: `%{build-deps}`/`%{runtime-deps}`'s own
    rendering - `"[]"` for none, else one `"- name"` line per dependency
    (`bst_show_to_graph._parse_dep_list`'s same shape, duplicated here
    rather than imported: this module never imports another `tools/`
    script, only `.jobserver`)."""
    raw = raw.strip()
    if not raw or raw == "[]":
        return []
    return [line.strip()[2:].strip() for line in raw.splitlines() if line.strip().startswith("- ")]


def _with_short_names(auth_map: dict, names: list) -> dict:
    """UX-1311: `auth_map` plus each owned short spelling, the name the shim reads from `--dir`."""
    owners, _, _ = _claim_short_names(names)
    for short, owner in owners.items():
        if owner in auth_map:
            auth_map.setdefault(short, auth_map[owner])
    return auth_map


def _work_dir_key(variables: dict) -> Optional[str]:
    """UX-2187: the key an element's sandbox `--dir` normalizes to - its `cwd` (a script element), else
    `build-root` under `command-subdir`; `None` when there is none or it normalizes to empty."""
    if "cwd" in variables:
        cwd = variables["cwd"]
        return (build_root_key(cwd) if isinstance(cwd, str) else "") or None
    root, subdir = variables.get("build-root"), variables.get("command-subdir")
    if not isinstance(root, str):
        return None
    return build_root_key(f"{root}/{subdir}" if isinstance(subdir, str) else root) or None


def _show_variables(vars_raw: str) -> dict:
    """`%{vars}` parsed as YAML; `{}` when unparseable or PyYAML is absent (a ranking nicety, not a build need)."""
    try:
        return _parse_yaml_mapping(vars_raw)
    except RuntimeError:
        return {}


def auth_by_root(build_roots: dict, element_auth_map: Optional[dict]) -> dict:
    """UX-2187: `{work-directory key: style}` for each root whose every owner declares the same one of the four."""
    table = {}
    for root, owners in build_roots.items():
        styles = {(element_auth_map or {}).get(name) for name in owners}
        style = styles.pop() if len(styles) == 1 else None
        if style in _AUTH_OVERRIDE_STYLES:
            table[root] = style
    return table


def _parse_jobserver_show_records(stdout: str) -> tuple[str, str, dict, dict, dict]:
    """UX-1011: `read_jobserver_bst_show`'s stdout
    parse, split out to keep that function's own branching under the
    mccabe baseline - one `%{name}<US>%{kind}<US>%{vars}<US>%{public}
    <US>%{build-deps}<US>%{runtime-deps}<RS>` record per element.
    Returns `(kinds_text, vars_text, auth_map, element_deps,
    build_roots)`: `kinds_text` is the `"name kind"`-per-line
    text `_parse_element_kinds` already parses, `vars_text` the same
    concatenation of `%{vars}` blocks the old single-field `%{vars}`
    call produced, `auth_map` `_public_auth_style` resolved per
    element, `element_deps` each element's own direct dependencies
    (build+runtime, deduplicated), and UX-2187's
    `{work-directory key: [full names]}`."""
    kinds_lines = []
    build_roots: dict[str, list[str]] = {}
    vars_blocks = []
    auth_map = {}
    element_deps = {}
    for record in stdout.split(RECORD_SEP):
        if not record.strip():
            continue
        parts = record.split(FIELD_SEP, 5)
        if len(parts) != 6:
            continue
        name, kind, vars_raw, public_raw, build_deps_raw, runtime_deps_raw = parts
        name, kind = name.strip(), kind.strip()
        if name and kind:
            kinds_lines.append(f"{name} {kind}")
        vars_blocks.append(vars_raw)
        style = _public_auth_raw(public_raw)  # UX-1310: kept outside the four so the summary warns; the shim ignores it
        if name and style is not None:
            auth_map[name] = style
        if name:
            deps = list(dict.fromkeys(_parse_dep_list(build_deps_raw) + _parse_dep_list(runtime_deps_raw)))
            element_deps[name] = deps
            key = _work_dir_key(_show_variables(vars_raw))
            if key is not None and name not in build_roots.setdefault(key, []):
                build_roots[key].append(name)
    return (
        "\n".join(kinds_lines),
        "".join(vars_blocks),
        _with_short_names(auth_map, list(element_deps)),
        element_deps,
        build_roots,
    )


def read_jobserver_bst_show(
    project_dir: str, cmd: list[str], run=None
) -> tuple[Optional[int], Optional[dict], dict, dict, dict]:
    """UX-1011: one `bst show` call in place of the three separate ones
    (`read_project_max_jobs`/`read_element_kinds_for_jobserver`/
    `read_element_auth_map_for_jobserver` above) `main`'s `--jobserver`
    path used to pay for separately - each ~2s of BuildStream startup
    and project load on a Cortex-A72 (Graviton run 36123209379). One
    `%{name}<US>%{kind}<US>%{vars}<US>%{public}<RS>` call, the RS/US
    scheme `read_element_auth_map_for_jobserver` already used because
    `%{vars}`/`%{public}` are multi-line YAML; the three named readers
    stay as thin parsers over the same fields (`_parse_element_kinds`,
    `_parse_max_jobs_from_vars`, `_public_auth_style`) and are kept for
    any importer, but this is what `main` calls now.

    Returns `(project_max_jobs, element_kinds, kinds_read_diagnostic,
    element_auth_map, element_deps)` - the same
    shapes and the same failure modes the three separate calls gave:
    `kinds_read_diagnostic["reason"]` one of `no-target`/`timeout`/
    `oserror`/`exit`/`no-lines`, `element_auth_map` `{}` (never `None`)
    on any failure, `project_max_jobs` `None` on any failure or when
    `cmd` names no target. `element_deps`: `{}` on any failure too.
    """
    global_opts, has_subcommand = _bst_global_options(cmd)
    if not has_subcommand:
        return None, None, {"argv": None, "returncode": None, "stderr_tail": "", "reason": "no-target"}, {}, {}
    targets = _cmd_targets(cmd)  # UX-2187: every target, so a root a later one names is in the table
    fmt = (
        FIELD_SEP.join(["%{name}", "%{kind}", "%{vars}", "%{public}", "%{build-deps}", "%{runtime-deps}"]) + RECORD_SEP
    )
    argv = [cmd[0], *global_opts, "show", "--format", fmt, *targets]
    try:
        proc = (run or subprocess.run)(
            argv,
            cwd=project_dir,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
    except subprocess.TimeoutExpired:
        return None, None, {"argv": argv, "returncode": None, "stderr_tail": "", "reason": "timeout"}, {}, {}
    except OSError as exc:
        return (
            None,
            None,
            {"argv": argv, "returncode": None, "stderr_tail": str(exc)[-2000:], "reason": "oserror"},
            {},
            {},
        )
    if proc.returncode != 0:
        return (
            None,
            None,
            {"argv": argv, "returncode": proc.returncode, "stderr_tail": proc.stderr[-2000:], "reason": "exit"},
            {},
            {},
        )
    kinds_text, vars_text, auth_map, element_deps, build_roots = _parse_jobserver_show_records(proc.stdout)
    kinds = _parse_element_kinds(kinds_text)
    if not kinds:
        return (
            None,
            None,
            {"argv": argv, "returncode": proc.returncode, "stderr_tail": proc.stderr[-2000:], "reason": "no-lines"},
            {},
            {},
        )
    kinds.build_roots = build_roots
    project_max_jobs = _parse_max_jobs_from_vars(vars_text) if targets else None
    diagnostic = {"argv": argv, "count": len(kinds), "junctions": kinds.junctions, "collisions": kinds.collisions}
    return (project_max_jobs, kinds, diagnostic, auth_map, element_deps)


def read_jobserver_metadata_for_build(
    project_dir: str, cmd: list[str], jobserver: Optional[int]
) -> tuple[Optional[int], Optional[dict], Optional[dict], dict, dict]:
    """UX-1011: `main`'s one `read_jobserver_bst_show` before the build; `(None, None, None, {}, {})`
    with no jobserver."""
    _HEAD.clear()  # UX-2354: a capture's head starts here
    if not jobserver:
        return None, None, None, {}, {}
    began = time.monotonic()
    read = read_jobserver_bst_show(project_dir, cmd)
    _HEAD.append(("show", time.monotonic() - began, "before"))
    return read


def beside_products(beside: ShowBeside, jobserver: Optional[int]) -> tuple:
    """UX-2354: the joined show's `(build_roots, kinds, auth map, deps)`, with its warnings; `kinds_read.json` goes
    beside its products, outside the bind a sandbox has had the run of."""
    _, kinds, diagnostic, auth_map, deps = beside.read or (None, None, None, {}, {})
    lines = []
    with contextlib.suppress(OSError):  # a diagnostic, in the teardown: never the reason the books are not copied
        lines.append(_write_kinds_read(beside.directory, jobserver, kinds, diagnostic) if diagnostic else None)
    if beside.error is not None:
        lines.append(f"Warning: the show beside bst raised ({beside.error!r}); no sandbox joined the jobserver")
    if beside.mismatch:
        named = ", ".join(f"{name} {value}" for name, value in sorted(beside.mismatch.items())[:3])
        lines.append(
            f"Warning: bst's max-jobs differs from the {beside.predicted} the pool opened at ({named}"
            f"{', ...' if len(beside.mismatch) > 3 else ''}); no sandbox joined the jobserver (max_jobs_mismatch)"
        )
    for line in filter(None, lines):
        print(line, file=sys.stderr)
    return getattr(kinds, "build_roots", None) or {}, kinds, auth_map, deps


def show_beside_for(project_dir: str, cmd, jobserver: Optional[int], plan: Optional[str]) -> Optional[ShowBeside]:
    """UX-2354: the show beside bst when nothing bst reads can move max-jobs past the prediction, else `None`;
    a plan and the patch read the show before the pool opens."""
    _HEAD.clear()  # a capture's head starts here
    if not jobserver or plan or isinstance(cmd, Launched):
        return None
    predicted = None if serial_reason(project_dir, cmd, _cmd_targets(cmd)) else predict_max_jobs(project_dir, cmd)
    logs = casd_log_dir(project_dir, cmd) if predicted else None
    if predicted is None or logs is None or not ready_casd_logs(logs):
        return None  # two bsts starting casd on one cold cache race in bst's makedirs (casdprocessmanager.py 316)
    read = functools.partial(read_jobserver_bst_show, project_dir, cmd)
    return ShowBeside(
        project_dir, predicted, read, lambda shown, directory: _show_env((directory,) * 2, shown[1], shown[3])
    )


def _declared_jobserver_env(project_dir: str) -> Optional[str]:
    """UX-1304: `project.conf`'s `bga-jobserver-env` re-serialized `NAME=PREFIX,...`
    for the shim; `None` when absent or malformed."""
    from .bst_extract_run import _read_bga_jobserver_env

    try:
        entries = _read_bga_jobserver_env(project_dir)
    except RuntimeError:
        return None
    return ",".join(f"{e['name']}={e['prefix']}" for e in entries) or None


def _show_env(directories: tuple, element_kinds: Optional[dict], element_auth_map: Optional[dict]) -> dict:
    """The kind table, then the by-root table (roots set only it, even empty) or the flat map; `None` unsets."""
    shared, private = directories
    env: dict[str, Optional[str]] = dict.fromkeys(("BST_TRACE_ELEMENT_KINDS", "BST_TRACE_ELEMENT_AUTH_MAP"))
    env["BST_TRACE_ELEMENT_AUTH_BY_ROOT"] = None
    roots = getattr(element_kinds, "build_roots", None)
    by_root = auth_by_root(roots, element_auth_map) if roots else None
    for name, directory, table in (
        ("BST_TRACE_ELEMENT_KINDS", shared, element_kinds or None),
        ("BST_TRACE_ELEMENT_AUTH_BY_ROOT", private, by_root),
        ("BST_TRACE_ELEMENT_AUTH_MAP", shared, None if roots else element_auth_map or None),
    ):
        if table is not None:
            path = env[name] = os.path.join(directory, f"{name.removeprefix('BST_TRACE_').lower()}.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(table, handle)
    return env


def _write_kinds_read(
    bind_dir: str, jobserver: Optional[int], element_kinds: Optional[dict], diagnostic: dict
) -> Optional[str]:
    """UX-870: `kinds_read.json` beside `element_kinds.json`, and the
    warning to print (or `None`) - split out of `run_traced_build` so
    the write+warn pairing is testable without a real sandbox."""
    path = os.path.join(bind_dir, "kinds_read.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(diagnostic, handle)
    return jobserver_kinds_warning(jobserver, element_kinds, diagnostic, path)


def _write_in_place(path: str, dump) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        dump(handle)


def _replace_whole(path: str, dump, before: Optional[os.stat_result]) -> None:
    if before is not None and before.st_uid == os.geteuid() and os.path.exists(path) and not os.access(path, os.W_OK):
        return _write_in_place(path, dump)  # ours and read-only on purpose: refused as the old write was
    umask = os.umask(0)
    os.umask(umask)
    mode = before.st_mode & 0o7777 if before is not None else 0o666 & ~umask
    try:
        fd, temp = tempfile.mkstemp(prefix=os.path.basename(path)[:50] + ".", suffix=".tmp", dir=os.path.dirname(path))
    except PermissionError:
        return _write_in_place(path, dump)  # a directory we may not create in; the file may still be ours to write
    refused = False
    try:
        try:
            handle = os.fdopen(fd, "w", encoding="utf-8")
        except BaseException:
            os.close(fd)
            raise
        with handle:
            if before is not None:
                with contextlib.suppress(OSError):
                    os.fchown(handle.fileno(), before.st_uid, before.st_gid)  # a root capture keeps the user's file
            os.fchmod(handle.fileno(), mode)
            dump(handle)  # whole JSON or absent: a refused write never leaves half a file
        os.replace(temp, path)
    except PermissionError:
        refused = True  # a sticky directory over another user's file
    finally:
        with contextlib.suppress(OSError):
            os.unlink(temp)  # ours alone: mkstemp's name is unique
    if refused:
        _write_in_place(path, dump)


def _dump_whole(path: str, dump, keep: bool = False) -> None:
    """`dump(handle)` under `path`, whole or not at all; `keep`: a refused write leaves the file already there."""
    try:
        before = os.stat(path)  # before `realpath`: `/dev/fd/3` over a pipe names nothing that exists
    except FileNotFoundError:
        aside = capture_folder.aside_of(path)  # UX-3752: its owner and its mode are the ones to keep
        before = os.stat(aside) if aside else None
    if before is not None and not stat.S_ISREG(before.st_mode):
        return _write_in_place(path, dump)  # a device or FIFO the user named: written, never replaced
    path = os.path.realpath(path)  # a link is written through, never replaced
    try:
        _replace_whole(path, dump, before)
    except BaseException as error:
        if not keep and not isinstance(error, PermissionError):
            _discard(path)  # a failed dump leaves no file that could pass for this run's
        if isinstance(error, OSError) and error.filename is None:
            error.filename = path  # a kernel ENOSPC names nothing
        raise


def _dump_status(path: str, row: dict) -> None:
    _dump_whole(path, lambda handle: json.dump(row, handle))


def _write_pool_status(
    stopped: PoolStopped,
    jobserver_status_path: Optional[str],
    broker_status_path: Optional[str],
    failed: Optional[list] = None,
) -> None:
    """UX-845/849: the controller and broker status files, from the pool's stop."""
    if stopped.controller_stopped is not None and jobserver_status_path is not None:
        with _book(jobserver_status_path, failed):
            _dump_status(jobserver_status_path, {"controller_stopped": stopped.controller_stopped})
    if stopped.broker is not None and broker_status_path is not None:
        with _book(broker_status_path, failed):
            _dump_status(broker_status_path, dataclasses.asdict(stopped.broker))


def _signal_ended(interrupted, returncode) -> bool:
    """UX-2654: whether a signal ended the build: bga raised out of its wait, or `bst`'s status is a signal's."""
    return bool(interrupted) if returncode is None else isinstance(returncode, int) and returncode < 0


def _logged_build(project_dir: str, cmd: list, path: str, failed: list, **how) -> Optional[int]:
    """The build under its wrapped log. A refused log is one more record lost (UX-1827): what the build ran is in the trace."""
    returncode: Optional[int] = None
    lost: Optional[LogRefused] = None
    try:
        with open_log(path, capture_owner.current()) as opened, closed_after(opened) as out_f:
            returncode = run_wrapped(project_dir, cmd, out_f, **how)
    except LogRefused as error:
        lost = error
    except OSError as error:
        if returncode is None:  # no log to open, or no build
            raise
        lost = LogRefused(error, returncode, stopped=False)
    if lost is None:
        return returncode
    owner = capture_owner.current()
    if lost.returncode is None and owner.live and not owner.began:
        raise NoBuildStarted(f"no build was started: its log was refused: {path}: {lost.strerror}") from lost
    failed.append((path, lost))
    return 1 if lost.returncode is None else lost.returncode


#: What tells a sandbox's shim of a pool, set where one is asked for; `Pool.env` holds the rest.
_POOL_ENV = (
    "BST_TRACE_JOBSERVER_AUTH",
    "BST_TRACE_JOBSERVER_AUTH_MAP",
    "BST_TRACE_JOBSERVER_DECISIONS",
    "BST_TRACE_PROJECT_MAX_JOBS",
    "BST_TRACE_ELEMENT_KINDS",
    "BST_TRACE_ELEMENT_AUTH_MAP",
    "BST_TRACE_ELEMENT_AUTH_BY_ROOT",
    "BST_TRACE_JOBSERVER_ENV",
    "BST_TRACE_WRAPPER_DIR",
    "BST_TRACE_WRAPPER_CAP",
    "BST_TRACE_JOBSERVER_GATE",
    "BST_TRACE_JSGATE",
    "BST_TRACE_LTO_CAP",
    "BST_TRACE_WRAPPER_DIR_OVERRIDE",
    "BST_TRACE_WRAPPER_MODE",
)


def _drop_pool_env(env: dict) -> None:
    for name in _POOL_ENV:
        env.pop(name, None)


def _build_without_pool(pool: Pool, cmd: list, env: dict, bind_dir: str, told: Optional[list]) -> list:
    """UX-3779: a pool the host refused costs the pool, never the build: `cmd` as the user typed it, said once."""
    why = pool.refused
    if told is not None:
        told.append(why)
    print(
        f"Warning: the job pool could not start ({type(why).__name__}: {why}). The build runs without it"
        f"{' and without the BuildStream patch' if isinstance(cmd, Launched) else ''}, and the report has no pool figures.",
        file=sys.stderr,
    )
    _drop_pool_env(env)
    for name in (*pool.env(), "BGA_BST_PATCH", "BGA_BST_PATCH_LEDGER"):
        env.pop(name, None)
    for name in ("jobserver_ledger.jsonl", "jobserver_ledger.jsonl.acquires", "jobserver_memory_gate"):
        _discard(os.path.join(bind_dir, name))  # the rows of a pool that ran no job
    return list(cmd)


@_owned
def run_traced_build(
    project_dir: str,
    cmd: list[str],
    raw_log_path: str,
    wrapped_log_path: Optional[str] = None,
    trace_opens: bool = False,
    argv_log_path: Optional[str] = None,
    invocation_log_path: Optional[str] = None,
    trace_spine=False,
    diagnostics_path: Optional[str] = None,
    no_inject: bool = False,
    recc_metrics: str = "off",
    inhibit: bool = False,
    host_samples_path: Optional[str] = None,
    cpu_samples_path: Optional[str] = None,
    jobserver: Optional[int] = None,
    jobserver_seed: Optional[int] = None,
    jobserver_auth: Optional[str] = None,
    jobserver_pool: str = "dynamic",
    jobserver_capacity: Optional[int] = None,
    jobserver_slot_bytes: Optional[int] = None,
    jobserver_farm: Optional[int] = None,
    jobserver_ledger_path: Optional[str] = None,
    jobserver_status_path: Optional[str] = None,
    jsgate_state_path: Optional[str] = None,
    project_max_jobs: Optional[int] = None,
    jobserver_decisions_path: Optional[str] = None,
    element_kinds: Optional[dict] = None,
    kinds_read_diagnostic: Optional[dict] = None,
    element_auth_map: Optional[dict] = None,
    plan_path: Optional[str] = None,
    element_deps: Optional[dict] = None,
    broker_status_path: Optional[str] = None,
    model=None,
    show_beside: Optional[ShowBeside] = None,
    lost_books: Optional[list] = None,
    pool_refused: Optional[list] = None,
    run_dir: Optional[str] = None,
    report_path: Optional[str] = None,
) -> int:
    """Run cmd (a real `bst` invocation) with the bwrap shim + LD_PRELOAD
    hook active, writing raw START/END lines to raw_log_path. Returns
    cmd's own real exit code - a trace is captured best-effort and must
    never change whether the wrapped build itself succeeds or fails.

    `wrapped_log_path` (UX-24): when given, also captures a real
    Plane-1-compatible wrapped-format log of this *same* `bst`
    invocation (`tools/bst_run_wrapped.run_wrapped`, reused directly -
    it gained an `env` param specifically for this), so one single real
    build produces both a Plane 1 log (`tools/bst_log_to_chrome_trace.py`-
    ready) and a Plane 2 native trace, correlatable via
    `tools/native_trace_to_chrome_trace.py`'s combined mode. `None` (the
    default) reproduces this function's own prior plain-`subprocess.run`
    behavior exactly, unchanged.

    `lost_books` (UX-1827), when given, takes `(target, error)` per teardown write that failed.
    `run_dir` (UX-3020): where the caller extracts this build's run; an earlier one's files there go with the books.
    `report_path` (UX-3752): the caller's report, which an earlier capture may have left there with files beside it.

    `jobserver` (UX-679): a GNU jobserver's token count (its ceiling,
    the pool's capacity), or `None` for off. When given, a FIFO is
    opened host-side (`Pool`, UX-1511), seeded with `jobserver_seed`
    tokens (UX-858: `jobserver - 1` when `None`, `open_jobserver`'s own
    default), and its path handed to the shim through
    `BST_TRACE_JOBSERVER` - the same channel `BST_TRACE_LOG` already
    uses - so every sandbox's `make` can join it via `--jobserver-auth`.
    `jobserver_auth` (UX-841): `fd` or `fifo`, the style already
    resolved by the caller and passed through `BST_TRACE_JOBSERVER_AUTH`
    for the shim to read. UX-879: a per-element override
    (`BST_TRACE_JOBSERVER_AUTH_MAP`, `bga`'s own `--jobserver-auth-override`)
    is read straight from this process's own environment and carried
    through unchanged - no decision made here, the shim resolves it.

    `jobserver_pool` (UX-845): `"dynamic"` starts a `PoolController`
    daemon thread for the `Pool`'s life;
    `"fixed"` leaves the pool at its static seed, as
    before. `jobserver_capacity` overrides the host core count the
    controller compares busy cores against. `jobserver_ledger_path`, when
    given, receives a copy of the controller's per-tick ledger.
    `jobserver_status_path`, when given, receives `{"controller_stopped":
    bool}` - whether `stop()`'s joins actually caught up with the thread
    before the `Pool` closes (UX-845's verifier). `project_max_jobs`
    (UX-842): the caller's `read_project_max_jobs`, passed through
    `BST_TRACE_PROJECT_MAX_JOBS` so the shim can tell a pin from a cap;
    `jobserver_decisions_path`, given, gets one JSON line per sandbox
    copied out of the scratch beside the FIFO. `element_kinds` (UX-843):
    the caller's `read_element_kinds_for_jobserver`, written once into
    the scratch and passed through `BST_TRACE_ELEMENT_KINDS` so the shim
    can apply the per-kind table. `kinds_read_diagnostic` (UX-870): that
    same call's second return value, written beside it as
    `kinds_read.json` and named in the printed warning. `element_auth_map`
    (UX-882): the caller's `read_element_auth_map_for_jobserver`, written
    once into the scratch and passed through `BST_TRACE_ELEMENT_AUTH_MAP`
    so the shim can fall back to a `public: bga: jobserver-auth:`
    annotation when `BST_TRACE_JOBSERVER_AUTH_MAP` (UX-879's command-line
    override) does not match the element.

    `plan_path` (UX-849): an `analyze.json`, or `None` for today's single
    shared FIFO, byte for byte. Given, one proxy FIFO per `element_kinds`
    entry is pre-created under `proxies/` beside the global FIFO, and a
    `Broker` thread redistributes the global pool into them by ascending
    slack - the shim binds a sandbox its own proxy when one exists.
    """
    if model is not None:
        jobserver_capacity = jobserver_capacity or model.cores  # UX-2273: the meter's N is the pool's width
    # UX-161: before the build, because after it the same fact is only
    # one of three guesses about a zero-invocation capture.
    stale_casd = detect_stale_casd()
    warning = format_stale_casd_warning(stale_casd)
    if warning:
        print(warning, file=sys.stderr)

    # `UX-405`: **before the scratch is chosen.** Everything this
    # function hands to another process is derived from `project_dir` -
    # the scratch root, the shim directory that goes on `PATH`, and
    # `BST_TRACE_BIND_SRC`. A relative `PATH` entry resolves against
    # each process's *own* working directory, and `buildbox-casd`
    # chdirs away, so with a relative `--project` nothing found the
    # shim: the documented invocation from a repo root traced 0 of 87
    # processes and exited 0.
    #
    # This is `UX-155`'s lesson one variable over. That item normalised
    # `TMPDIR` for exactly the same reason - a relative path handed to a
    # daemon that has moved - and the docstring above it records the
    # user who was told to set a relative one and got `mkdtemp` errors
    # out of C++ that Python had silently tolerated.
    project_dir = os.path.abspath(project_dir)

    # UX-155: before anything here spawns a process. Correcting only the
    # build's own `env` left every other `bst` bga shells out to - the
    # census, the fingerprint probe, and `extract_run`'s `bst show` - on
    # the broken value.
    normalize_tmpdir()

    if wrapped_log_path is not None and not is_bst_command(cmd):
        refuse_no_file(wrapped_log_path)  # UX-3022: a script's log is made anew, so nothing else may stand there

    owner = capture_owner.current()
    returncode: Any = None  # bound by the build's wait alone
    traces: list = []  # what a sandbox writes in the scratch, once that is there

    def begun() -> bool:
        """Whether a build ran: `bst` was started, or a sandbox left its trace, as one of a `bst` that no shim saw does.
        Without an owner (another thread's call) nobody can say, and it is taken to have."""
        return owner.began or returncode is not None or not owner.live or any(map(os.path.lexists, traces))

    refused: list[Optional[str]] = [None]
    user_cut = [False]  # the user stopped the raw log's copy: nothing of it is analyzed
    ended = False  # a script ran to its end and no shim of ours saw a build: one it ran by its path may have been
    torn, fault = False, None  # torn: the teardown began, so the books were copied; fault: its first refused write
    with (
        _a_cut_after_the_books_is_an_interrupt(lambda: (torn, fault, refused[0])),
        _Husks(lambda: torn or begun()) as husks,  # its exit comes once the scratch and its traces are gone
        capture_scratch(project_dir, "trace-") as tmp,
    ):
        husks.check(raw_log_path)

        def kept_log() -> Optional[str]:
            return None if user_cut[0] else _KEPT_SCRATCH.get(os.path.abspath(tmp))

        # `UX-405`: absolute, and stated rather than inherited. `tmp` is
        # already absolute because `project_dir` is, and these two are
        # the values that leave this process - one on `PATH`, one in
        # `BST_TRACE_BIND_SRC` - so they are the pair a guard can check
        # without a build.
        shim_dir = os.path.abspath(os.path.join(tmp, "shim"))
        bind_dir = os.path.abspath(os.path.join(tmp, "bind"))
        os.makedirs(shim_dir)
        os.makedirs(bind_dir)

        prebuilt_hook = native_prebuilt.find("hook.so")
        print(
            f"Using the wheel's prebuilt trace hook ({prebuilt_hook})..."
            if prebuilt_hook
            else "Compiling the trace hook...",
            file=sys.stderr,
        )
        staged_hook = compile_hook(bind_dir)  # writes bind_dir/hook.so directly - no extra copy step
        hook_glibc = native_prebuilt.needs_glibc(staged_hook) if staged_hook and os.path.isfile(staged_hook) else None
        if hook_glibc:  # UX-2225: the sandbox's libc loads it, so say the floor before the first sandbox fails on it
            print(
                f"The compiled hook needs glibc >= {hook_glibc} inside the build's sandbox; an older runtime fails "
                f"every sandbox with `GLIBC_{hook_glibc}' not found - set CC to a compiler whose sysroot is no newer",
                file=sys.stderr,
            )
        # UX-106: opt-in until `UX-108` measures the overhead. The hook
        # stays either way - it is the only source of opened paths and of
        # child-rusage enrichment, so the spine complements it rather
        # than replacing it.
        # UX-113: `False` / `True` / `"auto"`. Kept as the same parameter
        # rather than a second flag, because they are three values of one
        # question and a capture may only answer it once.
        spine_policy = "auto" if trace_spine == "auto" else bool(trace_spine)
        if spine_policy:
            compile_spine(bind_dir)
        real_bwrap = install_bwrap_shim(shim_dir)
        # UX-147: after the shim exists, before `bst` runs. (Placed before
        # `install_bwrap_shim` on the first attempt, which probed a file
        # that was not there yet and reported ENOENT as a noexec mount -
        # the error text now tells the two apart rather than assuming.)
        probe_bwrap_shim(os.path.join(shim_dir, "bwrap"))

        env = absolute_tmpdir_env(dict(os.environ))
        env["PATH"] = shim_dir + os.pathsep + env.get("PATH", "")
        env["BST_TRACE_REAL_BWRAP"] = real_bwrap
        env["BST_TRACE_BIND_SRC"] = bind_dir
        env["BST_TRACE_BIND_DST"] = "/tmp/.bst-native-trace"
        neutral = prebuilt_hook is not None  # UX-2018: only a neutral stamp is ever found
        env["BST_TRACE_PRELOAD_SO"] = native_prebuilt.preload("/tmp/.bst-native-trace/hook.so", neutral)
        if model is not None and model.no_hook:  # UX-2273: the hook leaves, the gate and libdl stay
            env["BST_TRACE_PRELOAD_SO"] = " " + env["BST_TRACE_PRELOAD_SO"].partition(" ")[2]
        env["BST_TRACE_LOG_DST"] = "/tmp/.bst-native-trace/trace.log"
        if spine_policy:
            # The path *inside* the sandbox, where the bind lands - the
            # shim prepends this to the sandboxed command.
            env["BST_TRACE_SPINE"] = "/tmp/.bst-native-trace/spine"
            env.pop("BST_TRACE_SPINE_POLICY", None)
            env.pop("BST_TRACE_SPINE_CENSUS", None)
            if spine_policy == "auto":
                # UX-113: the census already knows, per element and
                # before the build starts, where the hook is blind.
                # Written on the host side, beside the shim's other
                # state, and read per sandbox by the shim.
                # UX-159: on a big project this walk plus the declared-deps
                # resolution takes real time, and it used to be silent -
                # so the user could not tell "working" from "hung"
                # between `Capturing into ...` and BuildStream's first
                # line. The rule this follows: any bga-owned step that
                # can plausibly take >5s announces itself.
                print(
                    f"Assessing {len(discover_element_names(project_dir))} element(s) for static binaries...",
                    file=sys.stderr,
                )
                verdicts = census_spine_verdicts(project_dir)
                census_path = os.path.join(shim_dir, "spine-census.json")
                with open(census_path, "w", encoding="utf-8") as handle:
                    json.dump(verdicts, handle, sort_keys=True)
                env["BST_TRACE_SPINE_POLICY"] = "auto"
                env["BST_TRACE_SPINE_CENSUS"] = census_path
                # UX-160 item 3: `auto` silently becoming `on` is the
                # expensive outcome, and it used to produce no output at
                # all. One line, before the build, so the price is at
                # least visible when it is being paid.
                print(
                    format_census_coverage(
                        project_dir, verdicts, getattr(census_spine_verdicts, "last_unassessable", None)
                    ),
                    file=sys.stderr,
                )
        else:
            env.pop("BST_TRACE_SPINE", None)
            env.pop("BST_TRACE_SPINE_POLICY", None)
            env.pop("BST_TRACE_SPINE_CENSUS", None)
        # UX-46: opt-in, and propagated into the sandbox by the shim.
        if trace_opens:
            env["BST_TRACE_OPENS"] = "1"
        else:
            env.pop("BST_TRACE_OPENS", None)
        # UX-58: the shim writes into the same temporary directory it
        # already owns, on the *host* side - it runs outside the sandbox,
        # so no bind path is involved.
        # UX-56: always on when tracing - one line per sandbox, so a
        # 126-element project writes 126 lines, and without it a capture
        # whose element names collapsed cannot be corrected at all.
        captured_invocations = os.path.join(bind_dir, "invocations.jsonl")
        env["BST_TRACE_INVOCATION_LOG"] = captured_invocations
        captured_argv = os.path.join(bind_dir, "bwrap-argv.jsonl")
        traces += [os.path.join(bind_dir, "trace.log"), captured_invocations]
        if argv_log_path is not None:
            env["BST_TRACE_ARGV_LOG"] = captured_argv
        else:
            env.pop("BST_TRACE_ARGV_LOG", None)

        # UX-146: what the shim received and what it exec'd, per
        # invocation. Written on the host side into the same temporary
        # directory the shim already owns, and copied out afterwards, so
        # a build that dies mid-way still leaves the record.
        captured_diagnostics = os.path.join(bind_dir, "capture-diagnostics.jsonl")
        if diagnostics_path is not None:
            env["BST_TRACE_DIAGNOSTICS"] = captured_diagnostics
            # UX-151: once per capture, as the record's first line - what
            # the argvs below should be parsed *against*.
            with open(captured_diagnostics, "w", encoding="utf-8") as handle:
                fingerprint = capture_fingerprint()
                # UX-161: pid and age, so "was a daemon already running?"
                # is answerable from the record the user sends on rather
                # than from memory of what they typed that afternoon.
                fingerprint["stale_casd"] = stale_casd
                handle.write(json.dumps(fingerprint, sort_keys=True) + "\n")
        else:
            env.pop("BST_TRACE_DIAGNOSTICS", None)
        if no_inject:
            env["BST_TRACE_NO_INJECT"] = "1"
        else:
            env.pop("BST_TRACE_NO_INJECT", None)
        recc_metrics_dir = os.path.join(tmp, "recc")
        recc_cost.set_redirect(env, recc_metrics, recc_metrics_dir)  # UX-1808

        # UX-1511: the pool - vault, workers, proxies and their fds - is `Pool`'s from open to last close.
        jobserver_fifo: Optional[str] = None
        pool_spec: Optional[PoolSpec] = None
        captured_jobserver_ledger = os.path.join(bind_dir, "jobserver_ledger.jsonl")
        build_roots = getattr(element_kinds, "build_roots", None) or {}  # UX-2187: `{}` when the show gave none
        # UX-842: one JSON line per sandbox - `{element, max_jobs,
        # decision}` - written by the shim beside the FIFO, so it shares
        # the FIFO's own lifecycle (only exists under `--jobserver`).
        captured_decisions = os.path.join(bind_dir, "jobserver_decisions.jsonl")
        if jobserver:
            env["BST_TRACE_JOBSERVER_AUTH"] = jobserver_auth or "fd"
            # UX-879: `bga`'s own `--jobserver-auth-override` already
            # resolved to this one var in `bga/cli.py`'s process env - no
            # decision here, just carried into the sandbox the same way
            # BST_TRACE_JOBSERVER_AUTH above is; the shim resolves it
            # against the element name.
            auth_map = os.environ.get("BST_TRACE_JOBSERVER_AUTH_MAP")
            if auth_map:
                env["BST_TRACE_JOBSERVER_AUTH_MAP"] = auth_map
            else:
                env.pop("BST_TRACE_JOBSERVER_AUTH_MAP", None)
            # UX-880: `--lto-cap`'s own translation (`bga/cli.py`) or a
            # by-hand env var, carried the same way - the GCC-driver
            # shim falls back to `nproc` on its own when this is unset.
            lto_cap = model.env["BST_TRACE_LTO_CAP"] if model is not None else os.environ.get("BST_TRACE_LTO_CAP")
            if lto_cap:
                env["BST_TRACE_LTO_CAP"] = lto_cap
            else:
                env.pop("BST_TRACE_LTO_CAP", None)
            # UX-846: a wrapper directory per capture - static content,
            # bound straight from the tree rather than staged, and
            # capped at this pool's own ceiling (its widest possible
            # ask, whatever the dynamic pool does to it afterwards).
            compile_token(bind_dir)  # UX-1512: the wrappers exec it from the bind, as `BGA_TOKEN`
            jsgate = env.pop("BST_TRACE_JSGATE", None)  # UX-1856: the tracer's own switch; bst never sees it
            if jsgate not in (None, "off"):
                raise TraceError(f"BST_TRACE_JSGATE={jsgate!r}: unset builds the gate, `off` skips it")
            if jsgate is None:
                compile_jsgate(bind_dir)
            env["BST_TRACE_WRAPPER_DIR"] = JOBSERVER_WRAPPERS_DIR
            env["BST_TRACE_WRAPPER_CAP"] = str(jobserver)
            # UX-1543: a controller writes the gate; with none (`fixed`) no gate is named and a relay borrows on idle alone.
            if jobserver_pool == "dynamic":
                env["BST_TRACE_JOBSERVER_GATE"] = os.path.join(bind_dir, "jobserver_memory_gate")
            else:
                env.pop("BST_TRACE_JOBSERVER_GATE", None)
            # UX-881: an operator's own wrapper directory (and augment/
            # replace mode), carried the same way as the auth map and
            # the LTO cap above - `bwrap_shim.py` resolves what it means.
            wrapper_dir_override = os.environ.get("BST_TRACE_WRAPPER_DIR_OVERRIDE")
            if wrapper_dir_override:
                env["BST_TRACE_WRAPPER_DIR_OVERRIDE"] = wrapper_dir_override
            else:
                env.pop("BST_TRACE_WRAPPER_DIR_OVERRIDE", None)
            wrapper_mode = os.environ.get("BST_TRACE_WRAPPER_MODE")
            if wrapper_mode:
                env["BST_TRACE_WRAPPER_MODE"] = wrapper_mode
            else:
                env.pop("BST_TRACE_WRAPPER_MODE", None)
            env["BST_TRACE_JOBSERVER_DECISIONS"] = captured_decisions
            if project_max_jobs is not None:
                env["BST_TRACE_PROJECT_MAX_JOBS"] = str(project_max_jobs)
            else:
                env.pop("BST_TRACE_PROJECT_MAX_JOBS", None)
            # UX-843/UX-882/UX-2187: the shim's kind and annotation tables, written once rather than a show per sandbox.
            for name, value in _show_env((bind_dir, tmp), element_kinds, element_auth_map).items():
                if value is None:
                    env.pop(name, None)
                else:
                    env[name] = value
            # UX-1304: `bga-jobserver-env`, for a kind outside the table; a malformed one is extraction's error.
            declared_env = _declared_jobserver_env(project_dir)
            if declared_env:
                env["BST_TRACE_JOBSERVER_ENV"] = declared_env
            else:
                env.pop("BST_TRACE_JOBSERVER_ENV", None)
            # UX-870: always written beside `element_kinds.json` when the
            # read ran at all - argv+count on success, argv+exit/stderr/
            # reason on failure - so a silent `unknown_kind` capture has
            # a file naming why, not just a one-line warning.
            if kinds_read_diagnostic is not None:
                kinds_warning = _write_kinds_read(bind_dir, jobserver, element_kinds, kinds_read_diagnostic)
                if kinds_warning:
                    print(kinds_warning, file=sys.stderr)
            slack_plan = read_plan_slack(plan_path) if plan_path else None  # `{}` when unreadable: still a broker
            proxied = False
            if element_kinds and slack_plan is not None:
                _fit_proxy_fds(len(element_kinds))
                proxied = True
            # UX-845: the pool moves with the machine (`dynamic`); UX-849: a broker per plan.
            pool_spec = PoolSpec(
                jobserver,
                bind_dir,
                seed=jobserver_seed,
                dynamic=jobserver_pool == "dynamic",
                capacity=pool_capacity(jobserver_capacity),
                ledger_path=captured_jobserver_ledger,
                controller_paths={
                    "seed": jobserver_seed,
                    "slot_bytes": jobserver_slot_bytes,  # UX-2667
                    "cpu_budget": None if jobserver_capacity else cpu_budget,  # UX-1936/1937: re-read on a move
                    **(model.psi_paths if model else {}),  # UX-2273: the meter's pressure and memory files
                    "gate": os.path.join(bind_dir, "jobserver_memory_gate"),  # UX-1543: what an adaptive relay reads
                    "gate_rss": {
                        "trace_log": os.path.join(bind_dir, "trace.log"),
                        "decisions": captured_decisions,
                        "peak_rss": read_plan_peak_rss(plan_path) if plan_path else {},
                    },
                    # UX-1134: no plan, so measured RSS gates the pool's adds.
                    **(
                        {}
                        if plan_path
                        else {"trace_log": os.path.join(bind_dir, "trace.log"), "decisions": captured_decisions}
                    ),
                },
                patched=isinstance(cmd, Launched),  # UX-2221: the withdraw-ticket FIFO
                farm=jobserver_farm,  # UX-3182
                elements=element_kinds if proxied else None,
                plan=slack_plan,
                broker_scratch={
                    "decisions": captured_decisions,
                    "peak_rss": (read_plan_peak_rss(plan_path) if plan_path else {}),
                    # UX-854: the live host-side log the hook still writes; `raw_log_path` is copied after the build.
                    "raw_log_path": os.path.join(bind_dir, "trace.log"),
                },
            )
        else:
            _drop_pool_env(env)

        interrupted = False
        failed = [] if lost_books is None else lost_books  # UX-1827: each teardown write that failed, in order

        def copy_out(interrupts):
            """Move everything the shim wrote out of the scratch.

            UX-157: this is in a `finally` because the scratch is deleted
            on the way out of `capture_scratch`, and until UX-157 an
            interrupt skipped straight past these copies to that
            deletion. On a three-hour build that threw away three hours
            of trace that were already on disk - and interruption is the
            *common* way a long build ends, far more so than the
            mid-build failure the original comment had in mind.
            """
            nonlocal interrupted
            captured_log = os.path.join(bind_dir, "trace.log")
            published, signals = False, progress.raw_log_signals()
            with _lost_when_refused(raw_log_path, failed):
                say_the_refused(captured_log, bind_dir, captured_invocations)
            try:
                # UX-1590: the one span a second interrupt may cut; the rest runs held
                refused[0] = interrupts.cut(publish_raw_log, captured_log, raw_log_path, scratch=tmp)
                published = True
            except PublishInterrupted as stop:
                refused[0], interrupted, user_cut[0] = stop.reason, True, True
            except KeyboardInterrupt:  # UX-1590: cut at the step's edge, outside the publish's own handler
                interrupted = True
                # a log signalled ready has a reader: rewriting it would truncate what the gzip is reading
                again = not published and progress.raw_log_signals() == signals
                refused[0] = publish_raw_log(captured_log, raw_log_path, scratch=tmp) if again else refused[0]
            if argv_log_path is not None:
                with _book(argv_log_path, failed):
                    _copied_or_gone(captured_argv, argv_log_path)
            if diagnostics_path is not None:
                # Created empty when the shim never ran, deliberately:
                # zero invocations is this file's most important reading,
                # and an absent file reads as "the flag did not work".
                with _book(diagnostics_path, failed):
                    if not (
                        os.path.exists(captured_diagnostics) and _copy_regular(captured_diagnostics, diagnostics_path)
                    ):
                        open(diagnostics_path, "w").close()
                # UX-148: the per-invocation stderr the shim tee'd. It is
                # written beside the record *inside the scratch*, which
                # `capture_scratch` deletes - so without this the files
                # exist for the length of the build and are gone by the
                # time anyone reads the summary that points at them.
                captured_stderr = captured_diagnostics + ".stderr"
                if os.path.isdir(captured_stderr):
                    target = diagnostics_path + ".stderr"  # a link is copied as a link, never followed
                    with _book(target, failed):
                        shutil.copytree(
                            captured_stderr, target, symlinks=True, copy_function=_copy_regular, dirs_exist_ok=True
                        )
                        _mark_modelled(target, model)
            if invocation_log_path is not None:
                with _book(invocation_log_path, failed):
                    _copy_invocation_log(recc_metrics_dir, captured_invocations, invocation_log_path)
            if jobserver_ledger_path is not None:
                with _book(jobserver_ledger_path, failed):
                    _copied_or_gone(captured_jobserver_ledger, jobserver_ledger_path)
            with _book(jsgate_state_path or "", failed):
                _copy_gate_state(os.path.join(bind_dir, "jsgate_state"), jsgate_state_path)
            if jobserver_decisions_path is not None and os.path.exists(captured_decisions):
                # UX-2187: each row re-keyed on the way out, never the live file.
                with _book(jobserver_decisions_path, failed):
                    write_decisions_with_sandbox_make(
                        captured_decisions, jobserver_decisions_path, build_roots, element_kinds
                    )

        # `UX-378`: the host's own memory, sampled while the build runs.
        # Around the build and nothing else - the census and the shim
        # probe before it are bga's own work, and a series that included
        # them would describe this tool rather than the build.
        sampler = HostSampler(host_samples_path) if host_samples_path else contextlib.nullcontext()
        # `UX-893`/`UX-1314`: the per-element half, on the same tick, rooted at the shim's decision rows' host pids.
        cpus = (
            ElementCpuSampler(cpu_samples_path, captured_decisions, invocations_path=captured_invocations)
            if cpu_samples_path
            else contextlib.nullcontext()
        )
        if isinstance(sampler, _Samples) and isinstance(cpus, _Samples):
            cpus.waits = sampler.waits
        daemons = sandbox_daemons.Watch(cpus, show_beside)  # UX-2440: casd and fuse, outside every element
        sensors = contextlib.ExitStack()  # UX-2273: bound before the Pool opens, released after it closes
        owner.mode = capture_owner.HELD  # UX-1931: from here to the caller, only the named spans raise
        direct = is_bst_command(cmd)
        if wrapped_log_path is not None and direct and not _special(wrapped_log_path):
            husks.check(wrapped_log_path)  # refused before any wait
        books = [argv_log_path, jobserver_ledger_path, jobserver_status_path, broker_status_path]
        books += _books_beside(invocation_log_path, diagnostics_path)
        in_place = [wrapped_log_path if direct else None, host_samples_path, cpu_samples_path]
        earlier = _earlier_files(
            [*books, wrapped_log_path if direct else None],
            [
                *_run_files(run_dir),
                *filter(None, [None if direct else wrapped_log_path]),
            ],  # a script's log is made anew
            raw_log_path,
            report_path,
            in_place,
        )
        try:
            sensors.enter_context(_model_sensors(model, bind_dir))
            with Pool(pool_spec, optional=model is None) as pool:  # a lab run with no pool answers nothing
                if pool.refused is not None:
                    cmd, show_beside = _build_without_pool(pool, cmd, env, bind_dir, pool_refused), None
                env.pop("BGA_BST_PATCH_TICKETS", None)  # UX-2221: the pool's own, or none
                for name in ("BST_TRACE_ADMISSION_POOL", "BST_TRACE_ADMISSION_BROKER_DIR"):
                    env.pop(name, None)  # UX-2611: no process reads them now; an inherited one stops here
                for name, value in pool.env().items():
                    if value is None:
                        env.pop(name, None)
                    else:
                        env[name] = value
                jobserver_fifo = pool.env()["BST_TRACE_JOBSERVER"]
                # UX-2212: what bst_patch.py reads in bst's own interpreter, never inherited
                env.pop("BGA_BST_PATCH", None)
                env.pop("BGA_BST_PATCH_LEDGER", None)
                if isinstance(cmd, Launched):
                    env["BGA_BST_PATCH"] = "jobserver"
                    env["BGA_BST_PATCH_LEDGER"] = captured_jobserver_ledger
                    try:
                        keeper_r, keeper_w = os.pipe()  # UX-2220: the latch exists before bst does
                    except OSError as error:
                        if model is not None or not host_refused(error):
                            raise
                        pool.refuse(error)
                        cmd, jobserver_fifo = _build_without_pool(pool, cmd, env, bind_dir, pool_refused), None
                    else:
                        pool.hold_scheduler(keeper_r)
                        cmd.keeper = (keeper_argv, keeper_w)
                try:
                    if show_beside is not None:  # UX-2354: its latch is in bst's env before any sandbox can run
                        began = time.monotonic()
                        try:
                            env.update(show_beside.start(tmp))
                        except (OSError, RuntimeError, MemoryError) as error:  # every sandbox would wait for its latch
                            if model is not None or not host_refused(error):
                                raise
                            pool.refuse(error)
                            cmd, jobserver_fifo = _build_without_pool(pool, cmd, env, bind_dir, pool_refused), None
                            show_beside = None
                        _HEAD.append(("show", time.monotonic() - began, "beside"))
                    # a wrapper's own shim holds the locks for the build it records; their wait is neither sampled nor timed
                    locks = sleep_held_off(inhibit and direct, owner)
                    own = _claimed(owner, raw_log_path, books, earlier)
                    net = cache_watch.Watch(project_dir, cmd, env, recc_metrics_dir, _NET_SKIP_PREFIXES)  # UX-3273
                    with head_printed(), locks as lines, own, sampler, cpus, daemons, net, progress.timed_build():
                        if not direct:
                            # UX-1322: a wrapper; its `bst` shim writes the log of the `bst build` it runs.
                            log = wrapped_log_path or os.path.join(tmp, "wrapped.log")
                            try:
                                returncode = run_wrapper_command(
                                    project_dir,
                                    cmd,
                                    log,
                                    env=env,
                                    shim_root=tmp,
                                    inhibit=inhibit,
                                )
                            except NoBstBuild as none:
                                ended = not isinstance(none, (ShimWillNotRun, LogIsNoFile))
                                raise
                            except LogRefused as error:  # UX-2682: the wrapper may have made a success of it
                                failed.append((log, error))
                                if not begun():
                                    ended = True  # UX-3021: the samples and the diagnostics of its run are kept
                                    raise NoBuildStarted(
                                        "the script ran to its end, its build log was refused and bga saw no build "
                                        f"start, so there is no report: {error.strerror}"
                                    ) from error
                                returncode = error.returncode
                        elif wrapped_log_path is not None:
                            returncode = _logged_build(project_dir, cmd, wrapped_log_path, failed, env=env, said=lines)
                        else:
                            # UX-157: same own-group treatment as the wrapped
                            # path, so an interrupt here cannot orphan the build.
                            keeper = getattr(cmd, "keeper", None)  # UX-2220: its kill step is the keeper's
                            cmd = getattr(cmd, "launch", cmd)  # UX-2212: the patched launch, last use of cmd
                            print(*lines, sep="\n", end="\n" * bool(lines), file=sys.stderr)
                            proc = start_build(cmd, keeper, cwd=project_dir, env={**env, LOGGED_ENV: str(os.getpid())})
                            # UX-1931: a signal now stops it, and leaves the report its minute
                            owner.building = owner.began = True
                            try:
                                tell_the_captures_around(proc)
                                returncode = wait_open(proc, owner)
                            except BaseException:
                                shutdown_build_group(proc, emit=lambda line: print(line, file=sys.stderr))
                                raise
                            finally:
                                owner.building = False
                except KeyboardInterrupt as stop:
                    # The trace is already on disk; `copy_out` in the `finally`
                    # below is what saves it. Re-raised after it as
                    # `CaptureInterrupted`, carrying whether Plane 2 survived.
                    interrupted = True
                    fault = stop.__cause__ if isinstance(stop.__cause__, OSError) else None  # UX-1931: the log's
                    if fault is not None and wrapped_log_path is not None:
                        failed.append((wrapped_log_path, LogRefused(fault, None, stopped=True)))
                finally:
                    # UX-845/849: stopped before `copy_out` reads the ledger; `Pool` closes its fds on exit (UX-1511).
                    halted = None
                    if show_beside is not None:  # UX-2354: joined, killed and reaped before any reader of its products
                        interrupted = show_beside.stop(interrupted, lambda: owner.first is not None) or interrupted
                    with teardown_signals() as interrupts:  # UX-1590: a signal waits for the books; the pool's nests
                        began = begun()  # read once: one that a script left in the background may start from here on
                        torn = ended or began  # else nothing is copied out over an earlier build's (UX-2802)
                        if began:
                            earlier.settle(True)
                            _clear_run(run_dir)  # UX-3020: where no build started, the last one's stay
                        # under the held signals: an interrupt here still copies the books
                        if torn and show_beside is not None:
                            build_roots, element_kinds, element_auth_map, element_deps = beside_products(
                                show_beside, jobserver
                            )
                        try:
                            if _signal_ended(interrupted, returncode):
                                pool.cut_short()
                            pool.stop()
                        except BaseException as raised:  # UX-1537: the status and the copy land first, then this
                            halted = raised
                            interrupted = interrupted or isinstance(raised, KeyboardInterrupt)
                        if model is not None:
                            model.note_close(jobserver_fifo)  # UX-2273: the vault's FIONREAD at the Pool's close
                        try:
                            if torn:
                                copy_out(interrupts)
                        finally:
                            if not began and (aside := earlier.settle(False, ended or interrupted and not direct)):
                                print(f"Warning: {aside}", file=sys.stderr)
                            if torn and pool.stopped is not None:
                                _write_pool_status(pool.stopped, jobserver_status_path, broker_status_path, failed)
                            for path, series in ((host_samples_path, sampler), (cpu_samples_path, cpus)):
                                if torn and (error := getattr(series, "refused", None)) is not None:  # UX-2684
                                    failed.append((path, error))
                                    if isinstance(error, NotOurs):  # `bga analyze` reads a host series by its place
                                        _discard(str(path))
                            for target, error in failed:  # said here: a refused raw log may be what is raised
                                why = (
                                    error if getattr(error, "errno", 1) or not error.args else error.args[0]
                                )  # shutil.Error has none
                                print(f"Warning: a record of this capture was lost: {target}: {why}", file=sys.stderr)
                            fault = fault or next((error for _, error in failed if isinstance(error, OSError)), None)
                    if halted is not None:
                        raise halted
                    # UX-883: the elements UX-878's compiler-safe scrub silently
                    # narrowed.
                    for line in (
                        [] if no_inject else lto_preflight_warnings(read_jobserver_decisions(captured_decisions))
                    ):
                        print(line, file=sys.stderr)
                    if jobserver_fifo and torn:
                        auth_map_str = os.environ.get("BST_TRACE_JOBSERVER_AUTH_MAP")
                        decisions = read_jobserver_decisions(captured_decisions)
                        for line in forced_auth_summary(
                            decisions,
                            auth_map_str,
                            annotations_by_name(element_auth_map, element_deps or {})
                            if element_deps
                            else element_auth_map,
                            build_roots,
                            no_inject,
                        ):
                            print(line, file=sys.stderr)
        except BaseException as error:
            if not interrupted and owner.first is None:  # a bare interrupt after `torn` is converted by the `with`
                if not failed or returncode is None or refused[0] or isinstance(error, ModelRefusal):
                    raise
                if not isinstance(error, Exception):
                    raise
                print(f"Warning: the capture's teardown failed: {type(error).__name__}: {error}", file=sys.stderr)
                short = BookRefused(failed[0][1], returncode)  # the earlier failure, and the build's report with it
                getattr(short, "add_note", len)(f"and the teardown failed: {error}")
                raise short from error
            if not begun():  # UX-2800: `main` says that no build started, and writes no report
                raise KeyboardInterrupt from error
            fault = fault or (error if isinstance(error, OSError) else None)
            # UX-1526: a teardown that fails after an interrupt is its cause, never its replacement
            raise CaptureInterrupted(
                _CAPTURE_INTERRUPTED, raw_log_refused=refused[0], fault=fault, kept=kept_log()
            ) from error
        finally:
            sensors.close()
        first = failed[0][1] if failed else None
        if (interrupted or owner.first is not None) and not begun():
            raise KeyboardInterrupt
        if interrupted or owner.first is not None:  # a signal no span raised still stopped this capture
            raise CaptureInterrupted(
                _CAPTURE_INTERRUPTED, raw_log_refused=refused[0], fault=fault, kept=kept_log()
            ) from first
        if refused[0]:
            raise RawLogRefused(refused[0], kept_log(), returncode) from first
        if first is not None:
            raise BookRefused(first, returncode) from first
        return returncode


_RUSAGE_KEYS = frozenset({"utime", "stime", "cutime", "cstime"})
# UX-63: peak RSS from the same struct rusage. Integers in KiB (Linux),
# not the float seconds the keys above carry, hence a separate set.
# `UX-379`: six more counters out of the same struct. Integers like the
# two above, so they join that set rather than getting a third.
# `inblock`/`oublock` are the kernel's 512-byte block-layer units;
# `_IO_BLOCK_BYTES` is where that is converted, once.
#: UX-2283: END's scheduler words, all or none on a record: the last image's run, run-queue wait and span, then the
#: process's wait since its fork.
_SCHED_WORDS = ("run_ns", "runq_ns", "span_ns", "life_runq_ns")
_RUSAGE_INT_KEYS = frozenset(
    {"maxrss_kb", "cmaxrss_kb", "inblock", "oublock", "majflt", "minflt", "nvcsw", "nivcsw", *_SCHED_WORDS}
)

#: `ru_inblock`/`ru_oublock` count 512-byte blocks (the kernel divides
#: its byte counters by 512 on the way in), so this recovers bytes.
#: Verified against a 64 MiB file read with a cold page cache: 135,264
#: blocks x 512 = 69,255,168 B, against 67,108,864 B of file plus the
#: reader's own binary and libraries.
_IO_BLOCK_BYTES = 512

#: `UX-379`'s six, in the record's own vocabulary. Named here because
#: three places read the same list - the pairing pass carries them
#: through, `_ResourcePressure` folds them, and `bga timeline` annotates
#: with four of them - and a list written out three times is how a
#: seventh field would reach two of them.
_PRESSURE_FIELDS = (
    "read_bytes",
    "written_bytes",
    "major_faults",
    "minor_faults",
    "voluntary_switches",
    "involuntary_switches",
)

#: UX-2283: a record's scheduler fields; `off_cpu_ns` is what run and wait leave of the span.
_SCHED_FIELDS = (*_SCHED_WORDS, "off_cpu_ns")


def _sched_fields(rusage: dict) -> dict:
    """The five, or nothing when a word is absent or run and wait exceed the span (a scaled clock): unmeasured."""
    if not all(word in rusage for word in _SCHED_WORDS):
        return {}
    words = {word: rusage[word] for word in _SCHED_WORDS}
    off = words["span_ns"] - words["run_ns"] - words["runq_ns"]
    return {**words, "off_cpu_ns": off} if off >= 0 and min(words.values()) >= 0 else {}


# UX-57: `part=` is appended by hooks that flush more than one window
# per process, and absent in logs written before that existed - optional
# so one parser reads both. UX-865: `relative=`/`dirfd=` appended the
# same way, for the same reason.
#: UX-1611/UX-1610: a record's head inside a line: the append after a cut record runs on from it.
_RECORD_HEAD_RE = re.compile(
    r"(?:START|END) pid=\d+ ppid=-?\d+ ts=\d+\.\d{9} element=\S+ |OPENS pid=\d+ element=\S+ (?:inv=|unique=)"
)
_WORD_STARTS = " \t'\"\\"


def _spliced_at(line: str) -> int:
    """Where another record's head starts inside `line`, or -1."""
    at = line.find(" pid=")
    if at in (3, 5) and line[:at] in ("START", "END", "OPENS"):
        at = line.find(" pid=", at + 1)  # past the line's own head
    if at < 0:
        return -1
    cmd = line.find(" cmd=")
    for found in _RECORD_HEAD_RE.finditer(line, 1):
        at = found.start()
        if not 0 <= cmd < at or line[at - 1] not in _WORD_STARTS:  # a head that starts a word of `cmd=` is argv
            return at
    return -1


#: UX-1611: what a header cut after its element and sandbox still names: a junctioned element's name needs both.
_CUT_OPENS_HEADER_RE = re.compile(r"^OPENS pid=\d+ element=(\S+) (?:inv=(\S+) |(?=unique=))")

_OPENS_HEADER_RE = re.compile(
    r"^OPENS pid=(\d+) element=(\S+)(?: inv=(\S+))? unique=(\d+) dropped=(\d+)"
    r"(?: part=(\d+))?(?: relative=(\d+))?(?: dirfd=(\d+))?(?: img=([0-9a-f]+))?(?: stdio=(1))?(?: left=(\d+))?$"
)


def parse_open_records(text: str, open_element_overrides: Optional[dict[str, str]] = None) -> dict[str, dict]:
    """`parse_open_lines`, over one string instead of an iterable.

    Kept because callers outside the analysis path have a string in hand
    already; the analysis path itself hands over the file (`UX-169`).
    """
    return parse_open_lines(io.StringIO(text), open_element_overrides)


def parse_open_lines(lines, open_element_overrides: Optional[dict[str, str]] = None) -> dict[str, dict]:
    """Parse UX-46's `OPENS` blocks into `{element: {...}}`.

    Each block is a header line followed by exactly `unique` absolute
    paths, one per line, written by one process at exit. Blocks from
    every process of an element are unioned: the question being answered
    is "did *this element's build* read anything this dependency staged",
    and which of its processes did the reading does not matter.

    `dropped` is carried through rather than discarded. A process that
    hit the hook's fixed path budget recorded a subset of what it read,
    and a subset is exactly the input that would turn a used dependency
    into a false "unused" - so any drop makes this element's verdict
    unsafe and is reported as such rather than quietly rounded away.

    UX-865: `relative`/`dirfd` are carried the same way - running
    per-process totals the hook re-reports in every window.
    """
    return read_opens(lines).finish(open_element_overrides)


def read_opens(lines, windows: Optional[dict] = None) -> "OpensReader":
    """An `OpensReader` that has read every one of `lines`; `windows` is `split_shared_pids`'."""
    reader = OpensReader(windows)
    for _ in reader.divert(lines):
        pass
    return reader


class OpenedPaths:
    """One element's opened paths: a sorted `array('I')` of ids into the
    reader's shared table, read as a set of strings (UX-1240)."""

    __slots__ = ("_ids", "_table")

    def __init__(self, ids: array.array, table: "_PathTable"):
        self._ids = ids
        self._table = table

    def __len__(self) -> int:
        return len(self._ids)

    def __iter__(self):
        paths = self._table.paths
        return (paths[i] for i in self._ids)

    def __contains__(self, path) -> bool:
        index = self._table.ids.get(path)
        if index is None:
            return False
        at = bisect.bisect_left(self._ids, index)
        return at < len(self._ids) and self._ids[at] == index

    def __and__(self, other) -> set:
        paths = self._table.paths
        return {paths[i] for i in self._table.ids_of(other).intersection(self._ids)}

    __rand__ = __and__

    def __eq__(self, other) -> bool:
        if isinstance(other, OpenedPaths):
            return set(self) == set(other)
        if isinstance(other, (set, frozenset)):
            return set(self) == other
        return NotImplemented

    def __repr__(self) -> str:
        return f"OpenedPaths({sorted(self)!r})"


class _PathTable:
    """Every distinct opened path once, numbered in arrival order."""

    def __init__(self):
        self.ids: dict[str, int] = {}
        self.paths: list[str] = []
        self._staged: dict[int, tuple[object, set]] = {}

    def id_of(self, path: str) -> int:
        index = self.ids.get(path)
        if index is None:
            index = self.ids[path] = len(self.paths)
            self.paths.append(path)
        return index

    def ids_of(self, other) -> set:
        """`other`'s paths as ids, cached by identity: one dependency's
        staged set is intersected with every element that declares it."""
        cached = self._staged.get(id(other))
        if cached is None or cached[0] is not other:
            ids = self.ids
            cached = (other, {ids[path] for path in other if path in ids})
            self._staged[id(other)] = cached
        return cached[1]


#: UX-1802: whose line it is.
_IMAGE_RE = re.compile(r"(START|END) pid=(\d+) (?:ppid=\S+ ts=(\S+) )?element=(\S+)(?: inv=(\S+))?")


def _sandbox_text(raw: str) -> str:
    """What names the sandbox in a START's or an END's head: its element, ` inv=` and its id."""
    named = raw.find(" element=") + 9
    return raw[named : raw.find(" ", raw.find(" inv=", named) + 5)]


_LINKER_RE = re.compile(r"(?:.*-)?(?:ld(?:\.\w+)?|collect2|lld|mold|gold)(?:-[\d.]+)?$")
_LIBRARY_RE = re.compile(r"\.(?:so(?:\.\d[\w.]*)?|a)$")


def _collapsed(path: str) -> str:
    """`path` as `list-contents` spells it (UX-3290): gcc's own library directories are spelled through `..`."""
    if "/." not in path and "//" not in path and path[-1:] != "/":
        return path
    return "/" + posixpath.normpath(path).lstrip("/")


class _PidNames:
    """UX-3782: each pid's program as an index into `names`, in pages, four bytes a pid where pids are dense."""

    __slots__ = ("pages",)
    _PAGE = 32

    def __init__(self):
        self.pages: dict[int, array.array] = {}

    def set(self, pid: int, name: int) -> None:
        page = self.pages.get(pid >> 5)
        if page is None:
            page = self.pages[pid >> 5] = array.array("I", bytes(4 * self._PAGE))
        page[pid & 31] = name

    def get(self, pid: int) -> int:
        page = self.pages.get(pid >> 5)
        return page[pid & 31] if page is not None else 0


class _ImageCounts:
    """UX-3782: a counter each window re-reports, a row per window that has it above zero: `(pid, image, value)`.

    An image's largest value is its total and a pid's images add (UX-1550)."""

    __slots__ = ("compact_at", "images", "pids", "values")

    def __init__(self):
        self.pids, self.images, self.values = array.array("Q"), array.array("Q"), array.array("Q")
        self.compact_at = _OPENS_COMPACT_FLOOR

    def add(self, pid: int, image: int, value: int) -> None:
        self.pids.append(pid)
        self.images.append(image)
        self.values.append(value)
        if len(self.pids) >= self.compact_at:
            self.compact()

    def compact(self) -> None:
        most: dict[tuple[int, int], int] = {}
        for pid, image, value in zip(self.pids, self.images, self.values):
            if value > most.get((pid, image), 0):
                most[pid, image] = value
        self.pids = array.array("Q", (pid for pid, _image in most))
        self.images = array.array("Q", (image for _pid, image in most))
        self.values = array.array("Q", most.values())
        self.compact_at = max(2 * len(most), _OPENS_COMPACT_FLOOR)

    def by_pid(self) -> dict[int, int]:
        self.compact()
        out: dict[int, int] = {}
        for pid, value in zip(self.pids, self.values):
            out[pid] = min(out.get(pid, 0) + value, _U64)
        return out


class PidCounts(Mapping):
    """One element's counter by pid, `{"12": 3}` to a reader: the pids that wrote a block, and the ones above zero."""

    __slots__ = ("_above", "_pids", "_values")

    def __init__(self, pids: array.array, above: dict[int, int]):
        self._pids = pids  # sorted
        self._above = array.array("Q", sorted(above))
        self._values = array.array("Q", map(above.__getitem__, self._above))

    def __len__(self) -> int:
        return len(self._pids)

    def __iter__(self):
        return map(str, self._pids)

    def __getitem__(self, pid) -> int:
        number = int(pid)
        if not _holds(self._pids, number):
            raise KeyError(pid)
        at = bisect.bisect_left(self._above, number)
        return self._values[at] if at < len(self._above) and self._above[at] == number else 0

    def total(self) -> int:
        return sum(self._values)


def _holds(ordered, value) -> bool:
    at = bisect.bisect_left(ordered, value)
    return at < len(ordered) and ordered[at] == value


_U64 = (1 << 64) - 1


def _number(digits: str) -> int:
    """A garbled line's number may have any length: past 64 bits it is the largest that fits."""
    if digits[20:]:
        digits = digits.lstrip("0") or "0"
    return _U64 if digits[20:] else min(int(digits), _U64)


#: An accumulator's ids are deduplicated once they reach twice the last
#: deduplicated length, so memory stays O(distinct paths) amortized.
_OPENS_COMPACT_FLOOR = 1 << 12
_BY_PID = ("dropped_by_pid", "relative_by_pid", "dirfd_by_pid")
_NONE_RUNNING: set = set()


class OpensReader:
    """`parse_open_lines`' state: blocks keyed on `(element, invocation)`
    and relabelled at `finish` (UX-56), paths as ids (UX-1240).

    A second pass of its own, not a ride on the record pass: holding the
    paths beside the record list raised the peak (1,344 vs 1,149 MB).
    """

    def __init__(self, windows: Optional[dict] = None):
        self.windows = windows or {}
        self._reached: dict[str, float] = {}  # UX-3200: per shared pid, the latest instant read, for a block has none
        self.table = _PathTable()
        self._keys: dict[tuple[str, Optional[str]], dict] = {}
        self._entry: dict = {}
        self.cut_blocks = 0  # UX-1611: blocks whose paths are not all there
        self._unsaid = 0  # UX-3001: those of them the tracer said, for no block of their sandbox did
        # Cuts that may have cost any element a block: a header cut before its element; a START or END, too short
        # for a kill to cut, so the disk was full and a block written then left nothing; and the log's last block.
        self.unnamed_cuts = 0
        #: UX-3580: `{sandbox: {its tag: its first instant}}` of every one a line names; a block has no instant.
        self.sandboxes: dict[str, dict[str, Optional[float]]] = {}
        self.refused: set[str] = set()  # UX-3001: the pids the tracer said a refused line for
        self._ended = False
        #: UX-1802: per (element, invocation), each pid's program, and the processes that have not said they left (UX-3292).
        self._images: dict[tuple[str, Optional[str]], tuple[_PidNames, set[tuple]]] = {}
        self._boxes: dict[str, tuple[_PidNames, set[tuple]]] = {}  # ... by the text that names it in a line's head
        self._names = [""]  # each program once, by what `_PidNames` holds
        self._name_ids = {"": 0}
        self._links = [False]  # ... and whether it is a linker
        self._claims: Optional[tuple[str, str]] = (
            None  # what this block's next path can prove: ("linked"|"ran", program)
        )

    def divert(self, lines):
        """Yield the START/END lines of `lines`, reading every other one.

        A block's paths are taken whole with `islice` and checked with
        string operations in C; only a block that is cut short, or holds
        a carriage return or a non-path line, is walked line by line."""
        lines = iter(lines)
        pending: list[str] = []  # a cut-short block's tail, read again in order
        while True:
            if pending:
                raw = pending.pop(0)
            else:
                raw = next(lines, None)
                if raw is None:
                    return
            # UX-3293: a whole record of one head, as nearly all are
            if (raw[:10] == "START pid=" or raw[:8] == "END pid=") and raw[-1:] == "\n" and raw.find(" pid=", 6) < 0:
                self._ended = True
                text = _sandbox_text(raw)
                if not _is_no_hooks_step(raw) or " exit=signal:" in raw or text not in self._boxes:
                    self._image(raw, text)  # else the kernel's own word on a process, which names no program
                yield raw
                continue
            self._ended |= raw.endswith("\n")  # a file's lines carry their newline; split lines do not
            spliced = _spliced_at(raw)
            if spliced >= 0:
                pending.insert(0, raw[spliced:])  # the record that ran on from this cut one
                self.unnamed_cuts += raw.startswith(_SAID_AFTER, spliced)
                self._cut_by_a_splice(raw[:spliced])
                continue
            if self._ended and not raw.endswith("\n") and _is_a_stub(raw, "START ", "END "):
                self.unnamed_cuts += 1
                continue
            if raw.startswith(("START ", "END ")):
                if raw.find(" pid=", 6) > 0 and _RECORD_HEAD_RE.search(raw, 6):
                    self.unnamed_cuts += 1  # argv, or a cut that fell on a space: read as argv, trusted for no set
                self._image(raw)
                yield raw
                continue
            remaining = self._header(raw)
            if not remaining:
                continue
            block = pending[:remaining]
            del pending[:remaining]
            block += itertools.islice(lines, remaining - len(block))
            text = "".join(block)
            if (
                len(block) == remaining
                and text[:1] == "/"
                and " pid=" not in text
                and "\r" not in text
                and text.count("\n/") == len(block) - 1
                and text.count("\n") == len(block)
            ):
                self._add(text[:-1].split("\n"))
                continue
            self._walk(block, remaining, pending)

    def _cut_by_a_splice(self, raw: str) -> None:
        self.unnamed_cuts += _hides_a_cut(raw)
        if _is_a_stub(raw, "OPENS "):
            self._cut_header(raw)
        elif raw[:1] != "/":
            self.unnamed_cuts += 1

    def _walk(self, block: list[str], remaining: int, pending: list[str]) -> None:
        """The slow walk: UX-169's per-line rules; what does not belong to the block goes back to `pending`."""
        paths, held = [], 0
        for index, line in enumerate(block):
            if line.startswith(("START ", "END ")) or _OPENS_HEADER_RE.match(line.rstrip("\r\n")):
                # Cut short - the process was killed mid-write, or a
                # header arrived mid-block; the rest is ordinary input.
                pending[:0] = block[index:]
                break
            if line[:1] != "/":
                if _spliced_at(line) >= 0 or (self._ended and not line.endswith("\n")):
                    pending[:0] = block[index:]  # another cut record, right after a cut that fell between two paths
                    break
                held += 1  # a path's own newline makes a second line, counted in `unique=`
                continue
            spliced = _spliced_at(line)
            if spliced >= 0:  # the next append ran on from a path cut short
                self.unnamed_cuts += _hides_a_cut(line[:spliced])
                pending[:0] = [line[spliced:], *block[index + 1 :]]
                break
            if self._ended and not line.endswith("\n"):
                break  # the log ends inside this path
            paths.append(line.rstrip("\r\n"))
        self._add(paths)
        if len(paths) + held < remaining:
            self._cut(self._entry)
            # the log ends here: on a full disk every later block is lost whole
            self.unnamed_cuts += not pending or pending[0].startswith(_SAID_AFTER)

    def _cut(self, entry: dict) -> None:
        """UX-1611: a block short of its `unique=`: its element's read set is not whole."""
        self.cut_blocks += 1
        entry["cut"] += 1

    def _cut_header(self, raw: str) -> None:
        """A header cut short marks the element it names in full, else it may be any element's."""
        named = _CUT_OPENS_HEADER_RE.match(raw)
        if named is None:
            self.unnamed_cuts += 1
        self._cut(self._block_of(named[1], self._own(named[2])) if named else {"cut": 0})

    def _refused(self, element: str, invocation: Optional[str]) -> None:
        """UX-3001: `say_the_refused`'s header: a cut in each sandbox of that pid that no block has said one of."""
        self.refused.add(str(invocation))
        shared = self.windows.get(invocation or "")
        for own in [f"{invocation}.{at}" for at in range(1, len(shared) + 1)] if shared else [invocation]:
            if not (entry := self._block_of(element, own))["cut"]:
                self._cut(entry)
                self._unsaid += 1

    def _own(self, invocation: Optional[str], ts: Optional[str] = None) -> Optional[str]:
        """The sandbox of `invocation` a line belongs to: at its own `ts`, or at the latest one read of that pid."""
        if invocation is None or invocation not in self.windows:
            return invocation
        with contextlib.suppress(ValueError):
            self._reached[invocation] = max(float(ts or "-inf"), self._reached.get(invocation, float("-inf")))
        return own_sandbox(self.windows, invocation, self._reached.get(invocation, float("-inf")))

    def _met(self, element: str, invocation: Optional[str], ts: Optional[str] = None) -> None:
        """The first line of a sandbox; the log is in order of writing, near enough for an instant."""
        if invocation is None or invocation == "none":
            return
        tags = self.sandboxes.setdefault(invocation, {})
        if tags.get(element) is not None:
            return
        at = None
        with contextlib.suppress(ValueError):
            at = float(ts) if ts else None
        tags[element] = at

    def _image(self, raw: str, text: Optional[str] = None) -> None:
        """A START names the program its pid runs from here on; the hook's own END says the process left by itself.

        The spine's END is the kernel's, and says nothing of what the hook wrote; its `exit=signal:` is a kill."""
        at = 10 if raw[:1] == "S" else 8
        gap = raw.find(" ", at)
        named = raw.find(" element=", gap)
        text = _sandbox_text(raw) if text is None else text
        box, pid = self._boxes.get(text), raw[at:gap]
        past = named + 9 + len(text)
        # UX-3293: a sandbox named before, in a head with a field of each kind in its place, is read with no regex
        words = raw[gap + 1 : named].split() if box is not None and pid.isdecimal() else ()
        if (
            box is None
            or len(words) != 2
            or raw[:at] not in ("START pid=", "END pid=")
            or raw[gap + 1 : named] != f"{words[0]} {words[1]}"
            or not (words[0][:5] == "ppid=" < words[0] and words[1][:3] == "ts=" < words[1])
        ):
            match = _IMAGE_RE.match(raw)
            if match is None:
                return
            _event, pid, ts, element, invocation = match.groups()
            past = match.end()
            invocation = self._own(invocation, ts)
            self._met(element, invocation, ts)
            box = self._images.setdefault((element, invocation), (_PidNames(), set()))
            if not self.windows and self.sandboxes.get(invocation or "", {}).get(element) is not None:
                self._boxes[f"{element} inv={invocation}"] = box  # nothing of it is left to be met
        command = raw.find(" cmd=", past)
        spine = raw.endswith(" src=spine", 0, command)
        if spine and raw.find(" exit=signal:", past, command) < 0:
            return
        programs, running = box
        started = -1 if spine else raw.find(" start=", past, command)
        # an exec keeps its start, a reused pid does not
        process = (pid, raw[started + 7 : raw.find(" ", started + 7)] if started >= 0 else None)
        if at == 8 and raw.find(" src=leave", past, command) >= 0:
            return  # UX-4321: said before its last block, whose `left=` is the word on that
        if at == 8 and not spine:
            running.discard(process)
            return
        running.add(process)
        if not spine:
            words = raw[command + 5 : command + 4096].split(None, 1) if command >= 0 else ()
            programs.set(_number(pid), self._name_id(posixpath.basename(words[0]) if words else ""))

    def _name_id(self, name: str) -> int:
        found = self._name_ids.get(name)
        if found is None:
            found = self._name_ids[name] = len(self._names)
            self._names.append(name)
            self._links.append(_LINKER_RE.match(name) is not None)
        return found

    def _add(self, paths: list[str]) -> None:
        ids = self.table.ids
        for path in set(paths).difference(ids):
            ids[path] = self.table.id_of(_collapsed(path))
        entry = self._entry
        entry["ids"].extend(map(ids.__getitem__, paths))
        if self._claims is not None and paths:
            claim, program = self._claims
            if claim == "linked":
                entry["linked"].update(ids[path] for path in paths if _LIBRARY_RE.search(path))
            elif program in posixpath.basename(paths[0]) and _in_an_executable_dir(paths[0]):
                entry["ran"].add(ids[paths[0]])
        if len(entry["ids"]) >= entry["compact_at"]:
            self._compact(entry)

    @staticmethod
    def _compact(entry: dict) -> None:
        entry["ids"] = block = array.array("I", sorted(set(entry["ids"])))
        entry["compact_at"] = max(2 * len(block), _OPENS_COMPACT_FLOOR)

    def _drop_the_said_alone(self) -> None:
        """UX-3001: a capture without opens has no read set to doubt."""
        if not self.opens_said:
            self._keys.clear()

    @property
    def opens_said(self) -> bool:
        """Whether a block of opens is on record, whole or cut."""
        return self.cut_blocks > self._unsaid or any(entry["windows"] for entry in self._keys.values())

    def _block_of(self, element: str, invocation: Optional[str]) -> dict:
        """The accumulator of one element in one sandbox."""
        entry = self._keys.get((element, invocation))
        if entry is None:
            entry = self._keys[(element, invocation)] = {
                "ids": array.array("I"),
                "compact_at": _OPENS_COMPACT_FLOOR,
                "windows": 0,
                "cut": 0,
                "no_stdio": 0,
                "linked": set(),
                "ran": set(),
                "pids": array.array("Q"),
                "pids_at": _OPENS_COMPACT_FLOOR,
                **{key: _ImageCounts() for key in _BY_PID},
            }
        return entry

    def _header(self, raw: str) -> int:
        """Open a block for an `OPENS` header and return its path count;
        any other line is skipped and returns 0."""
        # UX-177 item 5: the `\r` too - iterating a handle keeps it.
        match = _OPENS_HEADER_RE.match(raw.rstrip("\r\n"))
        if match is None or (self._ended and not raw.endswith("\n")):
            if raw.startswith("OPENS ") or (self._ended and not raw.endswith("\n") and _is_a_stub(raw, "OPENS ")):
                self._cut_header(raw)
                self.unnamed_cuts += not raw.endswith("\n")  # the log ends here, as inside a block
            return 0
        pid, element, invocation, unique, dropped, part, relative, dirfd, img, stdio, left = match.groups()
        if pid == "0":
            self._refused(element, invocation)
            return 0
        invocation = self._own(invocation)
        self._met(element, invocation)
        self._entry = entry = self._block_of(element, invocation)
        programs, running = self._images.get((element, invocation), (None, _NONE_RUNNING))
        named = programs.get(_number(pid)) if programs is not None else 0
        program = self._names[named]
        if left:
            running.discard(
                (pid, left)
            )  # a threaded `_exit` has no last END; a fork child's word carries its parent's start
        if self._links[named]:
            self._claims = ("linked", program)
        else:  # the constructor records `/proc/self/exe` before anything else, so only a first window can open with it
            self._claims = ("ran", program) if program and part == "0" else None
        # UX-57: one process may write several windows, so counting
        # blocks would overstate the process count.
        entry["windows"] += 1
        entry["no_stdio"] += stdio is None
        # `dropped`/`relative`/`dirfd` are each a running per-process
        # total the process re-reports in every window, so the largest
        # value seen for a pid's image is its total. UX-1550: an exec writes
        # a pid's next image under a new `img`, so a pid's images add; a
        # fork child's copy of its parent's window carries the parent's. The
        # pid's total moves by an image's growth, never a re-sum of its images.
        number = _number(pid)
        entry["pids"].append(number)
        if len(entry["pids"]) >= entry["pids_at"]:
            entry["pids"] = array.array("Q", sorted(set(entry["pids"])))
            entry["pids_at"] = max(2 * len(entry["pids"]), _OPENS_COMPACT_FLOOR)
        for key, value in zip(_BY_PID, (dropped, relative, dirfd)):
            if value and value != "0":
                entry[key].add(number, min(int(img[:17], 16) + 1, _U64) if img else 0, _number(value))
        return int(unique)

    def finish(self, open_element_overrides: Optional[dict[str, str]] = None) -> dict[str, dict]:
        open_element_overrides = open_element_overrides or {}
        merged: dict[str, dict] = {}
        unended: dict[str, int] = {}
        for (element, invocation), (_programs, running) in self._images.items():
            if invocation and invocation != "none":
                element = open_element_overrides.get(invocation, element)
            unended[element] = unended.get(element, 0) + len({pid for pid, _start in running})
        self._images.clear()
        self._drop_the_said_alone()
        for (element, invocation), part in self._keys.items():
            # UX-56: when the element name collapsed, the sandbox id is
            # what lets the correlation relabel this block too.
            if invocation and invocation != "none":
                element = open_element_overrides.get(invocation, element)
            entry = merged.get(element)
            if entry is None:
                merged[element] = entry = {"ids": part["ids"], "linked": set(), "ran": set()}
                entry.update(windows=0, cut=0, no_stdio=0, pids=array.array("Q"))
                entry.update((key, {}) for key in _BY_PID)
            else:
                entry["ids"] = entry["ids"] + part["ids"]
            entry["windows"] += part["windows"]
            entry["cut"] += part["cut"]
            entry["no_stdio"] += part["no_stdio"]
            entry["linked"] |= part["linked"]
            entry["ran"] |= part["ran"]
            entry["pids"].extend(part["pids"])
            for key in _BY_PID:
                by_pid = entry[key]
                for pid, value in part[key].by_pid().items():
                    by_pid[pid] = max(by_pid.get(pid, 0), value)
        self._keys.clear()
        per_element: dict[str, dict] = {}
        for element, entry in merged.items():
            ids = array.array("I", sorted(set(entry["ids"])))
            pids = array.array("Q", sorted(set(entry["pids"])))
            by_pid = {key: PidCounts(pids, entry.pop(key)) for key in _BY_PID}
            per_element[element] = {
                "paths": OpenedPaths(ids, self.table),
                "dropped": by_pid["dropped_by_pid"].total(),
                "processes": len(pids),
                "windows": entry["windows"],
                "cut": entry["cut"],
                "no_stdio": entry["no_stdio"],
                "unnamed_cuts": self.unnamed_cuts,
                "linked": OpenedPaths(array.array("I", sorted(entry["linked"])), self.table),
                "ran": OpenedPaths(array.array("I", sorted(entry["ran"])), self.table),
                "unended": unended.get(element, 0),
                "relative": by_pid["relative_by_pid"].total(),
                "dirfd": by_pid["dirfd_by_pid"].total(),
                **by_pid,
            }
        return per_element


def parse_trace_log(text: str) -> list[dict]:
    """Parse raw `START pid=.. ppid=.. ts=.. element=.. cmd=..` / `END
    ...` lines from hook.c into structured events. `element=` (UX-23) is
    optional for backward compatibility with a raw log captured before
    element-tagging existed, or one hook.c was preloaded into without
    `BST_TRACE_ELEMENT` set (UX-11's own original single-element mode) -
    missing/absent defaults to `"unknown"`, never a hard parse failure.
    Malformed lines (truncated by a killed process mid-write, or
    unrelated stderr noise that ended up in the same file) are skipped,
    not fatal - a partial trace is still useful and this tool must never
    crash on a real, imperfect log."""
    lines = text.splitlines()
    if lines and not text.endswith("\n"):
        lines.pop()  # UX-1564: the hook ends every record with a newline, so a last line without one was cut short
    return parse_trace_lines(lines)


def parse_trace_lines(lines, total_lines: Optional[int] = None) -> list[dict]:
    """`parse_trace_log`, over an iterable of lines instead of one string.

    `UX-168`. The caller used to read the whole trace into memory and
    then build the event list beside it - two copies of a file that on a
    multi-hour build is hundreds of MB. Measured on a 62 MB / 800k-event
    trace: 596 MB peak, a ~10x amplification, on the machine that just
    finished the build and in the phase right after it.

    The format is line-oriented, so a file handle is a perfectly good
    argument and the string copy simply need not exist.

    **The list, for the callers that want one.** `UX-297` needed the
    events never to exist all at once, and the parse was always a
    stream - `stream_trace_events` below is that stream, and this is it
    poured into a list. One parser, two shapes: a second copy of this
    loop is exactly the drift `UX-214` and `UX-273` are about.
    """
    return list(stream_trace_events(lines, total_lines))


def _parse_event_head(line: str):
    """One START/END line's fields, or None for a malformed one."""
    event, rest = line.split(" ", 1)
    fields: dict[str, str] = {}
    remaining = rest
    for key in ("pid", "ppid", "ts"):
        marker = f"{key}="
        idx = remaining.find(marker)
        if idx != 0:
            fields = {}
            break
        remaining = remaining[len(marker) :]
        next_space = remaining.find(" ")
        if next_space == -1:
            fields = {}
            break
        fields[key] = remaining[:next_space]
        remaining = remaining[next_space + 1 :]
    if not fields:
        return None
    element = "unknown"
    if remaining.startswith("element="):
        remaining = remaining[len("element=") :]
        next_space = remaining.find(" ")
        if next_space == -1:
            return None  # element= present but no cmd= after it - malformed, skip
        element = remaining[:next_space]
        remaining = remaining[next_space + 1 :]
    # UX-56: optional sandbox id, emitted by a hook built after that
    # task. Absent in every earlier capture, so it is parsed only if
    # present and never fabricated - a trace without it simply cannot
    # be corrected when its element names collapsed.
    invocation = None
    if remaining.startswith("inv="):
        next_space = remaining.find(" ")
        if next_space != -1:
            raw = remaining[len("inv=") : next_space]
            invocation = None if raw == "none" else raw
            remaining = remaining[next_space + 1 :]
    # UX-45: optional real CPU-time fields, emitted on END lines only
    # by a hook built after that task. Parsed as "zero or more known
    # key=value pairs before cmd=", so a trace captured with the
    # previous hook still parses and simply reports CPU time as
    # unavailable rather than as zero - an unmeasured CPU time and a
    # genuinely-zero one are different claims.
    rusage: dict[str, float] = {}
    # UX-106: `src=` and `exit=` are written by the ptrace spine and
    # absent from every hook-written record. Parsed here rather than
    # tolerated as unknown, because this loop *stops* at the first
    # key it does not know - so an unhandled field would not be
    # ignored, it would swallow `cmd=` and leave every spine record
    # with an empty command line.
    source = "hook"
    exit_status = None
    jsauth = None
    framing = None
    garbled = False
    while not remaining.startswith("cmd="):
        next_space = remaining.find(" ")
        if next_space == -1:
            break
        token, candidate = remaining[:next_space], remaining[next_space + 1 :]
        key, _, value = token.partition("=")
        if key == "src":
            source = value
            remaining = candidate
            continue
        if key == "jsauth":  # UX-1542: the jobserver auth a START inherited
            jsauth = value
            remaining = candidate
            continue
        if key == "exit":
            exit_status = value
            remaining = candidate
            continue
        if key == "argv":  # UX-1554: `cmd=` is framed, `whole` or `cut`; absent, space-joined
            framing = value
            remaining = candidate
            continue
        if key == "start":  # UX-1864: the process's start time, the identity a reused pid does not share
            fields["start"] = value
            remaining = candidate
            continue
        if key == "of":  # UX-4463: whose program a fork child ran
            fields["of"] = value
            remaining = candidate
            continue
        if key == "sched":  # UX-3084: why END carries no scheduler words
            remaining = candidate
            continue
        if key not in _RUSAGE_KEYS and key not in _RUSAGE_INT_KEYS:
            break
        try:
            rusage[key] = int(value) if key in _RUSAGE_INT_KEYS else float(value)
        except ValueError:
            if value.lower().lstrip("+-") in _NOT_FINITE:
                return None  # UX-1682: as a non-finite second is
            garbled = True
        remaining = candidate
    if garbled:
        rusage = {}  # the command ran; what it used is not known

    cmd = remaining[4:] if remaining.startswith("cmd=") else ""
    return event, fields, element, invocation, rusage, source, exit_status, cmd, jsauth, framing


_NOT_FINITE = frozenset({"nan", "inf", "infinity"})
#: The head's word-valued keys: the spine's `src`/`exit`, UX-1542's `jsauth`, UX-1554's `argv`, UX-1864's `start`,
#: UX-3084's `sched`, UX-4463's `of`.
_HEAD_WORDS = frozenset({"src", "exit", "jsauth", "argv", "start", "sched", "of"})


def _parse_event_head_fast(line: str):
    """`_parse_event_head` for the canonical shape - `pid ppid ts
    [element] [inv] known-keys cmd=` - in one split; None hands the line
    to the general parser, which then decides (UX-1240)."""
    head, sep, cmd = line.partition(" cmd=")
    if not sep:
        return None
    tokens = head.split(" ")
    if len(tokens) < 4:
        return None
    event, pid, ppid, ts = tokens[0], tokens[1], tokens[2], tokens[3]
    if not (pid.startswith("pid=") and ppid.startswith("ppid=") and ts.startswith("ts=")):
        return None
    fields = {"pid": pid[4:], "ppid": ppid[5:], "ts": ts[3:]}
    at = 4
    element = "unknown"
    if at < len(tokens) and tokens[at].startswith("element="):
        element = tokens[at][8:]
        at += 1
    invocation = None
    if at < len(tokens) and tokens[at].startswith("inv="):
        raw = tokens[at][4:]
        invocation = None if raw == "none" else raw
        at += 1
    rusage: dict[str, float] = {}
    named = fields  # `start` (UX-1864) and `of` (UX-4463) stay in `fields`; the other words are popped
    for token in tokens[at:]:
        key, _, value = token.partition("=")
        if key in _HEAD_WORDS:
            named[key] = value
        elif key in _RUSAGE_INT_KEYS or key in _RUSAGE_KEYS:
            try:
                rusage[key] = int(value) if key in _RUSAGE_INT_KEYS else float(value)
            except ValueError:
                return None
        else:
            return None
    source, exit_status = named.pop("src", "hook"), named.pop("exit", None)
    jsauth, framing = named.pop("jsauth", None), named.pop("argv", None)
    named.pop("sched", None)
    return event, fields, element, invocation, rusage, source, exit_status, cmd, jsauth, framing


def _start_word(fields: dict) -> dict:
    """UX-1864: `{"start": N}` off the head, or nothing when absent or malformed - unknown, never 0."""
    start = fields.get("start", "")
    return {"start": int(start)} if start.isascii() and start.isdigit() else {}


def _spaced_words(cmd: str, framing) -> Optional[list]:
    """UX-1771: a framed argv whose word holds whitespace, decoded; the display string loses that boundary."""
    if framing not in pool_escapes.FRAMED or "\\" not in cmd:
        return None
    decoded = pool_escapes.words(cmd, framing)
    return decoded if any(len(word.split()) != 1 for word in decoded) else None


def _is_a_stub(line: str, *heads: str) -> bool:
    """What is left of a `heads` record cut anywhere, its first word included."""
    return bool(line) and any(line.startswith(head) or head.startswith(line) for head in heads)


_HEADS = ("START ", "END ", "OPENS ")
#: where a second ` pid=` may start: past `OPENS pid=`'s own, the longest head's
_PAST_HEAD = 6
_STUB_RE = re.compile("(?:START|END|OPENS) |(?:S(?:T(?:A(?:RT?)?)?)?|E(?:ND?)?|O(?:P(?:E(?:NS?)?)?)?)$")


def _hides_a_cut(prefix: str) -> bool:
    """Whether a cut line holds a second one, too short to be named: `/aOPENS pid=3 ele`, before a whole append."""
    return _STUB_RE.search(prefix, 1) is not None


def _last_record(line: str) -> tuple[str, int]:
    """UX-1610: the record a line ends in, and how many cut START/ENDs it ran on from.

    A path's or an OPENS header's cut is `OpensReader`'s to count."""
    cut = 0
    if line.find(" pid=", _PAST_HEAD) < 0 and line.startswith(_HEADS):  # both loops ask it before the call (UX-3780)
        return line, cut
    while (at := _spliced_at(line)) >= 0:
        cut += line[:1] != "/" and not _is_a_stub(line[:at], "OPENS ")
        line = line[at:]
    return line, cut


#: UX-1682: a second past this is no 64-bit nanosecond count, and `round(x * 1e9)` of inf or nan raises.
_SECONDS_MAX = 2**63 / 1e9
_SECONDS_HALF = _SECONDS_MAX / 2
#: UX-1682: an integer field past this leaves 64 bits once scaled to bytes.
_INT_MAX = 2**63 // _IO_BLOCK_BYTES


def _in_range(record: dict, rusage: dict) -> bool:
    """UX-1682: whether every number of one line can be summed; `nan` fails every comparison."""
    if not (abs(record["ts"]) < _SECONDS_HALF and abs(record["pid"]) < _INT_MAX and abs(record["ppid"]) < _INT_MAX):
        return False
    if not abs(record.get("start", 0)) < _INT_MAX:
        return False
    fits = True
    for key, value in rusage.items():  # UX-3780: a plain loop; this runs per event
        fits &= abs(value) < (_INT_MAX if key in _RUSAGE_INT_KEYS else _SECONDS_HALF)
    return fits


def stream_trace_events(lines, total_lines: Optional[int] = None, counts: Optional[dict] = None, heads=None):
    """Each trace event as it is parsed, holding none of them.

    `UX-297`'s open half. The measured floor of an extraction was the
    event list itself, not the fold beside it - on a 200,000-process
    trace, 400,000 event dicts are **212.6 MB** of a 340.8 MB peak, and
    pairing them added 1.2 MB net because the records replaced the
    events as they drained. Nothing needed the list; `pair_events`
    needed *order*, which is the next function's problem and not this
    one's. `heads` (UX-3781) is called with each head as parsed.
    """
    unreadable = 0  # UX-1682: START/END lines dropped, `counts["unreadable"]` at the end
    # UX-183: a 200k-process trace holds `Analyzing the captured trace...`
    # for minutes. The line count is not known in advance without a
    # second pass over the file, so this counts up rather than toward a
    # total - which is what the user needs anyway: evidence of motion.
    tick = progress.ticker("parsing trace", total=total_lines)
    ended = hasattr(lines, "readline")  # UX-1564: a file's lines carry their newline; split lines do not
    for index, line in enumerate(lines):
        if not index % 5000:
            tick.step(index)
        if line[:1] == "/" and " pid=" not in line:
            continue  # an opened path: most of a large log's lines
        if line.find(" pid=", _PAST_HEAD) >= 0 or not line.startswith(_HEADS):
            line, cut = _last_record(line)
            unreadable += cut
        stripped = line.rstrip("\r\n")
        if len(stripped) != len(line):
            ended = True
        elif ended:
            unreadable += _is_a_stub(line, "START ", "END ")
            continue  # the hook ends every record with one newline: a record without one was cut short
        line = stripped
        if not line or not (line.startswith("START ") or line.startswith("END ")):
            continue
        head = _parse_event_head_fast(line) or _parse_event_head(line)
        if head is None:
            unreadable += 1
            continue
        if heads is not None:
            heads(head)
        event, fields, element, invocation, rusage, source, exit_status, cmd, _jsauth, framing = head
        argv_words = _spaced_words(cmd, framing)
        if framing is not None:
            cmd = pool_escapes.display(cmd, framing)
        # UX-1240: a record lives until the sort; its repeated strings are shared.
        element = sys.intern(element)
        if invocation is not None:
            invocation = sys.intern(invocation)
        source = sys.intern(source)
        if exit_status is not None:
            exit_status = sys.intern(exit_status)
        try:
            record = {
                "event": event,
                "pid": int(fields["pid"]),
                "ppid": int(fields["ppid"]),
                "ts": float(fields["ts"]),
                "element": element,
                "invocation": invocation,
                "cmd": cmd,
                # UX-106: which mechanism saw this process. Defaults to
                # `hook` so every capture taken before the spine existed
                # keeps one honest answer rather than None.
                "src": source,
                # UX-1573: its input path may be the part cut.
                **({"argv_cut": True} if framing == "cut" else {}),
                **({"argv_words": argv_words} if argv_words else {}),
                **_start_word(fields),
                **_sched_fields(rusage),
                **({"of": int(fields["of"])} if source == _FORK_SRC else {}),
            }
        except (KeyError, ValueError):
            unreadable += 1
            continue
        if not _in_range(record, rusage):
            unreadable += 1
            continue
        # Only attach when every field of a pair is present: a partial
        # set would be reported as if complete.
        if {"utime", "stime"} <= rusage.keys():
            record["cpu_us"] = int(round((rusage["utime"] + rusage["stime"]) * 1e6))
        # UX-63: a *peak*, carried through unchanged. Deliberately not
        # summed anywhere: two processes each peaking at 500 MB at
        # different moments never used 1 GB together, and adding them
        # would manufacture a concurrent total nothing measured.
        if "maxrss_kb" in rusage:
            record["max_rss_kb"] = rusage["maxrss_kb"]
        if "cmaxrss_kb" in rusage:
            record["children_max_rss_kb"] = rusage["cmaxrss_kb"]
        # UX-106: the spine reads this from the kernel's own exit-stop
        # message, so a process killed by a signal is distinguishable
        # from one that returned that number. The hook has no equivalent
        # - its destructor runs before the process has a status, and not
        # at all when one is killed.
        if exit_status is not None:
            record["exit_status"] = exit_status
        if {"cutime", "cstime"} <= rusage.keys():
            record["children_cpu_us"] = int(round((rusage["cutime"] + rusage["cstime"]) * 1e6))
        # `UX-379`: the three axes the same struct was already carrying.
        # Attached field by field rather than as a set, because a hook
        # built before this wrote none of them and one built after
        # writes all six - and a record with some is a record from a
        # capture that ran out of line buffer, which is a fact to keep
        # rather than a set to discard.
        if "inblock" in rusage:
            record["read_bytes"] = rusage["inblock"] * _IO_BLOCK_BYTES
        if "oublock" in rusage:
            record["written_bytes"] = rusage["oublock"] * _IO_BLOCK_BYTES
        for key, field in (
            ("majflt", "major_faults"),
            ("minflt", "minor_faults"),
            ("nvcsw", "voluntary_switches"),
            ("nivcsw", "involuntary_switches"),
        ):
            if key in rusage:
                record[field] = rusage[key]
        yield record
    if counts is not None:
        counts["unreadable"] = counts.get("unreadable", 0) + unreadable
    tick.done()


#: UX-1658: `bga-token`'s END for a child it reaped, which wrote none itself (`_exit`, a signal).
_REAP_SRC = "reap"
#: UX-1861: `bga-token`'s END for its own pid, the wrapper whose START exec'd into it.
_SELF_SRC = "self"
_CLOSER_SRCS = (_REAP_SRC, _SELF_SRC)
#: UX-4321: the hook's END of a process that leaves by `_exit` beside other threads: a reading, for one of them may exec yet.
_LEAVE_SRC = "leave"
#: UX-4463: the hook's END of a shell's fork that ran no program of its own; `of=` and `start=` name the process it was forked from.
_FORK_SRC = "fork"


def _end_fields(record: dict, ev: dict) -> None:
    """The END's pressure and scheduler fields, its status and, for a reaper's END, its source onto `record`."""
    for field in (*_PRESSURE_FIELDS, *_SCHED_FIELDS):
        if field in ev:
            record[field] = ev[field]
    # UX-106: the spine and a reaper have a status; the hook's destructor runs before one exists, and not at all when killed.
    if "exit_status" in ev:
        record["exit_status"] = ev["exit_status"]
    if ev.get("src") in _CLOSER_SRCS:
        record["end_source"] = ev["src"]


def _closes(start_ev: dict, end_ev: dict) -> bool:
    """UX-1864: whether `end_ev` ends the process `start_ev` began - one start when both carry one, else a closer's ppid."""
    began, ended = start_ev.get("start"), end_ev.get("start")
    if began is not None and ended is not None:
        if began != ended:
            return False
        if end_ev.get("src") == _SELF_SRC:
            return True  # UX-1861: a reparented token keeps its start, not its ppid
    return end_ev.get("src") not in _CLOSER_SRCS or start_ev.get("ppid") == end_ev.get("ppid")


def _splits(open_ev: dict, start_ev: dict) -> bool:
    """UX-1864: a START another process's - its start differs, or, unknown on either side, its ppid (UX-133)."""
    began, now = open_ev.get("start"), start_ev.get("start")
    if began is not None and now is not None:
        return began != now  # a parent's death between execs changes the ppid, never the start
    return open_ev.get("ppid") != start_ev.get("ppid")


def _pair_key(ev: dict) -> tuple[str, int, str]:
    """What makes two records the same process's, for pairing.

    The sandbox (UX-56/UX-61) rather than the element, because pids are
    namespaced per sandbox and a build-root override collapses every
    element to one name; and the mechanism (UX-107), because with the
    spine running each process writes a START and an END from *each*
    stream and a shared key pops one stream's START for the other's END.
    """
    src = ev.get("src", "hook")
    return (ev.get("invocation") or ev["element"], ev["pid"], "hook" if src == _LEAVE_SRC else src)


class FirstStarts:
    """UX-3770: when each element's first process began, by the kernel's start time and not by when its line was written.

    `start=` counts ticks on another clock. The two differ by a constant, which is what a line written at once shows:
    the least difference of its first STARTs. Only the first, for a suspend stops one clock and not the other."""

    FIRST_S = 5.0

    def __init__(self):
        self._seen: dict[str, list] = {}  # element -> [the first start, the least ts - start, its first line's ts], s

    def watch(self, events):
        for ev in events:
            if ev["event"] == "START" and "start" in ev:
                start = ev["start"] / 100
                seen = self._seen.setdefault(ev["element"], [start, ev["ts"] - start, ev["ts"]])
                if ev["ts"] <= seen[2] + self.FIRST_S:
                    seen[0], seen[1] = min(seen[0], start), min(seen[1], ev["ts"] - start)
            yield ev

    def of(self, element: str, earliest: float) -> float:
        """`earliest`, the first line's own instant, or the start where that is more than its 10 ms tick before it."""
        start, apart, _ = self._seen.get(element, (float("inf"), 0.0, 0.0))
        return start + apart if start + apart < earliest - 0.01 else earliest


def count_unmatched_ends(events: list[dict]) -> dict[str, int]:
    """ENDs with no START to pair with, split by what they can support.

    `UX-123` counted these as one number and called all of them
    "fork-without-exec children". `UX-133` found that wrong twice over:

    - **Under-counted.** `seen_start` was never cleared, so a pid that
      exec'd, exited, and was then reused by a fork-only child had its
      END matched against the *first* process's START and went
      uncounted. The set now tracks whether a START is currently open,
      exactly as `pair_events` does, so a reused pid is a fresh question.
    - **Mislabelled.** Only the **spine** can produce a fork-only exit:
      `PTRACE_EVENT_EXIT` fires for every tracee whether or not it
      exec'd. The hook is loaded *by* the dynamic linker at exec, so a
      hook END with no START is not a fork-only child at all - it is a
      truncated log, or a START lost to a full buffer. Rendering it as
      "fork-without-exec children, wearing their parent's command line"
      states something that record cannot support.

    Returns `{"fork_only": N, "unmatched": M}` - the first countable, the
    second an honest "we have an exit and no beginning for it".
    """
    open_now: dict = {}  # key -> its last START
    counts = {"fork_only": 0, "unmatched": 0}
    for ev in sorted(events, key=lambda e: e["ts"]):
        if ev.get("src") == _FORK_SRC:
            continue  # UX-4463: it never had a START
        key = _pair_key(ev)
        if ev["event"] == "START":
            open_now[key] = ev
        elif ev["event"] == "END":
            if ev.get("src") in _CLOSER_SRCS:
                hooked = key[:2] + ("hook",)
                if hooked in open_now and _closes(open_now[hooked], ev):
                    del open_now[hooked]  # UX-1658: closes its own child's START, never unmatched
            elif key in open_now and _closes(open_now[key], ev):
                if ev.get("src") != _LEAVE_SRC:  # a reaper's END may follow, or the START of a thread's exec
                    del open_now[key]
            elif ev.get("src") == "spine":
                counts["fork_only"] += 1
            else:
                counts["unmatched"] += 1
    return counts


def count_fork_only_exits(events: list[dict]) -> int:
    """`UX-123`'s name, kept for its callers; the spine half of the pair
    above. See `count_unmatched_ends` for why the two are not one number.
    """
    return count_unmatched_ends(events)["fork_only"]


def _drain(events: list[dict]):
    """Yield each event and drop the list's own reference to it.

    `UX-169`. Iterating a list and clearing it afterwards keeps every
    event alive until the last record is built; releasing each slot as
    it is read means the two lists never both hold 400,000 dicts.
    """
    for index, event in enumerate(events):
        events[index] = None
        yield event
    del events[:]


def pair_events(events: list[dict], consume: bool = False) -> list[dict]:
    """Pair each START with its own process's END, FIFO per `(element,
    pid)` - correct as long as one pid's own lifetime doesn't overlap a
    later reused instance of the same pid *within the same element's own
    sandbox* (true for bwrap's own `--unshare-pid` namespace: a pid is
    only reused after its holder has actually exited).

    Keying on pid alone (UX-11's original single-element design) is
    unsound once a trace spans multiple elements (UX-23): each element
    gets its own independent `--unshare-pid` namespace, so the *same*
    small pid number (e.g. 2, 24, 27 - the low numbers a fresh PID
    namespace always starts from) recurs across every element's own
    sandbox and refers to a *different* real process each time. Pairing
    by pid alone would silently cross-pair a START in one element with
    an END from a different one whenever their real lifetimes overlap -
    a real correctness bug that stayed latent in UX-11's own
    single-element-focused testing and only became visible once
    multi-element traces needed to be trusted per-element (this task).

    A START with no matching END (killed by a signal, or still running
    when the trace was captured) is reported "open" with
    duration_us=None rather than a fabricated duration.

    `consume=True` (`UX-169`) sorts `events` in place and empties it as
    it goes, so an event is freed as soon as its record exists instead
    of the whole event list living alongside the whole record list. It
    is destructive, which is why it is opt-in: only the analysis path,
    which drops its reference immediately afterwards, asks for it.
    Measured on a 400k-process trace: 479 MB peak against 545 MB before,
    and the record list is unchanged either way.

    `UX-297`: the algorithm is `stream_records` now, and this is it
    sorted - both the events going in (which is what makes this
    function's answer byte-identical to what it always was) and the
    records coming out. The streaming callers skip the first sort; see
    that function for the ordering property they rely on and the
    measurement behind it."""
    if consume:
        events.sort(key=lambda e: e["ts"])
        ordered = _drain(events)
    else:
        ordered = sorted(events, key=lambda e: e["ts"])
    return sorted(stream_records(ordered), key=lambda r: r["start_ts"])


#: UX-1432: an open record sorts after every closed one at its start, as the serial pass yielded it.
_OPEN_AT = 1 << 62

#: UX-1432: below this many bytes of log a worker's start-up costs more than its share.
PARALLEL_PARSE_MIN_BYTES = 64 * 1024 * 1024
PARALLEL_PARSE_MAX_WORKERS = 8


#: UX-3780: the hook's own head, which every shard routes by; any other line takes `_sandbox_of`'s general read.
_ROUTED_HEAD = re.compile(r"(?:START|END) pid=[^ ]* ppid=[^ ]* ts=[^ ]* element=[^ ]* inv=([^ ]*) ").match


def _sandbox_of(line: str) -> Optional[str]:
    """The `inv=` sandbox `_parse_event_head` reads off a START/END line: the token after `ts=` or `element=`."""
    if head := _ROUTED_HEAD(line):
        return None if head[1] == "none" else head[1]
    cut = line.find(" cmd=")
    at = line.find(" inv=", 0, cut if cut >= 0 else len(line))
    if at < 0:
        return None
    spaces = line.count(" ", 0, at)  # 3: after `ts=`; 4: after `element=`
    if spaces != 3 and not (spaces == 4 and line.startswith("element=", line.rfind(" ", 0, at) + 1)):
        return None
    end = line.find(" ", at + 1)
    if end < 0:  # the parser takes the token only with a space after it
        return None
    raw = line[at + 5 : end]
    return None if raw == "none" else raw


@functools.lru_cache(maxsize=65536)
def _shard_of_sandbox(sandbox: Optional[str], shards: int) -> int:
    return 0 if sandbox is None else zlib.crc32(sandbox.encode("utf-8", "surrogatepass")) % shards


def _route(line: str, shards: int) -> int:
    """UX-1439: a process's shard is its sandbox's, so a ppid chain is shard-local; no sandbox is shard 0.

    A record with no sandbox pairs and joins on its element, across elements, so they all stay together."""
    return _shard_of_sandbox(_sandbox_of(line), shards) if shards > 1 else 0


def _ranked(records, positions: array.array, born: dict, taken: JobserverReads):
    """UX-1440: `records` passed through, each added to `taken` with its rank in the serial yield order."""
    for record in records:
        place = positions[-1]  # `stream_records` appends it just before it yields
        if place < _OPEN_AT:
            rank = place  # the END's (or the reusing START's) line
        else:  # the open ones come after, by their key's first START, then their own
            key = (record.get("invocation") or record["element"], record["pid"], record.get("src", "hook"))
            rank = ((_OPEN_AT + born[key]) << 40) | (place - _OPEN_AT)
        taken.add(record, rank)
        yield record


def shard_records(
    raw_log_path: str,
    shard: int = 0,
    shards: int = 1,
    join: bool = True,
    reads: bool = False,
    windows: Optional[dict] = None,
    escapes: Optional[tuple] = None,
) -> tuple:
    """UX-1432: one shard's process records, paired, joined and packed, with each entry's global order key.

    Every shard reads the whole log and parses only its own sandboxes (`_route`), so pairing and the
    merge plan (keyed on sandbox and pid, UX-1436) within a shard are over the log. Returns
    `(PackedRecords.joined(), its sandbox durations, counts, events)`; `join=False`, for one shard
    nothing correlates, `(PackedRecords, None, counts, events)`.
    `reads` (UX-1440) appends a fifth, the shard's `JobserverReads`, taken from the unjoined records.
    `windows` (UX-3200): `split_shared_pids`', by which an event takes its own sandbox; a pid's all route to one shard.
    `escapes` (UX-3781): the ledger's path and the ceiling, for the pool escapes to be read off the same lines.
    """
    counts = {"fork_only": 0, "unmatched": 0, "unreadable": 0}
    positions = array.array("Q")
    at = [0]
    parsed = [0]

    born: dict = {}  # a key's first START line: the order `stream_records` yields the still-open ones in
    taken = JobserverReads()
    number = [0]  # the hook's START and END lines so far, every shard's
    if reads and escapes is not None:
        taken.escapes = escape_fold(escapes[0], escapes[1], shard, shards)

    def headed(head):
        feed_escapes(taken.escapes, head, number[0])

    def routed(handle):
        for index, line in enumerate(handle):
            if line[:1] == "/" and " pid=" not in line:
                continue  # an opened path: most of a large log's lines
            if line.find(" pid=", _PAST_HEAD) >= 0 or not line.startswith(_HEADS):
                line, cut = _last_record(line)
                counts["unreadable"] += cut if shard == 0 else 0  # every shard reads this line
            if line[-1:] != "\n":
                counts["unreadable"] += shard == 0 and _is_a_stub(line, "START ", "END ")
                continue  # UX-1564: a record without its newline was cut short
            if not line.startswith(("START ", "END ")):
                continue
            number[0] += not _is_no_hooks_step(line)
            line = taken.name(line) if reads else line
            if shards > 1 and _route(line, shards) != shard:
                continue
            at[0] = index
            yield line

    def tagged(events):
        for event in events:
            event["_at"] = at[0]
            parsed[0] += 1
            if windows:
                event["invocation"] = own_sandbox(windows, event["invocation"], event["ts"])
            if reads and event["event"] == "START":
                born.setdefault(_pair_key(event), at[0])
            yield event

    with _open_maybe_gzipped(raw_log_path, "surrogateescape" if reads else "ignore") as handle:
        records = stream_records(
            tagged(stream_trace_events(routed(handle), counts=counts, heads=headed if taken.escapes else None)),
            counts,
            positions,
        )
        packed = PackedRecords.of(_ranked(records, positions, born, taken) if reads else records, positions)
    if taken.escapes is not None:
        taken.escapes.settle()
    extra = (taken,) if reads else ()
    if not join:  # one shard and no correlation: `merged()` streams the plan, no second store
        return (packed, None, counts, parsed[0], *extra)
    durations = _SandboxDurations()
    return (packed.joined(durations), durations, counts, parsed[0], *extra)


class _FoldShard:
    """UX-1439: one shard's two phases - A parses, pairs and joins; B folds once the parent sends `resolved`."""

    def __init__(
        self,
        raw_log_path: str,
        shard: int = 0,
        shards: int = 1,
        join: bool = True,
        reads: bool = False,
        windows: Optional[dict] = None,
        escapes: Optional[tuple] = None,
    ):
        self.path, self.shard, self.shards, self.join, self.reads = raw_log_path, shard, shards, join, reads
        self.windows, self.escapes = windows, escapes
        self.store: Optional[PackedRecords] = None

    def parse(self) -> tuple:
        """Phase A: `(sandbox durations, counts, events, records, *anything else the shard returns)`; the store
        stays here."""
        # the call as before when neither is asked for
        asked = {**({"reads": True} if self.reads else {}), **_asked(self.windows, self.escapes)}
        if self.shards > 1:
            self.store, durations, counts, parsed, *extra = shard_records(self.path, self.shard, self.shards, **asked)
        else:
            self.store, durations, counts, parsed, *extra = shard_records(self.path, join=self.join, **asked)
        return durations, counts, parsed, len(self.store or ()), *extra

    def fold(self, resolved: dict, aside: Optional[str] = None) -> "Plane2Fold":
        """Phase B: the store folded in its merged order, then `Plane2Fold.partial`; the store is released."""
        store, self.store = self.store, None
        if store is None:
            raise RuntimeError("phase B before phase A")
        fold = Plane2Fold(resolved=resolved)
        for record in store.merged():
            fold.add(record)
        return fold.partial(store.order_key if store._kind is not None else None, aside)


def _asked(windows: Optional[dict], escapes: Optional[tuple] = None) -> dict:
    """UX-3200, UX-3781: `windows` and `escapes` as a call's keywords, none where there is none."""
    return {**({"windows": windows} if windows else {}), **({"escapes": escapes} if escapes else {})}


def fold_shard(
    raw_log_path: str, shard: int, shards: int, resolved: dict, windows: Optional[dict] = None
) -> "Plane2Fold":
    """A shard whose worker failed in phase B, redone in process."""
    work = _FoldShard(raw_log_path, shard, shards, **_asked(windows))
    work.parse()
    return work.fold(resolved)


#: UX-1439: a fold worker's line on stdout once its phase-A pickle is written.
_PHASE_A_DONE = "bga-shard-parsed"


def _shard_main() -> None:
    """A worker: `argv` is the job (`fold`, `reads` or `opens`), the log, the shard, the shard count, the pickle, and
    the pickled `split_shared_pids` windows when a pid is shared.

    `fold` writes phase A's pickle, says so on stdout, then reads the path of `resolved` from stdin; `reads`
    (UX-1440) is `fold` with the shard's `JobserverReads` in phase A's pickle."""
    import pickle

    # INT stays blocked: a terminal's is the parent's to answer. The other two end us as any program, the parent dead or not.
    _signal.pthread_sigmask(_signal.SIG_UNBLOCK, (_signal.SIGHUP, _signal.SIGTERM))
    job, path, shard, shards, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
    asked: dict = {}
    if len(sys.argv) > 6:
        with open(sys.argv[6], "rb") as handle:
            asked = pickle.load(handle)  # our own parent's file
    if job == "opens":
        with _open_maybe_gzipped(path) as handle:
            result = read_opens(handle, asked.get("windows"))
    else:
        work = _FoldShard(path, shard, shards, reads=job == "reads", **asked)
        with open(out + ".a", "wb") as handle:
            pickle.dump(work.parse(), handle, protocol=pickle.HIGHEST_PROTOCOL)
        print(_PHASE_A_DONE, flush=True)
        shared = sys.stdin.readline().strip()
        if not shared:  # the parent gave up on this shard
            sys.exit(1)
        with open(shared, "rb") as handle:
            result = work.fold(pickle.load(handle), out)  # our own parent's file
    with open(out, "wb") as handle:
        pickle.dump(result, handle, protocol=pickle.HIGHEST_PROTOCOL)


@contextlib.contextmanager
def _signals_blocked():
    """A child starts with HUP, INT and TERM blocked; one that comes meanwhile is this process's at the end."""
    before = _signal.pthread_sigmask(_signal.SIG_BLOCK, ())
    try:  # a handler that raises does so from inside the next call, its signals blocked by then
        _signal.pthread_sigmask(_signal.SIG_BLOCK, (_signal.SIGHUP, _signal.SIGINT, _signal.SIGTERM))
        yield
    finally:
        _signal.pthread_sigmask(_signal.SIG_SETMASK, before)


class _Workers:
    """UX-1432: plain interpreters running `_shard_main`, their pickles beside the log.

    Not `multiprocessing`: spawn re-runs the caller's script, and fork copies UX-1430's thread.
    """

    def __init__(self, raw_log_path: str, windows: Optional[dict] = None, escapes: Optional[tuple] = None):
        self.path, self.asked = raw_log_path, _asked(windows, escapes)
        self._told: Optional[str] = None  # `asked`'s pickle, once a worker needs it
        try:  # beside the log, not in a /tmp that may be memory
            self._scratch = tempfile.TemporaryDirectory(
                prefix=".bga-shards-", dir=os.path.dirname(os.path.abspath(raw_log_path))
            )
        except OSError:
            self._scratch = tempfile.TemporaryDirectory(prefix="bga-shards-")
        self.module, root = _worker_module()
        self._env = dict(os.environ, BGA_NO_PROGRESS="1")
        self._env["PYTHONPATH"] = os.pathsep.join(filter(None, (root, self._env.get("PYTHONPATH"))))
        self._running: list = []

    def start(self, job: str, shard: int = 0, shards: int = 1):
        out = os.path.join(self._scratch.name, f"{job}-{shard}.pickle")
        code = f"from {self.module} import _shard_main; _shard_main()"
        argv = [sys.executable, "-P", "-c", code, job, self.path, str(shard), str(shards), out]
        pipes = {"stdin": subprocess.PIPE, "stdout": subprocess.PIPE, "text": True} if job != "opens" else {}
        try:
            if self.asked and self._told is None:
                self._told = self.share(self.asked, "asked")  # once: an earlier worker may be reading it
            argv += [self._told] if self._told else []
            with _signals_blocked():  # UX-3961: a terminal's Ctrl-C is ours to answer; `close` kills them
                proc = subprocess.Popen(argv, env=self._env, **pipes)
                self._running.append(proc)
        except OSError:  # EAGAIN at a process limit, or no room for the windows: the caller does this share itself
            return None
        return proc, out

    def inflate(self) -> Optional[str]:
        """The gzipped log inflated once into the scratch, for every reader; None when it cannot be."""
        plain = os.path.join(self._scratch.name, "plane2.log")
        try:
            with gzip.open(self.path, "rb") as source, open(plain, "wb") as out:
                shutil.copyfileobj(source, out, 1 << 20)
        except (OSError, EOFError, zlib.error):  # each reader inflates its own, as before
            with contextlib.suppress(OSError):
                os.remove(plain)
            return None
        self.path = plain
        return plain

    @staticmethod
    def parsed(started):
        """A fold worker's phase-A pickle, or None when it failed - the caller then parses that shard itself."""
        import pickle

        if started is None:
            return None
        proc, out = started
        for line in proc.stdout:
            if line.strip() == _PHASE_A_DONE:
                break
        else:
            return None
        proc.stdout.close()
        with open(out + ".a", "rb") as handle:
            result = pickle.load(handle)  # our own worker's file
        os.remove(out + ".a")
        return result

    def share(self, value, name: str = "resolved") -> str:
        """`value` pickled beside the shards, for every worker to read."""
        import pickle

        path = os.path.join(self._scratch.name, f"{name}.pickle")
        with open(path, "wb") as handle:
            pickle.dump(value, handle, protocol=pickle.HIGHEST_PROTOCOL)
        return path

    @staticmethod
    def send(started, path: str) -> None:
        """Phase B's go: the shared pickle's path on the worker's stdin. A dead worker fails its `result`."""
        proc = started[0]
        try:
            proc.stdin.write(path + "\n")
            proc.stdin.close()
        except OSError:
            pass

    @staticmethod
    def result(started):
        """The worker's pickle, or None when it failed - the caller then does the work itself."""
        import pickle

        if started is None:
            return None
        proc, out = started
        if proc.wait() != 0 or not os.path.exists(out):
            return None
        with open(out, "rb") as handle:
            result = pickle.load(handle)  # our own worker's file
        os.remove(out)
        return result

    def close(self) -> None:
        for proc in self._running:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            for pipe in (proc.stdin, proc.stdout):
                if pipe is not None:
                    pipe.close()
        self._scratch.cleanup()


def _worker_module() -> tuple[str, str]:
    """This module's importable name and the directory that roots it: `tools.` in a checkout, `bga._tools.` installed."""
    spec = globals().get("__spec__")
    name = spec.name if spec is not None and spec.name != "__main__" else "tools.bst_native_build_tracer"
    root = os.path.dirname(os.path.abspath(__file__))
    for _ in range(name.count(".")):
        root = os.path.dirname(root)
    return name, root


#: Where the cgroup hierarchy is mounted, and the file naming this process's place in it.
CGROUP_ROOT = "/sys/fs/cgroup"
SELF_CGROUP = "/proc/self/cgroup"


def _quota_cores(directory: str, files: tuple[str, ...]) -> Optional[float]:
    """The CPUs one cgroup's quota allows, unrounded; `None` when it sets none."""
    words: list[str] = []
    try:
        for name in files:
            with open(os.path.join(directory, name)) as handle:
                words += handle.read().split()[: 3 - len(files)]
        quota, period = words[0], words[1]
        return None if quota in ("max", "-1") else int(quota) / int(period)
    except (OSError, ValueError, IndexError, ZeroDivisionError):
        return None


def _read_quota(directory: str, files: tuple[str, ...]) -> Optional[int]:
    """Whole CPUs one cgroup's quota allows, `None` when it sets none."""
    cores = _quota_cores(directory, files)
    return None if cores is None else max(1, int(cores))


def _cgroup_cpu_dirs(cgroup_root: str, self_cgroup: str) -> list[tuple[str, tuple[str, ...], str]]:
    """Each cpu cgroup directory on this process's path, leaf to the visible root, with its quota files and usage file."""
    try:
        with open(self_cgroup, encoding="utf-8") as handle:
            entries = [line.split(":", 2) for line in handle.read().splitlines() if line.count(":") >= 2]
    except OSError:
        return []
    found = []
    for _hier, controllers, path in entries:
        if controllers and "cpu" not in controllers.split(","):
            continue
        base = os.path.join(cgroup_root, controllers) if controllers else cgroup_root
        files = ("cpu.cfs_quota_us", "cpu.cfs_period_us") if controllers else ("cpu.max",)
        usage = "cpuacct.usage" if controllers else "cpu.stat"  # v1 needs cpuacct co-mounted with cpu
        names = path.strip("/").split("/") if path.strip("/") else []
        found += [(os.path.join(base, *names[:depth]), files, usage) for depth in range(len(names), -1, -1)]
    return found


def _cgroup_cpu_quotas(cgroup_root: str, self_cgroup: str) -> list[int]:
    """Each quota on this process's cgroup path, leaf to the visible root (v2 `cpu.max`, v1 `cfs_*`)."""
    quotas = (_read_quota(directory, files) for directory, files, _ in _cgroup_cpu_dirs(cgroup_root, self_cgroup))
    return [q for q in quotas if q is not None]


def _model_begin(args):
    """UX-2273: `(ModelRun, None)` for a modelled capture, `(None, reason)` when refused, `(None, None)` without the flag."""
    if not (args.model_manifest or args.model_no_hook):
        for dest in _MODELLED_OUTPUTS:  # outputs only: an input or a directory may carry any name
            name = getattr(args, dest, None)
            if isinstance(name, str) and _MODELLED_MARK in os.path.basename(name):
                return (
                    None,
                    f"{name!r} (--{dest.replace('_', '-')}) carries {_MODELLED_MARK!r}, a name only a modelled capture writes (--model-manifest)",
                )
        return None, None
    sensors = load_model_sensors()
    if not args.model_manifest:
        return None, "--model-no-hook needs --model-manifest"
    facts = {
        "output": args.output,
        "raw_log": args.raw_log,
        "wrapped_log": args.wrapped_log,
        "invocation_log": args.invocation_log,
        "cpu_samples": getattr(args, "cpu_samples", None),
        "argv_log": args.argv_log,
        "host_samples": getattr(args, "host_samples", None),
        "run_dir": args.run_dir,
        "json": args.json,
        "plan": args.plan,
        "no_hook": args.model_no_hook,
        "pool": args.jobserver_pool,
        "jobserver": args.jobserver,
    }
    try:
        refused = sensors.refusal(facts)
        if refused:
            return None, refused
        from .vcpu import readers

        model = sensors.replaced(sensors.load_manifest(args.model_manifest), readers.SITES)
    except sensors.ModelRefused as refusal:
        return None, str(refusal)
    if args.jobserver_capacity is not None and args.jobserver_capacity != model.cores:
        return (
            None,
            f"--jobserver-capacity {args.jobserver_capacity} is not the manifest's N ({model.cores}): the pool is N wide",
        )
    args.jobserver_capacity = model.cores  # the report names the pool's width, which is N
    model.no_hook = bool(args.model_no_hook)
    model.stamp["pool"] = args.jobserver_pool
    return model, None


@contextlib.contextmanager
def _model_sensors(model, bind_dir):
    """UX-2273: before the pool opens, verify the meter and bind its sampler; the host's reader returns after."""
    if model is None:
        yield
        return
    sensors = load_model_sensors()
    listener = None
    owner = capture_owner.current()
    owner.add(_signal.SIGQUIT)  # UX-2273: under a model it unwinds too, so the listener is dropped
    try:
        try:
            listener = sensors.verify(model.manifest, bind_dir)
        except sensors.ModelRefused as refusal:
            raise ModelRefusal(str(refusal)) from refusal
        bind_cpu_sampler(model.sampler)
        yield
    finally:
        try:
            bind_cpu_sampler(read_cpu_sample)
            if listener is not None:
                with teardown_signals():  # a second Ctrl-C waits for the drop
                    sensors.drop(model.manifest, listener)  # the meter's listener and its fd go with the capture
        finally:
            owner.drop(_signal.SIGQUIT)


def _mark_modelled(root, model):
    """UX-2273: under a model every file and link under `root` carries `.modelled.`, as every other modelled file does."""
    if model is None:
        return
    for here, dirs, files in os.walk(root):
        for name in files + [d for d in dirs if os.path.islink(os.path.join(here, d))]:
            if _MODELLED_MARK not in name:
                stem, ext = os.path.splitext(name)
                os.replace(os.path.join(here, name), os.path.join(here, f"{stem}.modelled{ext or '.out'}"))


def _farm_width(text: str) -> int:
    """UX-3182: `--jobserver-farm`: how many compiles the farm takes at once, 1 or more."""
    if not text.isascii() or not text.isdigit() or not 0 < int(text) <= 65536:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number of compiles from 1 to 65536")
    return int(text)


def _patch_flags(args, cmd: list) -> Optional[str]:
    """The refusal of a flag only a patched pool reads; a farm bst has none of is said once and dropped."""
    if args.bst_patch and args.jobserver_farm and (none := cache_servers.no_farm(args.project_dir, cmd)):
        print(none, file=sys.stderr)
        args.jobserver_farm = None
    if args.jobserver_slot_memory is not None and not args.bst_patch:
        return "--jobserver-slot-memory needs --bst-patch jobserver"  # UX-2667: no other pool reads it
    if args.jobserver_farm is not None and not args.bst_patch:
        return "--jobserver-farm needs --bst-patch jobserver"  # UX-3182: its hooks route the compiles
    return None


def _patch_preflight(args, cmd: list) -> tuple:
    farm = {"farm": True} if args.jobserver_farm else {}  # UX-3182: the farm's own sources are read with the flag alone
    return bst_patch_preflight(cmd, dict(os.environ), args.project_dir, **farm)


def _slot_bytes(text: str) -> int:
    """UX-2667: `--jobserver-slot-memory`'s GiB as bytes, above 0."""
    size = float(text) * (1 << 30)
    if not 1 <= size < float("inf"):
        raise argparse.ArgumentTypeError(f"{text} is not a size in GiB above 0")
    return int(size)


def _opening_share(model):
    """UX-2273: `opening_share()` on the meter's meminfo and cgroup files under the model."""
    if model is None:
        return opening_share()
    return opening_share(model.psi_paths["meminfo"], model.psi_paths["cgroup_root"], model.psi_paths["self_cgroup"])


def _dump_report(path, report, model, keep=False):
    """UX-2273: the report as it always was, or wrapped as a modelled capture."""
    if model is not None:
        from .vcpu import wrap

        report = wrap.document(path, report, model.final_stamp())
    _dump_whole(path, lambda handle: json.dump(report, handle, indent=2), keep)


def _report_kept(path: str, report: dict, model, again: bool = False) -> bool:
    """UX-1827: the report under its own name whole or not at all; a refused one is said, and the text still prints.
    `again`: the name holds this run's report already, so a refused rewrite leaves it."""
    try:
        _dump_report(path, report, model, again)
    except OSError as error:
        aside = capture_folder.aside_of(path)
        kept = f" An earlier capture's is at {aside}." if aside else ""
        print(f"Warning: the report could not be written to {path} ({error}).{kept}", file=sys.stderr)
        return False
    if os.path.isfile(path):
        capture_folder.drop(path)
    return True


def _dump_resource(output, report, model):
    """UX-296: the two capacity scalars beside the report; under the model a `.modelled.` sibling, wrapped."""
    from bga.run_store import RESOURCE_NAME, write_resource_profile

    if model is None:
        return write_resource_profile(os.path.join(os.path.dirname(os.path.abspath(output)), RESOURCE_NAME), report)
    from bga.correlate import resource_profile

    from .vcpu import wrap

    profile = resource_profile(report or {})
    if profile:
        wrap.write(f"{output}.{RESOURCE_NAME}", profile, model.final_stamp())
    return profile


def cpu_budget(
    cgroup_root: Optional[str] = None, self_cgroup: Optional[str] = None
) -> tuple[int, Optional[str], Optional[float]]:
    """UX-1936: `usable_cpus()`, plus the usage file and exact quota of the cgroup whose quota binds below the affinity."""
    try:
        cpus = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        cpus = os.cpu_count() or 1
    limits = []
    for directory, files, usage in _cgroup_cpu_dirs(cgroup_root or CGROUP_ROOT, self_cgroup or SELF_CGROUP):
        cores = _quota_cores(directory, files)
        if cores is not None:
            limits.append((cores, os.path.join(directory, usage)))
    if not limits or min(limits)[0] >= cpus:  # the exact quota binds, even under one CPU
        return max(1, cpus), None, None
    cores, usage = min(limits)
    return max(1, int(cores)), (usage if os.path.isfile(usage) else None), cores


def usable_cpus(cgroup_root: Optional[str] = None, self_cgroup: Optional[str] = None) -> int:
    """The CPUs this process may run on: its affinity, then the tightest cgroup quota on its path."""
    try:
        cpus = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        cpus = os.cpu_count() or 1
    quotas = _cgroup_cpu_quotas(cgroup_root or CGROUP_ROOT, self_cgroup or SELF_CGROUP)
    return max(1, min([cpus, *quotas]))


def pool_capacity(requested: Optional[int]) -> int:
    """The dynamic pool's capacity: `--jobserver-capacity`, else `usable_cpus()`; the pool and the report both read this."""
    return requested if requested else usable_cpus()


def parallel_workers(raw_log_path: str) -> int:
    """How many shards: one below `PARALLEL_PARSE_MIN_BYTES` or on one usable CPU, else a CPU each up to the cap."""
    if os.path.getsize(raw_log_path) < PARALLEL_PARSE_MIN_BYTES:
        return 1
    workers = min(usable_cpus(), PARALLEL_PARSE_MAX_WORKERS)
    if workers > 1 and sampled_shard_share(raw_log_path, workers) > PARALLEL_PARSE_MAX_SHARE:
        return 1  # UX-1439: one sandbox's work does not spread over sandbox shards
    return workers


#: UX-1439: a shard holding more than this share of the processes ends after the serial pass would.
PARALLEL_PARSE_MAX_SHARE = 2 / 3
_SAMPLE_WINDOWS, _SAMPLE_BYTES = 64, 64 * 1024


def sampled_shard_share(raw_log_path: str, shards: int) -> float:
    """The largest sandbox shard's share of the START lines in evenly spaced windows; 0.0 gzipped or with none."""
    size, counts = os.path.getsize(raw_log_path), [0] * shards
    with open(raw_log_path, "rb") as handle:
        if handle.read(2) == b"\x1f\x8b":
            return 0.0  # no cheap seek into a gzip stream: `load_and_summarize` inflates it, then asks again
        whole = size <= _SAMPLE_WINDOWS * _SAMPLE_BYTES
        for window in range(1 if whole else _SAMPLE_WINDOWS):
            handle.seek(0 if whole else size * window // _SAMPLE_WINDOWS)
            lines = handle.read(size if whole else _SAMPLE_BYTES).split(b"\n")
            for raw in lines if whole else lines[1:-1]:  # a window's cut lines are not lines
                if raw.startswith(b"START "):
                    counts[_route(raw.decode("utf-8", "ignore") + "\n", shards)] += 1
    total = sum(counts)
    return max(counts) / total if total else 0.0


class FoldShards:
    """UX-1439: phase A's result - per shard `(shard, worker, local)`: a worker waiting for `resolved`, or a
    `_FoldShard` parsed in process - and the shards' merged sandbox durations."""

    def __init__(
        self,
        raw_log_path: str,
        shards: list,
        durations: Optional["_SandboxDurations"],
        pool=None,
        extras=(),
        windows: Optional[dict] = None,
    ):
        self.path, self.windows = raw_log_path, windows
        self.shards = shards
        self.durations = durations
        self.pool = pool
        self.extras = list(extras)  # per shard, what phase A returned past its four

    @property
    def reads(self) -> Optional[JobserverReads]:
        """UX-1440: the shards' `JobserverReads` merged - each phase A's fifth - or None when none took them."""
        taken = [extra[0] for extra in self.extras if extra]
        if not taken:
            return None
        merged = JobserverReads()
        for part in taken:
            merged.merge(part)
        return merged

    def fold(self, resolved: dict) -> Iterator["Plane2Fold"]:
        """Phase B: `resolved` sent to every worker, the in-process shards folded meanwhile, the partials in shard order."""
        shards, self.shards, pool = self.shards, [], self.pool
        waiting = [worker for _shard, worker, _local in shards if worker is not None]
        if waiting and pool is not None:
            try:
                shared = pool.share(resolved)
            except OSError:  # unpublished: an empty path releases each worker, and its shard is redone here
                shared = ""
            for worker in waiting:
                pool.send(worker, shared)
        local = {shard: work.fold(resolved) for shard, _worker, work in shards if work is not None}
        tick = progress.ticker("folding trace shards", total=len(shards))
        in_workers = 0
        for done, (shard, worker, _work) in enumerate(shards, 1):
            partial = local.pop(shard) if worker is None or pool is None else pool.result(worker)
            in_workers += partial is not None and worker is not None
            if partial is None:  # the worker failed in phase B
                partial = fold_shard(self.path, shard, len(shards), resolved, **_asked(self.windows))
            yield partial
            del partial
            tick.step(done)
        tick.done()
        progress.part_note(workers=max(1, in_workers))


def parse_records(
    raw_log_path: str,
    workers: int = 1,
    pool: Optional[_Workers] = None,
    correlating: bool = True,
    reads: bool = False,
    windows: Optional[dict] = None,
    escapes: Optional[tuple] = None,
) -> tuple:
    """Phase A over the whole log, in `workers` sandbox shards from `pool` when there are several.

    Returns `(FoldShards, counts, events)`; one shard not `correlating` carries no durations.
    `reads` (UX-1440) has each shard take the jobserver's reads in phase A; they are `FoldShards.reads`.
    """
    if workers <= 1 or pool is None:
        return _one_shard(raw_log_path, correlating, reads, windows, escapes)
    started = [pool.start("reads" if reads else "fold", shard, workers) for shard in range(workers)]
    if all(job is None for job in started):  # every launch refused: one pass, not one per shard
        progress.part_note(workers=1)  # one in-process pass is what ran
        return _one_shard(raw_log_path, correlating, reads, windows, escapes)
    tick = progress.ticker("parsing trace shards", total=workers)
    shards, durations, counts, parsed, sizes = (
        [],
        _SandboxDurations(),
        {"fork_only": 0, "unmatched": 0, "unreadable": 0},
        0,
        [],
    )
    extras, ran = [], 0
    for done, (shard, job) in enumerate(zip(range(workers), started), 1):
        result, local = pool.parsed(job), None
        ran += result is not None
        if result is None:
            job, local = None, _FoldShard(raw_log_path, shard, workers, reads=reads, windows=windows, escapes=escapes)
            result = local.parse()
        part_durations, part_counts, part_parsed, size, *extra = result
        extras.append(extra)
        tick.step(done)
        sizes.append(size)
        shards.append((shard, job, local))
        durations.merge(part_durations)
        for key in counts:
            counts[key] += part_counts[key]
        parsed += part_parsed
    tick.done()
    # The workers that parsed, as `fold` counts them; a refused or failed shard was this process's.
    progress.part_note(workers=max(1, ran), shard_records_max_share=round(max(sizes) / max(sum(sizes), 1), 4))
    return FoldShards(raw_log_path, shards, durations, pool, extras, windows), counts, parsed


def _one_shard(
    raw_log_path: str,
    correlating: bool,
    reads: bool = False,
    windows: Optional[dict] = None,
    escapes: Optional[tuple] = None,
) -> tuple:
    local = _FoldShard(raw_log_path, join=correlating, reads=reads, windows=windows, escapes=escapes)
    durations, counts, parsed, _size, *extra = local.parse()
    return FoldShards(raw_log_path, [(0, None, local)], durations, extras=[extra], windows=windows), counts, parsed


def _correlates(invocation_log_path: Optional[str], plane1_log_path: Optional[str]) -> bool:
    """UX-64: whether the report correlates sandboxes, and so reads their durations."""
    return bool(invocation_log_path and os.path.exists(invocation_log_path) and plane1_log_path)


def stream_records(events, counts: Optional[dict[str, int]] = None, positions: Optional[array.array] = None):
    """`pair_events`, as the single pass it can be.

    Yields each record when its END arrives, then the open ones - so a
    caller that folds as it reads never holds the record list either.
    Holds only the processes currently open, which is a build's
    concurrency rather than its size.

    **Why no sort.** Pairing needs one property: that a key's own events
    arrive in order. A global sort is far stronger, and it is what
    forced the event list to exist. A *key* is one process seen through
    one mechanism (`_pair_key`), and one process's own START and END are
    written by one writer in that order - the hook writes both from the
    traced process itself, the spine writes both from the single
    supervisor. Concurrent writers interleave *across* keys, which is
    what breaks the global order and not this one.

    Measured on the two real captures in this repository:

    ```text
                          events   keys   global inv.   per-key inv.
    examples/01 raw           64     40             0              0
    examples/06 plane2.gz   1485    813             2              0
    ```

    `examples/06` is the case: the file is **not** globally ordered and
    **is** per-key ordered, so the weaker property is the one that
    actually holds. `test_the_pairing_pass_streams.py` asserts the two
    entry points agree record-for-record on both, and on a generated
    trace whose global order is deliberately shuffled.

    `counts` is filled as the stream runs with the same keys
    `count_unmatched_ends` returns. It is an argument rather than a
    second walk because after this pass the events are gone - and
    because the open-set it needs is the one this loop already keeps.
    """
    open_by_key: dict[tuple[str, int, str], list[dict]] = {}
    readings: dict[tuple[str, int, str], dict] = {}  # UX-4321: the last START's, of a process that said it leaves
    forks = _Forks()
    if counts is not None:
        counts.setdefault("fork_only", 0)
        counts.setdefault("unmatched", 0)
    # UX-183: the second half of the same wait. A 200k-process trace pairs
    # for as long as it parses, and both sit behind one phase line.
    # The stream yields lazily on purpose, so there is no length to count
    # toward - the ticker then counts up, which is the same signal.
    pair_tick = progress.ticker("pairing processes", total=None)
    for index, ev in enumerate(events, 1):
        if not index % 5000:
            pair_tick.step(index)
        # UX-61: the sandbox id, when the capture has one, is the correct
        # disambiguator - not the element name. Pids are namespaced *per
        # sandbox*, so they collide freely across sandboxes, and keying on
        # the element only separates them while the element name is
        # per-element. Under a build-root override every process shares
        # one name (UX-56), so a START in one sandbox pairs with an END in
        # another: on a real collapsed capture, 822 records over 113
        # distinct pids, "durations" of 23s inside a 30s build, and a
        # max_concurrency of 34 on a 4-core `--builders 4` run. The real
        # freedesktop-sdk capture reported 5,268.
        # UX-107: and the *mechanism*, because with the spine running each
        # process writes a START and an END from each stream. Without
        # `src` in the key the FIFO pops the spine's START for the hook's
        # END and vice versa: on a real dual-stream capture of
        # `examples/07` every "spine" record carried the hook's
        # microsecond rusage and every "hook" record carried the spine's
        # tick-quantized one - pid 9's cc1plus reported utime 0.013204
        # under `src=spine`, a resolution /proc cannot produce. The
        # process count and the coverage classes both survive that
        # crossing intact, which is why it has to be keyed out rather
        # than checked for.
        key = _pair_key(ev)
        if key[2] == _FORK_SRC:
            forks.ended(ev, open_by_key)
            continue
        if ev["event"] == "START":
            parent = (key[0], ev["ppid"], "hook")
            if key[2] == "hook" and (parent not in open_by_key or not open_by_key[parent]):
                forks.asked.add(parent)
            pending = open_by_key.setdefault(key, [])
            # UX-133: an exec chain and a reused pid look identical in the
            # record stream - both are "another START for a pid that
            # already has one open". `pending.clear()` on the eventual END
            # collapsed *whatever was queued*, so a lost END plus a reused
            # pid fabricated one record spanning two distinct processes,
            # wearing `exec_chain=2` as if it were an ordinary chain.
            #
            # `execve` cannot change a process's parent. So a START whose
            # ppid differs from the open chain's is **proof** of a
            # different process, not a heuristic - and the chain is closed
            # as END-lost rather than merged into.
            #
            # Reuse under the *same* parent stays undecidable from the
            # record stream alone, and is left that way rather than
            # guessed at with a timing threshold: measured on the retained
            # freedesktop-sdk capture, 1859 real exec-chain gaps run from
            # 0.4 ms (median) to 13.9 ms (max), and a `sh -c 'sleep 5;
            # exec …'` is a legitimate chain five seconds wide. Any cut
            # that separates those two populations would be picked to fit
            # this corpus, which is the kind of threshold this codebase
            # does not add.
            # void where this START is the same process's: its count goes on
            left = readings.pop(key, None) if readings else None
            if pending and (_splits(pending[-1], ev) or (left and not ("start" in pending[-1] and "start" in ev))):
                if positions is not None:
                    positions.append(ev["_at"])
                if left:
                    yield forks.onto(_closed_record(pending, left, left), key)
                else:
                    lost = _open_record(pending[0], pending[-1], len(pending), "end-lost-pid-reused", bound_ts=ev["ts"])
                    yield forks.onto(lost, key)
                pending.clear()
            pending.append(ev)
        elif ev["event"] == "END":
            src = ev.get("src")
            reaped = src in _CLOSER_SRCS
            pending = open_by_key.get(key[:2] + ("hook",) if reaped else key)
            if reaped and not (pending and _closes(pending[-1], ev)):
                continue  # UX-1658/1861: closed already, or another process's: dropped uncounted
            if not pending or not _closes(pending[-1], ev):
                # UX-123: an exit for a pid that never exec'd - a
                # fork-without-exec child, whose recorded cmdline is its
                # parent's. Dropped here and counted as it passes, so the
                # report can say how many rather than leaving a whole
                # record class neither shown nor mentioned.
                #
                # UX-297: counted *here* rather than by
                # `count_unmatched_ends` walking a second sorted copy of
                # the events. The split is UX-133's and unchanged: only
                # the spine can see a fork-only exit, so a hook END with
                # no START is a truncated log and says so.
                if counts is not None:
                    if src == "spine":
                        counts["fork_only"] += 1
                    else:
                        counts["unmatched"] += 1
                continue
            if src == _LEAVE_SRC:
                readings[key] = ev  # UX-4321: a later END, the pid's next holder or the log's end decides
                continue
            record = _closed_record(
                pending, ev, readings.pop(key[:2] + ("hook",), None) if readings and key[2] != "spine" else None
            )
            pending.clear()
            if positions is not None:
                positions.append(ev["_at"])
            yield forks.onto(record, key[:2] + ("hook",)) if forks.of and src != "spine" else record
    yield from _at_the_logs_end(open_by_key, readings, positions, forks)
    pair_tick.done()


class _Forks:
    """UX-4463: the CPU of fork children that ran no program, kept for the open process whose program they ran.

    UX-4540: of those that a START named as its parent, the pid too, or that START's chain ends at it."""

    def __init__(self):
        self.of: dict[tuple, tuple[int, list]] = {}  # the owner's key -> [us, the asked pids]
        self.asked: set[tuple] = set()  # the parents that a START named and no open record is

    def ended(self, ev: dict, open_by_key: dict) -> None:
        sandbox = ev.get("invocation") or ev["element"]
        key, own = (sandbox, ev["of"], "hook"), (sandbox, ev["pid"], "hook")
        asked = own in self.asked
        self.asked.discard(own)
        pending = open_by_key.get(key)
        if not pending or "cpu_us" not in ev or not _closes(pending[-1], ev):
            return  # its owner ended first, as mold's does (UX-4400)
        us, pids = self.of.setdefault(key, (0, []))
        if asked and ev["pid"] > 1:  # a pid namespace inside has a 1 of its own
            pids.append(ev["pid"])
        self.of[key] = (us + ev["cpu_us"], pids)

    def onto(self, record: dict, key: tuple) -> dict:
        found = self.of.pop(key, None)
        if found is not None:
            record["forks_cpu_us"] = found[0]
            if found[1]:
                record["fork_pids"] = tuple(found[1])
        return record


def _at_the_logs_end(open_by_key: dict, readings: dict, positions: Optional[array.array], forks: _Forks):
    """The records no END closed: `UX-4321`, a reading does it now, and any other START stays open."""
    for key, pending in open_by_key.items():
        if readings and (left := readings.get(key)):
            if positions is not None:
                positions.append(_OPEN_AT + pending[0]["_at"])  # said last, as the open ones
            yield forks.onto(_closed_record(pending, left, left), key)
        elif pending:
            if positions is not None:
                positions.append(_OPEN_AT + pending[0]["_at"])
            # UX-4440: one process, whatever it execed
            yield forks.onto(_open_record(pending[0], pending[-1], len(pending)), key)


def _closed_record(pending: list[dict], ev: dict, left: Optional[dict] = None) -> dict:
    """The record of `pending`'s images, closed by the END `ev`; `left`, a reading of the last image, fills what `ev` lacks."""
    # UX-123: one pid, one record, even when it exec'd several
    # times.
    #
    # `sh -c "gcc …"` execs in place: N STARTs, one END. Pairing
    # the END with the *first* START billed the pid's whole CPU,
    # peak RSS and exit status to the pre-exec image and left the
    # rest as "no observed exit". Measured on freedesktop-sdk:
    # **7,384 records** misfiled that way, including
    # `sh -c -e python -P -mbuild …` carrying 195,219us that
    # `python` spent.
    #
    # The chain is collapsed instead. `/proc/<pid>/stat` and
    # `getrusage` are both per-*pid* and cumulative across execs,
    # so the figures describe the whole lifetime and belong to
    # the process, not to one of its images; the span runs from
    # the first exec to the exit, and the name is the last image,
    # which is what a profiler means by "the process".
    by_reading = left is not None and "cpu_us" in left and (ev is left or "cpu_us" not in ev)
    if left is not None:
        ev = {**left, **ev}
    start_ev = pending[0]
    final_ev = pending[-1]
    exec_chain = len(pending)
    record = {
        "pid": ev["pid"],
        "ppid": final_ev["ppid"],
        "element": start_ev["element"],
        # UX-56: the sandbox this process ran in, so a correlation
        # can relabel a whole sandbox at once.
        "invocation": start_ev.get("invocation"),
        "cmd": final_ev["cmd"],
        "start_ts": start_ev["ts"],
        "end_ts": ev["ts"],
        "duration_s": ev["ts"] - start_ev["ts"],
        "open": False,
        # How many images this pid ran. 1 for the ordinary case;
        # published so a reader can see that a collapsed chain is
        # a collapse rather than a lost record.
        "exec_chain": exec_chain,
        # UX-106/UX-107: which mechanism produced this record.
        # Carried through pairing because the merge below joins
        # on it, and every consumer that reports coverage needs
        # to know which stream a process came from.
        "src": start_ev.get("src", "hook"),
        # UX-1988: when the last image began, where it was not the first.
        **({"exec_ts": final_ev["ts"]} if exec_chain > 1 else {}),
        **({"argv_cut": True} if final_ev.get("argv_cut") else {}),
        **({"argv_words": final_ev["argv_words"]} if final_ev.get("argv_words") else {}),
    }
    # UX-45: real CPU time, from the END event's own getrusage.
    # Absent for a trace captured with a pre-UX-45 hook, and the
    # key is then omitted rather than set to 0.
    if "cpu_us" in ev:
        record["cpu_us"] = ev["cpu_us"]
    if "children_cpu_us" in ev:
        record["children_cpu_us"] = ev["children_cpu_us"]
    # UX-63: peak RSS, from the same END event's getrusage. Same
    # rule - omitted rather than zeroed when the hook predates it.
    if "max_rss_kb" in ev:
        record["max_rss_kb"] = ev["max_rss_kb"]
    if "children_max_rss_kb" in ev:
        record["children_max_rss_kb"] = ev["children_max_rss_kb"]
    # `UX-379`: the rest of the same struct, carried through
    # pairing on the same rule - omitted rather than zeroed when
    # the hook predates them, because a build that touched no
    # disk and a capture that could not look are different
    # claims.
    _end_fields(record, ev)
    if by_reading:
        record["cpu_left"] = True
    return record


def _open_record(
    start_ev: dict, final_ev: dict, exec_chain: int, reason: str = "no-observed-exit", bound_ts: Optional[float] = None
) -> dict:
    """A process whose exit was never seen.

    `reason` distinguishes the two ways that happens, because they are
    different facts about the capture: `no-observed-exit` is the ordinary
    one (killed by a signal, or still running when the trace ended), and
    `end-lost-pid-reused` means the pid was handed to a new process
    before this one's END arrived - so the record is deliberately left
    incomplete rather than merged with its successor's (`UX-133`).
    """
    return {
        "pid": start_ev["pid"],
        "ppid": final_ev.get("ppid", start_ev.get("ppid")),
        "element": start_ev["element"],
        "invocation": start_ev.get("invocation"),
        "cmd": final_ev["cmd"],
        "start_ts": start_ev["ts"],
        "end_ts": None,
        "duration_s": None,
        "open": True,
        "open_reason": reason,
        "src": start_ev.get("src", "hook"),
        "exec_chain": exec_chain,
        # The instant the pid's next holder started: the old process was gone by then.
        **({"end_bound_ts": bound_ts} if bound_ts is not None else {}),
        **({"exec_ts": final_ev["ts"]} if exec_chain > 1 else {}),
        **({"argv_cut": True} if final_ev.get("argv_cut") else {}),
        **({"argv_words": final_ev["argv_words"]} if final_ev.get("argv_words") else {}),
    }


# UX-107: how far apart the two streams' START stamps may be and still
# describe the same process image.
#
# They cannot be identical by construction: the spine writes at the
# kernel's exec-stop, the hook writes from a constructor that runs after
# the image is loaded, so the hook's stamp is always the later of the
# two by however long the dynamic linker took. Measured on a real
# examples/06 capture, that gap is sub-millisecond; a full second of
# tolerance is three orders of magnitude of slack and still far below
# the interval at which one sandbox reuses a pid.
MERGE_START_TOLERANCE_S = 1.0

COVERAGE_BOTH = "spine+hook"
COVERAGE_SPINE_ONLY = "spine-only"
COVERAGE_HOOK_ONLY = "hook-only"


def merge_record_streams(records: list[dict], consume: bool = False) -> list[dict]:
    """UX-107: two record streams, one process list.

    With `UX-106`'s spine running, a *dynamically*-linked process is
    recorded twice - once by the spine (argv, lifecycle, exit status,
    per-process CPU, peak RSS) and once by the hook (the same lifecycle
    plus opened paths and reaped-children rusage) - while a static
    process has only the spine's. Consumed naively that double-counts
    every dynamic process's CPU and its concurrency, which would corrupt
    every Plane 2 analysis in the name of fixing coverage. Measured on
    `examples/06` before this existed: 1635 spine records beside 1485
    hook records, and a report claiming 1644 processes.

    Joined on `(invocation, pid)` and a START within
    `MERGE_START_TOLERANCE_S`. That is exact in practice rather than
    heuristic: both streams read the same `CLOCK_MONOTONIC`, and pids
    are namespaced per sandbox, so the invocation id makes the pair
    unique inside the only scope where a pid means anything.

    **The spine is the base and the hook is enrichment**, not the other
    way round: the spine's record exists for every process, so building
    on it keeps one shape for both coverage classes. Only the fields the
    hook alone has - reaped-children rusage, and the opens attached
    later by path - are taken from it.

    Every entry carries `coverage`. A capture with no spine records at
    all comes back untouched with `hook-only` on every entry, which is
    what makes every pre-spine capture parse exactly as before.

    `consume` (UX-1240): the entries are the input's own dicts, joined
    in place, rather than a second copy of every record at the peak.
    """
    copy = (lambda record: record) if consume else dict
    plan = _merge_plan(
        len(records),
        lambda i: records[i]["start_ts"],
        lambda i: records[i].get("src") == "spine",
        lambda i: (records[i].get("invocation"), records[i]["pid"]),
        records.__getitem__,
    )
    if plan is None:
        for record in records:
            record.setdefault("coverage", COVERAGE_HOOK_ONLY)
        return records
    return [_join_entry(copy(records[i]), None if partner < 0 else records[partner], partner) for i, partner in plan]


#: `_merge_plan`'s partner for a hook record no spine record claimed.
_HOOK_LEFT = -2


def _last_image(record) -> float:
    return record.get("exec_ts", record["start_ts"])


def _ended_before(record, instant) -> bool:
    """It ended, or its pid was used again, before `instant`."""
    end = record.get("end_ts")
    return (record.get("end_bound_ts", instant) if end is None else end) < instant


def _apart(spine, hook, start_of, record_of) -> float:
    """Seconds between a spine record and a hook record, by their starts or, where those are far apart, by their last
    images: UX-3770, the hook misses a static first image, and its START is that exec's, before the spine's end."""
    distance = abs(start_of(hook) - start_of(spine))
    if distance <= MERGE_START_TOLERANCE_S:
        return distance
    ours, theirs = record_of(spine), record_of(hook)
    last = abs(_last_image(theirs) - _last_image(ours))
    return distance if last > MERGE_START_TOLERANCE_S or _ended_before(ours, start_of(hook)) else last


def _merge_plan(count, start_of, is_spine, key_of, record_of):
    """`merge_record_streams`' pairing over indices, so a packed store
    (`PackedRecords`) joins without a dict per record: `[(index,
    partner)]` in the merged order, partner `-1` for a spine record
    alone and `_HOOK_LEFT` for an unclaimed hook record, or `None` when
    there is no spine record."""
    spines = [i for i in range(count) if is_spine(i)]
    if not spines:
        return None
    hook_by_key: dict = {}
    for i in range(count):
        if not is_spine(i):
            hook_by_key.setdefault(key_of(i), []).append(i)
    for pending in hook_by_key.values():
        pending.sort(key=start_of)
    plan = []
    matched = set()
    for i in sorted(spines, key=start_of):
        # UX-123: the *nearest* candidate within tolerance, not the
        # first. A `--unshare-pid` sandbox recycles small pids quickly -
        # this repository's own tests assert that it does - so a stale
        # unmatched hook record from an earlier holder of the pid could
        # capture a later spine record simply by being first in the list.
        partner = -1
        best = None
        for candidate in hook_by_key.get(key_of(i)) or []:
            if candidate in matched:
                continue
            distance = _apart(i, candidate, start_of, record_of)
            if distance <= MERGE_START_TOLERANCE_S and (best is None or distance < best):
                partner, best = candidate, distance
        if partner >= 0:
            matched.add(partner)
        plan.append((i, partner))
    plan += [(i, _HOOK_LEFT) for i in range(count) if not is_spine(i) and i not in matched]
    return sorted(plan, key=lambda pair: start_of(pair[0]))


def _join_argv(entry: dict, hook: dict) -> None:
    """UX-1573: spine.c cuts a cmdline at 4095 bytes unmarked; the hook's whole argv keys the input, its cut flag rides."""
    if "exec_ts" in hook:  # UX-1988: where the last image began, if only the hook saw it
        entry.setdefault("exec_ts", hook["exec_ts"])
    if hook.get("argv_cut"):
        entry["argv_cut"] = True
        return
    ours, theirs = hook.get("cmd"), entry.get("cmd")
    if hook.get("argv_words"):  # UX-1771: the spine's cmdline is space-joined too
        entry["argv_words"], entry["cmd"] = hook["argv_words"], ours
    elif isinstance(ours, str) and isinstance(theirs, str) and len(ours) > len(theirs):
        entry["cmd"] = ours


def _join_cpu(entry: dict, partner: dict) -> None:
    """The pair's one CPU figure: the hook's. A reading (`UX-4321`) and the spine's ticks are both too little: the larger."""
    # UX-53's free test: the same CPU time measured by two
    # mechanisms - `getrusage` at exit against `/proc/<pid>/stat`
    # read at the exit-stop. Kept as evidence rather than
    # averaged; a disagreement is a fact about the capture.
    #
    # And the *resolution* differs, which decides which of the
    # two is used. `/proc/<pid>/stat` reports whole `USER_HZ`
    # ticks - 10ms - and truncates, so every process shorter than
    # a tick reads as zero: on a real `examples/06` capture the
    # 531 processes under 20ms totalled 0.83s by the spine
    # against 3.82s by the hook, while the 34 over 200ms agreed
    # to 0.7%. The hook's microsecond figure is therefore the one
    # used wherever it exists; the spine's stands alone only for
    # a static process, where it is the only measurement there
    # is and its truncation is stated rather than hidden.
    if "cpu_us" not in partner or ("cpu_left" in partner and entry.get("cpu_us", -1) >= partner["cpu_us"]):
        if "cpu_us" in entry:
            entry["cpu_source"] = "spine"
        return
    if "cpu_us" in entry:
        entry["spine_cpu_us"] = entry["cpu_us"]
    elif "cpu_left" in partner:  # else an older bga had the spine's, and the gate need not take it off
        entry["cpu_left"] = True
    entry["hook_cpu_us"] = entry["cpu_us"] = partner["cpu_us"]
    entry["cpu_source"] = "hook"


def _join_entry(entry: dict, partner: Optional[dict], plan_partner: int) -> dict:
    """One `_merge_plan` pair joined into `entry`, in place."""
    if plan_partner == _HOOK_LEFT:
        entry["coverage"] = COVERAGE_HOOK_ONLY
        return entry
    if partner is None:
        entry["coverage"] = COVERAGE_SPINE_ONLY
        if "cpu_us" in entry:
            entry["cpu_source"] = "spine"
    else:
        entry["coverage"] = COVERAGE_BOTH
        # What the hook alone can measure. Never its lifecycle and
        # never a second copy of a quantity the spine already
        # carries, which is the whole defect this function exists to
        # prevent.
        for field in ("children_cpu_us", "children_max_rss_kb", "forks_cpu_us", "fork_pids", *_SCHED_FIELDS):
            if field in partner:
                entry[field] = partner[field]
        if "max_rss_kb" in partner:
            entry["hook_max_rss_kb"] = partner["max_rss_kb"]
        _join_argv(entry, partner)
        _join_cpu(entry, partner)
    return entry


def _picker(indices):
    """`itemgetter` that always returns a tuple, for 0, 1 or many."""
    if len(indices) == 1:
        only = indices[0]
        return lambda values: (values[only],)
    return operator.itemgetter(*indices) if indices else lambda values: ()


class PackedRecords:
    """UX-1242: the process records between pairing and the fold, packed.

    A record dict was 1,232 bytes; here its numbers are one `struct`
    row in a shared buffer and its strings are interned references, and
    `merged()` yields dicts equal to `merge_record_streams(...,
    consume=True)`'s, in its order, one at a time.
    """

    _CODES = {float: "d", int: "q", bool: "?", type(None): "n"}

    def __init__(self):
        self._shapes: list = []
        self._shape_ids: dict = {}
        self._shape = array.array("H")
        self._numbers = bytearray()
        self._number_at = array.array("Q")
        self._objects: list = []
        self._object_at = array.array("Q")
        self._start = array.array("d")
        self._spine = bytearray()
        self._strings: dict = {}
        self._specs: list = []  # UX-1432: (keys, codes) per shape, which a pickle can carry
        self._seq: Optional[array.array] = None
        self._kind: Optional[bytearray] = None  # UX-1436: set once joined, 0 spine-led and 1 hook-left

    @classmethod
    def of(cls, records, positions: Optional[array.array] = None) -> "PackedRecords":
        """`positions` (UX-1432): each record's place in the log, the tie-break after `start_ts`."""
        packed = cls()
        for record in records:
            packed.append(record)
        if positions is not None:
            if len(positions) != len(packed):
                raise ValueError(f"{len(positions)} positions for {len(packed)} records")
            packed._seq = positions
        return packed

    def __getstate__(self):
        state = dict(self.__dict__)
        del state["_shapes"]
        return state

    def __setstate__(self, state):
        self.__dict__.update(state)
        specs, self._shapes, self._specs = self._specs, [], []
        for keys, codes in specs:
            self._build_shape(keys, codes)

    def extend(self, other: "PackedRecords") -> None:
        """UX-1432: append another store's records, its shapes mapped onto this one's."""
        known = {spec: index for index, spec in enumerate(self._specs)}
        remap = []
        for keys, codes in other._specs:
            if (keys, codes) not in known:
                known[(keys, codes)] = len(self._specs)
                self._build_shape(keys, codes)
            remap.append(known[(keys, codes)])
        ours = len(self)
        self._shape.extend(remap[index] for index in other._shape)
        base = len(self._numbers)
        self._number_at.extend(at + base for at in other._number_at)
        self._numbers += other._numbers
        base = len(self._objects)
        self._object_at.extend(at + base for at in other._object_at)
        self._objects += other._objects
        self._start.extend(other._start)
        self._spine += other._spine
        if self._seq is not None or other._seq is not None:
            seq = self._seq if self._seq is not None else array.array("Q", range(ours))
            seq.extend(other._seq if other._seq is not None else range(ours, ours + len(other)))
            self._seq = seq

    def __len__(self):
        return len(self._shape)

    def _shape_of(self, record, cached=True):
        signature = (tuple(record), tuple(map(type, record.values())))
        found = self._shape_ids.get(signature) if cached else None
        if found is not None:
            return found
        codes = []
        for value in record.values():
            code = self._CODES.get(type(value), "o")
            if code == "q" and not -(1 << 63) <= value < 1 << 63:
                code = "o"
            codes.append(code)
        index = self._build_shape(signature[0], "".join(codes))
        if cached:
            self._shape_ids[signature] = index
        return index

    def _build_shape(self, keys: tuple, codes: str) -> int:
        self._specs.append((keys, codes))
        numeric = [i for i, code in enumerate(codes) if code in "dq?"]
        held = [i for i, code in enumerate(codes) if code == "o"]
        # Where each value sits in `numbers + objects + (None,)`.
        source = [
            numeric.index(i)
            if code in "dq?"
            else len(numeric) + held.index(i)
            if code == "o"
            else len(numeric) + len(held)
            for i, code in enumerate(codes)
        ]
        self._shapes.append(
            (
                keys,
                struct.Struct("<" + "".join(codes[i] for i in numeric)),
                _picker(numeric),
                _picker(held),
                len(held),
                _picker(source),
            )
        )
        return len(self._shapes) - 1

    def append(self, record: dict) -> None:
        index = self._shape_of(record)
        values = (*record.values(), None)
        try:
            packed = self._shapes[index][1].pack(*self._shapes[index][2](values))
        except struct.error:
            # An int past 64 bits under a cached shape: held as an object.
            index = self._shape_of(record, cached=False)
            packed = self._shapes[index][1].pack(*self._shapes[index][2](values))
        strings = self._strings
        self._object_at.append(len(self._objects))
        self._objects += [strings.setdefault(v, v) if type(v) is str else v for v in self._shapes[index][3](values)]
        self._shape.append(index)
        self._number_at.append(len(self._numbers))
        self._numbers += packed
        self._start.append(record["start_ts"])
        self._spine.append(record.get("src") == "spine")

    def record(self, index: int) -> dict:
        keys, row, _numeric, _held, held, source = self._shapes[self._shape[index]]
        at = self._object_at[index]
        parts = (*row.unpack_from(self._numbers, self._number_at[index]), *self._objects[at : at + held], None)
        return dict(zip(keys, source(parts)))

    def merged(self):
        """The records in `merge_record_streams`' order, joined, each a
        fresh dict."""
        if self._kind is None:
            for entry, _kind, _seq in self._planned():
                yield entry
            return
        for index in range(len(self)):
            yield self.record(index)

    def order_key(self, index: int) -> int:
        """UX-1439: joined entry `index`'s `(start_ts, kind, seq)` as one int, ordered as the tuple is."""
        bits = struct.unpack("<q", struct.pack("<d", self._start[index]))[0]
        bits = bits ^ 0x7FFFFFFFFFFFFFFF if bits < 0 else bits  # a negative double's magnitude bits count down
        kind, seq = self._kind or b"", self._seq or ()  # set once joined
        return ((bits + (1 << 63)) << 64) | (kind[index] << 63) | seq[index]

    def joined(self, durations: Optional["_SandboxDurations"] = None) -> "PackedRecords":
        """UX-1436: the merge plan run here, its entries packed in merged order with each one's key
        `(start_ts, kind, seq)`, and added to `durations`."""
        out = PackedRecords()
        out._seq, out._kind = array.array("Q"), bytearray()
        for entry, kind, seq in self._planned():
            if durations is not None:
                durations.add(entry)
            out.append(entry)
            out._kind.append(kind)
            out._seq.append(seq)
        return out

    def _planned(self):
        """`(entry, kind, seq)` in merged order: kind 0 spine-led, 1 hook-left, as `_merge_plan` sorts an equal start."""
        order = array.array(
            "Q", range(len(self)) if self._seq is None else sorted(range(len(self)), key=self._seq.__getitem__)
        )
        order = array.array("Q", sorted(order, key=self._start.__getitem__))
        plan = _merge_plan(
            len(order),
            lambda i: self._start[order[i]],
            lambda i: self._spine[order[i]] == 1,
            lambda i: (lambda r: (r.get("invocation"), r["pid"]))(self.record(order[i])),
            lambda i: self.record(order[i]),
        )
        seq = self._seq
        for i, partner in plan if plan is not None else ((i, _HOOK_LEFT) for i in range(len(order))):
            entry = self.record(order[i])
            if plan is None:
                entry.setdefault("coverage", COVERAGE_HOOK_ONLY)
            else:
                entry = _join_entry(entry, None if partner < 0 else self.record(order[partner]), partner)
            yield entry, partner == _HOOK_LEFT, order[i] if seq is None else seq[order[i]]


# UX-37: findings below this much recoverable wall-clock are omitted
# from the text report (kept in the JSON). A real capture produced 37
# findings ranked down to `uname -r` at 0.001s - true, and noise.
_REDUNDANCY_MIN_SECONDS = 0.05

#: `UX-375`: how many findings the report carries. Every other
#: population in `plane2/v2` is bounded - `binary_cost` takes a `top_n`
#: of 5, the rest are `O(elements)` or `O(distinct binaries)` - and this
#: one was not, so it was 77-92% of the report on every capture with
#: repeated work in it. Measured at 40 elements: 278,510 B of a 363 kB
#: report, cut to 31,888 B by this cap.
#:
#: 40 rather than a round 10, and the same number as the viewer's
#: `TABLE_OPENS_BOUNDED_ABOVE`: it is what this repository already uses
#: for "more rows than a reader will act on", and the findings are
#: ranked by the figure a reader acts on.
REDUNDANCY_FINDINGS_MAX = 40

# UX-37: how much of a command line to show. Truncating at 100 characters
# cut every `cc1plus`/`ld` invocation off before anything distinguishing,
# so two structurally different findings rendered identically.
_CMD_HEAD_CHARS = 90
_CMD_TAIL_CHARS = 60


def _elide_cmd(cmd: str) -> str:
    """Keep the binary and the leading arguments, plus the tail (where
    the actual input file usually is), eliding the middle - rather than
    truncating at a fixed prefix, which for a real compiler invocation is
    all boilerplate."""
    if len(cmd) <= _CMD_HEAD_CHARS + _CMD_TAIL_CHARS + 5:
        return cmd
    return f"{cmd[:_CMD_HEAD_CHARS]} ... {cmd[-_CMD_TAIL_CHARS:]}"


# UX-37: an element's own native build-driver invocation. Identical
# across every element of a project by construction, and doing entirely
# different work in each.
_BUILD_DRIVER_BINARIES = frozenset({"make", "gmake", "ninja"})

# UX-73: the shells BuildStream's own command block runs in. Used only to
# recognize the inner shell of `sh -c -e (set -ex; sh -c -e '<script>')`
# as part of that block - never to classify work.
_SHELL_BINARIES = frozenset({"sh", "bash", "dash", "ash"})


def _is_element_build_driver(cmd: str) -> bool:
    """True if this command *is* an element's own build/install driver -
    including through the wrappers real cmake projects use
    (`cmake -E env VERBOSE=1 /usr/bin/make ...`,
    `env DESTDIR=... cmake --build ... --target install`), which is why
    this looks at every token rather than only the leading binary.

    `cmake -B... -H...` (configure) deliberately does *not* match: that
    genuinely repeats the same work in every element, and is exactly the
    class of finding UX-23 was built for.
    """
    if "--build" in cmd:
        return True
    if "make" not in cmd and "ninja" not in cmd:  # every driver name holds one of the two
        return False
    return any(token.rpartition("/")[2] in _BUILD_DRIVER_BINARIES for token in cmd.split())


def _binary_name(cmd: str) -> str:
    first = cmd.split(" ", 1)[0] if cmd else ""
    return first.rpartition("/")[2] if first else "(unknown)"


# UX-23: real, confirmed sources of spurious per-element/per-invocation
# uniqueness in an otherwise-identical logical operation - each pattern
# below was found by directly inspecting a real trace, not guessed.
_NORMALIZE_PATTERNS = [
    # A per-element absolute build path - element-specific by
    # construction (every element gets its own sandbox/builddir), and
    # the single largest source of spurious "uniqueness" for what is
    # otherwise the exact same real operation.
    (re.compile(r"/buildstream/[^/\s]+/[^/\s]+\.bst/"), "<element-root>/"),
    # gcc/binutils own temp files (assembly/object intermediates) - a
    # fresh random name every single invocation, even for the exact
    # same logical compile.
    (re.compile(r"/tmp/cc[A-Za-z0-9]+\.\w+"), "/tmp/<tmp>"),
    # CMake's own randomly-suffixed try-compile scratch directory
    # (CMakeFiles/cmTC_xxxxx.dir/...) - a fresh random suffix every
    # single try-compile probe, even for the exact same logical check.
    (re.compile(r"cmTC_[0-9a-fA-F]+"), "cmTC_<id>"),
    # CMake's own scratch try-compile top-level directory name
    # (TryCompile-XXXXXX) - same rationale.
    (re.compile(r"TryCompile-[A-Za-z0-9]+"), "TryCompile-<id>"),
]


def normalize_cmd_signature(cmd: str) -> str:
    """UX-23: a best-effort, heuristic normalization of a real traced
    command line into a stable "logical operation" signature, so the
    *same* real operation run independently inside different elements'
    own sandboxes is recognized as the same signature rather than
    treated as unrelated because of incidental path/tmpfile differences.

    Deliberately not a general/robust solution (UX-23's own doc names
    this explicit Out-of-Scope boundary: real flag-order-insensitivity
    and fully general path/tmpfile stripping "needs its own design
    pass") - covers only the specific, real patterns this design has
    directly confirmed cause spurious mismatches (see docs/backlog/scenarios/
    UX-23's own real `CMakeCXXCompilerABI.cpp` evidence: 6 independent
    per-element runs of the exact same compiler-capability probe). A
    command line with some other, unhandled source of incidental
    uniqueness simply won't be recognized as redundant - a false
    negative, not a false positive; this detector is intentionally
    conservative rather than over-eager.
    """
    normalized = cmd
    for pattern, replacement in _NORMALIZE_PATTERNS:
        normalized = pattern.sub(replacement, normalized)
    return normalized


def _split_binary(cmd: str) -> tuple[str, str]:
    """`(_binary_name(cmd), the binary-cost key)`: one split, two spellings of an empty name."""
    first = cmd.split(" ", 1)[0] if cmd else ""
    tail = first.rpartition("/")[2]
    return (tail if first else "(unknown)"), (tail or "unknown")


class _CommandFacts:
    """`UX-1437`: what the fold reads off one record's command line, derived once and handed to each accumulator."""

    __slots__ = ("cmd", "binary", "cost_binary", "_signature")

    def __init__(self, cmd: str):
        self.cmd = cmd
        self.binary, self.cost_binary = _split_binary(cmd or "")
        self._signature: Optional[str] = None

    @property
    def signature(self) -> str:
        """`normalize_cmd_signature(cmd)`, on first read: most records reach no signature."""
        if self._signature is None:
            self._signature = normalize_cmd_signature(self.cmd)
        return self._signature


def _is_element_command_block(record: dict, binary: Optional[str] = None) -> bool:
    """True if this process is the sandbox's own top-level command -
    the element's `configure-commands`/`build-commands` block (`UX-73`).

    BuildStream runs an element's commands as a single `sh -c -e` inside
    the sandbox, and bwrap gives each sandbox its own PID namespace, so
    that shell is pid 2 with pid 1 (bwrap's init) as its parent. Measured
    on a real 127,627-process `freedesktop-sdk` capture: **exactly 25
    records have `ppid == 1`, exactly one per each of the 25 sandboxes**,
    all of them pid 2. It is a structural identification, not a string
    heuristic.

    They must not be counted as redundancy for the same reason `UX-37`
    excluded `make -jN`: two elements using the same BuildStream plugin
    run a byte-identical command block by construction while compiling
    entirely different sources. On the real capture this was 21
    occurrences of `sh -c -e if [ -n "bst_build_dir" ]; then` claiming
    664.6s, and a two-element `cmake -B_builddir` configure claiming
    512.6s.

    Both `pid == 2` and `ppid == 1` are required for the root. Either
    alone is a weaker claim than the measurement supports, and the
    failure mode of requiring both is to *under*-fire - leaving a false
    positive in the list, which is visible - rather than to silently drop
    a real finding. A capture taken without a PID namespace matches
    neither, so this simply never fires; it cannot exclude anything it
    was not meant to.

    **The block is two processes, not one.** BuildStream's command is
    `sh -c -e (set -ex; sh -c -e '<script>')`, so the script runs in an
    inner shell that is a direct child of the root. Measured: all 21
    occurrences of the `sh -c -e if [ -n "bst_build_dir" ]; then`
    signature - the largest remaining false positive after the root-only
    rule, claiming 664.6s across 5 elements - carry `ppid == 2`, and the
    root of each of their invocations is the same script one nesting
    level out. So a direct child of the root that is *itself a shell* is
    part of the command block; a direct child that is a compiler or a
    build driver is the element's real work and stays.
    """
    if record.get("ppid") == 1 and record.get("pid") == 2:
        return True
    if record.get("ppid") != 2:
        return False
    return (_binary_name(record.get("cmd") or "") if binary is None else binary) in _SHELL_BINARIES


def _is_element_name(name: Optional[str]) -> bool:
    """The same narrow, syntactic test `assess_element_attribution` uses:
    a BuildStream element name ends in `.bst`.

    Shared rather than re-derived because `UX-64`/`UX-66` introduced a
    second non-element bucket name beside `unknown` - the *unresolved*
    bucket, holding processes whose sandbox could not be matched to
    exactly one element. Anything that tests only against `unknown` now
    treats that bucket as an element, which is exactly what `UX-73`
    found `detect_redundant_operations` doing.
    """
    return bool(name) and name.endswith(".bst")


def detect_redundant_operations(records: list[dict]) -> tuple[list[dict], dict]:
    """UX-23: group matched (start+end known), element-attributed traced
    processes by their normalized command signature - any signature
    occurring under 2+ *distinct* real elements is a real, concrete
    redundant-operation candidate. Sorted by real total duration spent on
    each redundant signature, most costly first, so a user can
    immediately see which finding is actually worth investigating (a
    100ms probe repeated 6 times is very different from a 30s codegen
    step repeated 6 times - same principle as this tool's own
    static-binary disclaimer: report real numbers, let the user judge).

    `UX-73`: "element-attributed" means *resolved to a real element*, not
    merely "not `unknown`". The original guard excluded only `unknown`,
    which was complete until `UX-64`/`UX-66` added an explicitly
    unresolved bucket - and then a signature seen under one real element
    plus that bucket satisfied "2+ distinct elements". Measured on the
    real capture: **79 of 93 findings above the reporting floor involved
    the unresolved bucket, carrying 87% of the claimed recoverable
    wall-clock (3588s of 4129s)**, and the single largest finding in the
    report was `lto-wrapper` claiming "up to 1932.9s recoverable" against
    a bucket of 17,754 unattributed processes.

    Returns `(findings, coverage)`. The coverage half reports what was
    excluded and why, because "how many findings were dropped for being
    unresolved-only" is itself a signal - it rises when attribution gets
    worse, and a silently shorter list reads as a cleaner build.
    """
    state = _RedundantOperations()
    for record in records:
        state.add(record)
    return state.finish()


def _ns(seconds: float) -> int:
    """UX-1439: a duration as whole nanoseconds - the hook's stamps carry nine decimals - so a sum is exact in any order."""
    return round(seconds * 1e9)


def _absorb_first(first: dict, other: dict) -> None:
    """UX-1439: per map key, the earlier of two shards' first-seen keys."""
    for key, at in other.items():
        mine = first.get(key)
        if mine is None or at < mine:
            first[key] = at


def _first_seen(mapping: dict, first: dict) -> dict:
    """`mapping` in the order one fold over every record meets its keys: by each key's first-seen key."""
    return {key: mapping[key] for key in sorted(mapping, key=first.__getitem__)}


def _rekey(first: dict, key_of) -> None:
    """A shard's first-seen record indices as global order keys (`PackedRecords.order_key`)."""
    for key, at in first.items():
        first[key] = key_of(at)


def _digest(text: str) -> int:
    """Eight bytes for a text, the same in every worker (`hash` is salted per process)."""
    return int.from_bytes(hashlib.blake2b(text.encode("utf-8", "surrogatepass"), digest_size=8).digest(), "little")


def _put_aside(rows, path: Optional[str]):
    """UX-3782: `rows` as pickled batches at `path`, a shard's scratch, or in memory with none; `_put_back` reads both."""
    if path is None:
        return list(rows)
    import pickle

    rows = iter(rows)
    with open(path, "wb") as handle:
        while batch := list(itertools.islice(rows, 1024)):
            pickle.dump(batch, handle, protocol=pickle.HIGHEST_PROTOCOL)
    return path


def _put_back(aside):
    """The rows `_put_aside` took, one batch in memory at a time."""
    if isinstance(aside, list):
        yield from aside
        return
    import pickle

    with open(aside, "rb") as handle:
        while handle.peek(1):
            yield from pickle.load(handle)  # our own worker's file


class _RedundantOperations:
    """`detect_redundant_operations`, one record at a time.

    `UX-297`: a signature's finding needs its element set, its
    occurrence count, the per-element duration sums and the first
    command line seen under it - all of which fold. The occurrences
    themselves were only ever read for those four things, and a real
    build has orders of magnitude fewer distinct signatures than
    processes. `UX-1439`: durations in integer nanoseconds, each first
    sighting's record index kept, so shards merge to the one-fold result.
    """

    def __init__(self, clock: Optional[list] = None):
        self.clock = clock or [0]
        self.by_signature: dict[str, list] = {}
        # Signatures seen under a non-element bucket, so a finding that
        # disappears for lack of a *second* resolved element can be
        # counted rather than silently dropped.
        self.unresolved_signatures: dict[str, set] = defaultdict(set)
        self.excluded_command_blocks = 0
        # UX-3782: per shard, the digests of what one element alone ran there, sorted, and where the entries are
        self.aside: list[tuple[array.array, Any]] = []

    def put_aside(self, path: str) -> None:
        """A signature one element ran is a finding only if another shard has it: its digest stays, its entry waits."""
        alone = {signature: entry for signature, entry in self.by_signature.items() if len(entry[3]) < 2}
        for signature in alone:
            del self.by_signature[signature]
        rows = _put_aside(((_digest(signature), signature, entry) for signature, entry in alone.items()), path)
        self.aside.append((array.array("Q", sorted(map(_digest, alone))), rows))

    def _put_back(self) -> None:
        """The entries set aside that another shard or an unresolved bucket has too."""
        aside, self.aside = self.aside, []
        if not aside:
            return
        wanted = set(map(_digest, itertools.chain(self.by_signature, self.unresolved_signatures)))
        last = None
        for digest in heapq.merge(*(digests for digests, _rows in aside)):
            if digest == last:
                wanted.add(digest)
            last = digest
        for _digests, rows in aside:
            for digest, signature, entry in _put_back(rows):
                if digest in wanted:
                    self._absorb(signature, entry)

    def add(self, r, facts: Optional[_CommandFacts] = None):
        if r["open"] or r["element"] == "unknown":
            return
        facts = facts or _CommandFacts(r["cmd"])
        if _is_element_command_block(r, facts.binary):
            self.excluded_command_blocks += 1
            return
        if not _is_element_name(r["element"]):
            self.unresolved_signatures[facts.signature].add(r["element"])
            return
        if _is_element_build_driver(r["cmd"]):
            # UX-37: every element runs `make -f Makefile -jN` and
            # `cmake --build ...`, so those signatures are identical
            # across elements by construction while doing entirely
            # different work - each compiles that element's own sources.
            # They are not redundancy, and once findings are ranked by
            # recoverable wall-clock (below) they would otherwise take
            # every top slot, since their duration is the element's whole
            # compile phase. The element's *configure* step and the
            # compiler-probe invocations are deliberately kept: those
            # really do repeat the same work per element, and are what
            # UX-23 was built to find.
            return
        signature = facts.signature
        entry = self.by_signature.get(signature)
        if entry is None:
            # A list, not a dict of named keys. Most signatures
            # on a real capture occur once - a compile of one file -
            # and a per-signature dict costs several times what the
            # record it replaced did, which turns a memory fix into a
            # memory regression at the scale this item is about.
            # [count, ns, first cmd, {element: ns}, {element: first index}, first index]
            entry = self.by_signature[signature] = [0, 0, r["cmd"], {}, {}, self.clock[0]]
        ns = _ns(r["duration_s"])
        entry[0] += 1
        entry[1] += ns
        element = r["element"]
        per_element = entry[3]
        if element not in per_element:
            per_element[element] = 0
            entry[4][element] = self.clock[0]
        per_element[element] += ns

    def rekey(self, key_of) -> None:
        for entry in self.by_signature.values():
            entry[5] = key_of(entry[5])
            _rekey(entry[4], key_of)

    def _absorb(self, signature: str, theirs: list) -> None:
        entry = self.by_signature.get(signature)
        if entry is None:
            self.by_signature[signature] = theirs
            return
        entry[0] += theirs[0]
        entry[1] += theirs[1]
        if theirs[5] < entry[5]:
            entry[2], entry[5] = theirs[2], theirs[5]
        per_element = entry[3]
        for element, ns in theirs[3].items():
            per_element[element] = per_element.get(element, 0) + ns
        _absorb_first(entry[4], theirs[4])

    def absorb(self, other: "_RedundantOperations") -> None:
        self.aside += other.aside
        for signature, theirs in other.by_signature.items():
            self._absorb(signature, theirs)
        for signature, buckets in other.unresolved_signatures.items():
            self.unresolved_signatures[signature] |= buckets
        self.excluded_command_blocks += other.excluded_command_blocks

    def reorder(self) -> None:
        self._put_back()
        self.by_signature = dict(sorted(self.by_signature.items(), key=lambda kv: kv[1][5]))

    def finish(self):
        by_signature = self.by_signature
        unresolved_signatures = self.unresolved_signatures
        excluded_command_blocks = self.excluded_command_blocks
        findings = []
        excluded_unresolved_only = 0
        for signature, occurrence in by_signature.items():
            count, total_ns, example_cmd, per_element_duration, first_seen, _first = occurrence
            elements = sorted(per_element_duration)
            if len(elements) < 2:
                # UX-73: it would have been a finding only by counting an
                # unresolved bucket as a second element. Counted, because a
                # list that simply got shorter reads as a cleaner build.
                if len(elements) + len(unresolved_signatures.get(signature, ())) >= 2:
                    excluded_unresolved_only += 1
                continue
            # UX-37: `total_duration_s` sums process time across elements
            # BuildStream dispatched *concurrently*, so it is not time the
            # build would get back. Eliminating all but one occurrence still
            # leaves the one that has to run somewhere, and the elements ran
            # side by side - so the wall-clock-relevant figure is what the
            # single worst-affected element paid, not the sum. Both are
            # reported, each labelled for what it is; the sum stays because
            # it is the honest "total machine time spent on this" number.
            # The largest sum, the first-seen element on a tie.
            worst_element = min(per_element_duration, key=lambda e: (-per_element_duration[e], first_seen[e]))
            findings.append(
                {
                    "signature": signature,
                    # `UX-375` added this beside the list; `UX-384` removed
                    # the list and this is what is left. `bga correlate` -
                    # the only consumer of a redundancy finding here - reads
                    # `worst_element` and the durations and never opened
                    # `elements`, and the list was the one term still
                    # O(elements) after the row cap: with 40 capped rows it
                    # is 78% of the section at 40 elements and 99% at 1,200.
                    # Removing a published key is what made this `plane2/v3`
                    # rather than an addition.
                    "element_count": len(elements),
                    "occurrence_count": count,
                    "total_duration_s": total_ns / 1e9,
                    # UX-37: an upper bound on recoverable wall-clock, not a
                    # promise - sharing this work would still cost whatever the
                    # shared version costs, and these elements overlapped.
                    "max_element_duration_s": per_element_duration[worst_element] / 1e9,
                    "worst_element": worst_element,
                    "example_cmd": example_cmd,
                }
            )
        # A signature seen *only* under unresolved buckets never reached the
        # loop above, so it is counted here.
        excluded_unresolved_only += sum(
            1
            for signature, buckets in unresolved_signatures.items()
            if signature not in by_signature and len(buckets) >= 2
        )
        # Ranked by the wall-clock-relevant figure, not by the sum: a
        # 6x-repeated 50ms probe across six concurrent elements is not a
        # bigger finding than a 2x-repeated 5s codegen step. The rank is
        # what makes the cap below safe: what it drops is the cheapest.
        findings.sort(key=lambda f: -f["max_element_duration_s"])
        total = len(findings)
        omitted = max(0, total - REDUNDANCY_FINDINGS_MAX)
        # `UX-375` took the second of its filing's two endings. The
        # first - move `_REDUNDANCY_MIN_SECONDS` here, so the contract
        # and the terminal agree about what a finding is - looked
        # obviously right and is not: **14 of the 20 findings in
        # `tests/fixtures/macro_micro` fall below that floor**, and
        # `correlate.py` iterates every finding to build each element's
        # `redundancy_count` and `worst_redundancy`. Moving the floor
        # would therefore have changed a published per-element number
        # for a reason no reader could see, which is a bigger defect
        # than the one being fixed. So the floor stays a *display*
        # threshold and the contract says so, which is the ending the
        # filing offered beside it.
        coverage = {
            "excluded_unresolved_only": excluded_unresolved_only,
            "excluded_element_command_blocks": excluded_command_blocks,
            # `UX-375`: what this list is not. A shorter list reads as a
            # cleaner build unless the reason it is short is named.
            "findings_cap": REDUNDANCY_FINDINGS_MAX,
            "omitted_beyond_cap": omitted,
            "total_findings": total,
            "display_floor_seconds": _REDUNDANCY_MIN_SECONDS,
            "note": (
                "Each finding's `max_element_duration_s` is an upper bound on what "
                "sharing that one operation could recover, for the single "
                "worst-affected element. They are per-signature maxima over "
                "elements that ran concurrently: they must not be summed, and on a "
                "real capture their sum exceeds the build's own duration. A "
                "signature is a finding only when it ran under 2+ *resolved* "
                "elements; processes in the unresolved attribution bucket "
                "and each element's own top-level command block are excluded, and "
                "counted above. The list holds at most `findings_cap` findings, "
                "the most costly first, out of `total_findings`; "
                "`omitted_beyond_cap` is how many were cut. It deliberately "
                "*includes* findings below `display_floor_seconds`, which the "
                "terminal does not show - they are still real repeats, and "
                "each element's `redundancy_count` in `correlate` counts them."
            ),
        }
        return findings[:REDUNDANCY_FINDINGS_MAX], coverage


# UX-32: which traced binaries are doing the real work, and which are
# orchestration that spends its life waiting on children. A concurrency
# number over *all* processes is not interpretable - `core.bst` in a real
# capture showed 99.65s of total process lifetime inside a 14.91s span
# (an apparent 6.68 average concurrency) while its actual compiler
# concurrency never exceeded 1, because `make`/`sh`/`cmake` wrappers were
# alive the whole time and doing nothing.
#
# Deliberately a small, explicit list of real compiler/assembler/linker/
# archiver binaries rather than a "not a wrapper" rule: an unrecognized
# binary is reported as unclassified (see `unclassified_binaries`), never
# silently bucketed either way.
# UX-32: below this fraction of the `-jN` an element actually asked for,
# the report calls it out. Set well below 1.0 deliberately - a build with
# genuinely too few translation units to fill its job slots is common and
# not a defect (UX-09 measured exactly that), so this flags the
# unambiguous case: an element that asked for real parallelism and got
# essentially none.
_UNDERPARALLEL_RATIO = 0.5

WORK_BINARIES = frozenset(
    {
        "cc1",
        "cc1plus",
        "cc1obj",
        "cc1objplus",  # gcc's real compiler
        "clang",
        "clang++",
        "clang-cpp",
        "as",
        "ld",
        "ld.bfd",
        "ld.gold",
        "ld.lld",
        "collect2",
        "lto1",
        "ar",
        "ranlib",
        "strip",
        "objcopy",
        "rustc",
        "go",
        "javac",
    }
)
ORCHESTRATION_BINARIES = frozenset(
    {
        "sh",
        "bash",
        "dash",
        "env",
        "make",
        "gmake",
        "ninja",
        "cmake",
        "meson",
        "python",
        "python3",
        "uname",
        "sed",
        "grep",
        "cat",
        "sort",
        "gcc",
        "g++",
        "cc",
        "c++",
        "clang-wrapper",  # compiler *drivers* - they exec cc1/as/ld
        "bga-token",  # UX-1654: the DTLTO distributor; the backends it starts are the work
    }
)

# UX-32: the real `-jN` an element's own native build system was asked
# for. It is in the trace verbatim (`/usr/bin/make -f Makefile -j1`), so
# achieved-vs-requested needs no new capture.
_REQUESTED_JOBS_RE = re.compile(r"(?:^|\s)-j\s*(\d+)(?:\s|$)")


_LLD_RE = re.compile(r"(?:ld\.)?lld(?:-\d+)?")


def classify_binary(name: str) -> str:
    """One of "work", "orchestration", "unclassified" - see WORK_BINARIES; `lld`, `ld.lld-17` are work too."""
    if name in WORK_BINARIES or _LLD_RE.fullmatch(name):
        return "work"
    if name in ORCHESTRATION_BINARIES:
        return "orchestration"
    return "unclassified"


def _concurrency_profile(intervals: list[tuple[float, float]]) -> dict:
    """Peak and time-weighted mean concurrency over a set of
    [start, end] process intervals, plus their span and total lifetime."""
    if not intervals:
        return {"peak": 0, "mean": 0.0, "span_s": 0.0, "total_lifetime_s": 0.0}
    points = []
    for start, end in intervals:
        points.append((start, 1))
        points.append((end, -1))
    points.sort(key=lambda p: (p[0], p[1]))
    current = peak = 0
    area = 0.0
    last_ts = points[0][0]
    for ts, delta in points:
        area += current * (ts - last_ts)
        last_ts = ts
        current += delta
        peak = max(peak, current)
    span = max(e for _, e in intervals) - min(s for s, _ in intervals)
    return {
        "peak": peak,
        "mean": (area / span) if span > 0 else 0.0,
        "span_s": span,
        "total_lifetime_s": math.fsum(e - s for s, e in intervals),
    }


# UX-1358: how many command signatures a serial stretch names, and the length each is cut to.
SERIAL_OWNERS_SHOWN = 3
_SERIAL_SIGNATURE_CHARS = 160
# UX-1358: a sampled window at or under this many cores busy is serial - one core plus correlate's own
# `_COMPUTE_BOUND_CORES` margin; a waiting parent reads ~0 and a second busy core lifts a whole window past it.
SERIAL_CORES_LINE = 1.25
# UX-1358: under this share of its process span sampled, an element's serial share is unknown, not small.
SERIAL_MIN_COVERAGE = 0.5
# UX-1358: a low window is serial only with at least this many host cores idle beside it - else contended.
SERIAL_IDLE_CORES = 1.0
# UX-1397, UX-1571: the reference rate starved time is read against - a duration-weighted quantile of the sampled time
# no other element was building in, so one spike is not the rate - and the seconds of it needed before it is a reference.
STARVED_REFERENCE_QUANTILE = 0.75
STARVED_MIN_FREE_S = 30.0
# UX-1571 review: a window is starved only when other work held the cores it lacked - at least this many, and at
# least this share of its gap to the reference; an element that left cores idle starved itself.
STARVED_TAKEN_FLOOR = 0.5
STARVED_TAKEN_SHARE = 0.5
# UX-1571 review: how the reference was taken, published so a reader words a report from before it the old way.
STARVED_REFERENCE_KIND = "sibling_free"
# UX-1397 review: how many other elements a starved stretch names, the ones overlapping it longest.
STARVED_SIBLINGS_SHOWN = 3


def _covered(stretches: list[tuple[float, float]]):
    """`t -> seconds of the sorted, disjoint stretches before t`."""
    starts = [a for a, _ in stretches]
    before = list(itertools.accumulate((b - a for a, b in stretches), initial=0.0))

    def covered(t):
        i = bisect.bisect_right(starts, t) - 1
        if i < 0:
            return 0.0
        a, b = stretches[i]
        return before[i] + min(t, b) - a

    return covered


def _serial_owners(stretches, candidates) -> list[tuple[Any, float]]:
    """`(signature, wall seconds it was alive inside the serial stretches)` of the most costly, a tie with the last too."""
    covered = _covered(stretches)
    by_signature: dict[Any, list[float]] = {}
    for start, end, signature in candidates:
        seconds = covered(end) - covered(start)
        if seconds > 0:
            by_signature.setdefault(signature, []).append(seconds)
    summed = {signature: math.fsum(seconds) for signature, seconds in by_signature.items()}
    least = heapq.nlargest(SERIAL_OWNERS_SHOWN, summed.values())[-1:]
    return [(signature, seconds) for signature, seconds in summed.items() if seconds >= least[0]]


def _sampled_serial(windows, lo: float, hi: float) -> tuple[float, float, list[tuple[float, float]]]:
    """UX-1358: `(sampled s, contended s, merged serial stretches)` of `windows` clipped to the span [lo, hi].

    A window at or under the line beside fewer than `SERIAL_IDLE_CORES` idle host cores (or an unsampled host)
    is contended: the element may have been runnable on more cores than it got, so it is neither serial nor not.
    """
    sampled, contended, stretches = 0.0, 0.0, []
    for a, b, cores, idle, *_ in windows or ():
        a, b = max(a, lo), min(b, hi)
        if b <= a:
            continue
        sampled += b - a
        if cores > SERIAL_CORES_LINE:
            continue
        if idle is None or idle < SERIAL_IDLE_CORES:
            contended += b - a
            continue
        if stretches and stretches[-1][1] >= a:
            stretches[-1] = (stretches[-1][0], max(stretches[-1][1], b))
        else:
            stretches.append((a, b))
    return sampled, contended, stretches


def _innermost_jobs_one(invocations) -> list[tuple[float, float, tuple[float, float]]]:
    """UX-1577 review: the sorted, disjoint stretches in which the innermost live make/ninja `-jN` - the latest
    started of those alive, `(start, end, N)` - asked for one job, each with that invocation's start and end, which two
    of one element share as one (UX-3782: no shard's row decides); a `-j8` sub-make under a `-j1` owns its time. A tie goes to the one ending first, then to the wider: the -j1 claim is
    never made on a tie."""
    order = sorted(invocations)
    times = sorted({t for start, end, *_ in order for t in (start, end)})
    live: list[tuple[float, float, int]] = []
    out: list[tuple[float, float, tuple[float, float]]] = []
    nxt = 0
    for t0, t1 in zip(times, times[1:]):
        while nxt < len(order) and order[nxt][0] <= t0:
            start, end, jobs = order[nxt]
            heapq.heappush(live, (-start, end, -jobs))
            nxt += 1
        while live and live[0][1] <= t0:
            heapq.heappop(live)
        if not live or live[0][2] != -1:
            continue
        make = (-live[0][0], live[0][1])
        if out and out[-1][1] == t0 and out[-1][2] == make:
            out[-1] = (out[-1][0], t1, make)
        else:
            out.append((t0, t1, make))
    return out


def _parent_rows(starts, ends, pids, ppids, boxes) -> list[int]:
    """Each process row's parent row - the instance of `(sandbox, ppid)` started last at or before it and still alive
    then - or -1 when the record carries no such parent."""
    instances: dict[tuple[int, int], list[tuple[float, int]]] = {}
    for row, (start, pid, box) in enumerate(zip(starts, pids, boxes)):
        instances.setdefault((box, pid), []).append((start, row))
    for found in instances.values():
        found.sort()
    parents = []
    for start, ppid, box in zip(starts, ppids, boxes):
        found = instances.get((box, ppid), ())
        at = bisect.bisect_right(found, (start, math.inf)) - 1
        parents.append(found[at][1] if at >= 0 and ends[found[at][1]] >= start else -1)
    return parents


def _held_under(ones: dict[int, tuple[float, float]], owners, parents, innermost) -> dict:
    """UX-3782: per `-j1` invocation of `ones` (`{process row: its start and end}`), the starts and the ends of its
    descending owners, in order; of unknown ancestry, none. An owner is kept only where it shows in a stretch the
    invocation is `innermost` in: another shard's makes only narrow those, and nested makes keep a process about once."""
    under: dict[tuple[float, float], list[tuple[float, float]]] = {}
    for start, end, row in owners:
        current, span = parents[row], (start, end)
        for _ in range(_ANCESTOR_DEPTH):
            if current < 0:
                break
            if current in ones:
                under.setdefault(ones[current], []).append(span)
            current = parents[current]
    held = {make: _reaching(under[make]) for make in list(under)}
    shown: dict[tuple[float, float], list[int]] = {}
    for t0, t1, make in innermost:
        shown.setdefault(make, []).extend(at for at, _a, _b in _shown_in(t0, t1, held.get(make)))
    return {
        make: tuple(array.array("d", (side[at] for at in sorted(set(ats)))) for side in held[make])
        for make, ats in shown.items()
        if ats
    }


def _reaching(spans) -> tuple[array.array, array.array]:
    """The starts and the ends of the intervals that end past every one before them, in order."""
    starts, ends, reach = array.array("d"), array.array("d"), -math.inf
    for a, b in sorted(spans):
        if b > reach:
            starts.append(a)
            ends.append(b)
            reach = b
    return starts, ends


def _shown_in(t0: float, t1: float, held) -> Iterator[tuple[int, float, float]]:
    """The place of each `held` interval that adds to the ones before it inside [t0, t1], and what it adds."""
    if not held:
        return
    starts, ends = held
    reach = t0
    for at in range(bisect.bisect_right(ends, t0), len(ends)):
        if starts[at] >= t1:
            return
        a, b = max(starts[at], reach), min(ends[at], t1)
        if b > a:
            yield at, a, b
            reach = b


def _jobs_one_held(invocations, held: dict) -> list[tuple[float, float]]:
    """UX-1577, Codex on #366: the sorted, disjoint stretches in which the innermost live `-jN` is a `-j1` and an owner
    descending from that invocation (`_held_under`) is alive."""
    if not held:
        return []
    return [
        (a, b) for t0, t1, make in _innermost_jobs_one(invocations) for _at, a, b in _shown_in(t0, t1, held.get(make))
    ]


def _serial_fields(windows, span: tuple[float, float], processes, owners, jobs_one=()) -> dict:
    """UX-1358: sampled serial time, its coverage, and observed process concurrency named apart from it; UX-1577: the
    part of it inside `jobs_one`, `_jobs_one_held`'s stretches."""
    lo, hi = span
    width = hi - lo
    lifetime = math.fsum(end - start for start, end in processes)
    sampled, contended, stretches = _sampled_serial(windows, lo, hi)
    fields = {
        "element_span_s": width,
        # Processes alive, not CPUs busy: a waiting parent counts, a multithreaded process counts once.
        "observed_process_concurrency": (lifetime / width) if width > 0 else None,
        "cpu_sampled_s": sampled,
        "cpu_contended_s": contended,
        "serial_cores_line": SERIAL_CORES_LINE,
        "serial_wall_s": None,
        "serial_share": None,
        "serial_unknown": None,
        "serial_owners": [],
        "observed_process_concurrency_in_serial": None,
        "serial_wall_under_jobs_one_s": None,
    }
    if sampled <= 0:
        fields["serial_unknown"] = "no CPU samples for this element"
        return fields
    if width > 0 and sampled < SERIAL_MIN_COVERAGE * width:
        fields["serial_unknown"] = f"CPU samples cover {sampled / width:.0%} of its span"
        return fields
    if width > 0 and sampled - contended < SERIAL_MIN_COVERAGE * width:
        fields["serial_unknown"] = f"the host had under one idle core for {contended / sampled:.0%} of its sampled time"
        return fields
    serial_s = sum(b - a for a, b in stretches)
    covered = _covered(stretches)
    in_serial = math.fsum(covered(end) - covered(start) for start, end in processes)
    fields.update(
        serial_wall_s=serial_s,
        serial_share=serial_s / (sampled - contended),
        serial_owners=_serial_owners(stretches, owners),
        observed_process_concurrency_in_serial=(in_serial / serial_s) if serial_s > 0 else None,
        serial_wall_under_jobs_one_s=math.fsum(covered(b) - covered(a) for a, b in jobs_one),
    )
    return fields


def _weighted_quantile(ranked: list[tuple[float, float]], at: float) -> float:
    """The first `(value, weight)` of the sorted `ranked` whose running weight reaches `at`."""
    reached = 0.0
    for value, weight in ranked:
        reached += weight
        if reached >= at:
            return value
    return ranked[-1][0]


def _union_s(cuts: list[tuple[float, float]]) -> float:
    """Seconds covered by the union of `cuts`."""
    total, reach = 0.0, float("-inf")
    for a, b in sorted(cuts):
        total += max(0.0, b - max(a, reach))
        reach = max(reach, b)
    return total


class _Runs:
    """`(start, end, element)` runs sorted by start, and per power-of-two length class (UX-1571 review) so a query
    starts at the first run of each class that can still reach its earliest window, not at the trace's first run."""

    def __init__(self, runs):
        self.runs = sorted(runs)
        classes: dict[int, list] = {}
        for run in self.runs:
            classes.setdefault(math.frexp(run[1] - run[0])[1], []).append(run)
        # A run of class `e` is shorter than 2**e, so one starting before `t - 2**e` ends before `t`.
        self.classes = [(2.0**e, rows, [row[0] for row in rows]) for e, rows in sorted(classes.items())]

    def beside_each(self, element: str, windows) -> tuple[list[list[tuple[float, float, str]]], int]:
        """Per window, in `windows`' order, the other elements' runs overlapping it, and the runs visited to find them.

        One sweep per length class: a run joins once its start passes and leaves once a later-starting window starts
        after its end."""
        order = sorted(range(len(windows)), key=lambda i: windows[i][0])
        found: list[list] = [[] for _ in windows]
        visits = 0
        if not order:
            return found, visits
        first = windows[order[0]][0]
        for reach, runs, starts in self.classes:
            live: list = []
            nxt = bisect.bisect_left(starts, first - reach)
            for i in order:
                a, b = windows[i][0], windows[i][1]
                while nxt < len(runs) and runs[nxt][0] < b:
                    if runs[nxt][2] != element and runs[nxt][1] > a:
                        live.append(runs[nxt])
                    nxt, visits = nxt + 1, visits + 1
                visits += len(live)
                live = [run for run in live if run[1] > a]
                found[i].extend(run for run in live if run[0] < b)
        for near in found:
            near.sort()
        return found, visits


class _ActiveIntervals:
    """UX-1397 review 3: when each element was certainly building (`certain`: its closed processes, merged) and when it
    may have been (`maybe`: a lost exit's start to the reuse instant or the trace's end, and every CPU-sampled window).
    Elsewhere it was certainly absent."""

    def __init__(self, processes: dict[str, tuple[array.array, array.array]], maybe=()):
        runs = []
        for element, (starts, ends) in processes.items():
            reach = None
            for a, b in sorted(zip(starts, ends)):
                if reach is not None and a <= reach[1]:
                    reach[1] = max(reach[1], b)
                    continue
                reach = [a, b, element]
                runs.append(reach)
        self.certain = _Runs(tuple(run) for run in runs)
        self.maybe = _Runs(maybe)


def _starved_by_siblings(
    starved: list[tuple[float, float, float]], active: _ActiveIntervals, element: str, reference: float
) -> dict:
    """UX-1397 review: of the starved windows `(t0, t1, cores)`, the part another element was certainly building in, and
    whose; the part only possibly so is unattributed, and the rest is load outside the build."""
    wall, lost, unattributed, unattributed_lost, by_name = 0.0, 0.0, 0.0, 0.0, {}
    certain, maybe = [], []
    if starved:
        certain, maybe = active.certain.beside_each(element, starved)[0], active.maybe.beside_each(element, starved)[0]
    for (a, b, cores), near, near_maybe in zip(starved, certain, maybe):
        cuts = [(max(a, s), min(b, e), name) for s, e, name in near]
        covered = _union_s([(x, y) for x, y, _ in cuts])
        possible = [(max(a, s), min(b, e)) for s, e, _ in near_maybe]
        unknown = _union_s([(x, y) for x, y, _ in cuts] + possible) - covered
        wall += covered
        lost += covered * (1.0 - cores / reference)
        unattributed += unknown
        unattributed_lost += unknown * (1.0 - cores / reference)
        for x, y, name in cuts:
            by_name[name] = by_name.get(name, 0.0) + y - x
    ranked = sorted(by_name.items(), key=lambda kv: (-kv[1], kv[0]))[:STARVED_SIBLINGS_SHOWN]
    return {
        "starved_sibling_wall_s": wall,
        "starved_sibling_lost_s": lost,
        "starved_siblings": [{"element": name, "wall_s": seconds} for name, seconds in ranked],
        "starved_unattributed_wall_s": unattributed,
        "starved_unattributed_lost_s": unattributed_lost,
    }


def _absent_s(windows, element: str, active: _ActiveIntervals) -> list[float]:
    """Per window `(t0, t1, ...)`, its seconds in which every other element was certainly absent."""
    certain = active.certain.beside_each(element, windows)[0]
    maybe = active.maybe.beside_each(element, windows)[0]
    return [
        b - a - _union_s([(max(a, s), min(b, e)) for s, e, _ in (*near, *near_maybe)])
        for (a, b, *_), near, near_maybe in zip(windows, certain, maybe)
    ]


def _taken(cores: float, idle: Optional[float], host: Optional[float], reference: float) -> bool:
    """UX-1571 review: other work held the cores a window below `reference` lacked; unsampled idle or host, never."""
    if idle is None or host is None:
        return False
    return host - idle - cores >= max(STARVED_TAKEN_FLOOR, STARVED_TAKEN_SHARE * (reference - cores))


def _starved_fields(windows, span: tuple[float, float], element: str, others=None) -> dict:
    """UX-1397: sampled wall below the element's own rate with no other element building while other work held the
    cores it lacked, its cost, and the part another element of the trace (`others`: a callable for its
    `_ActiveIntervals`) was certainly building beside it. UX-1571: the rate is read whatever the host idle."""
    lo, hi = span
    clipped = [
        (max(a, lo), min(b, hi), cores, idle, rest[0] if rest else None)
        for a, b, cores, idle, *rest in windows or ()
        if min(b, hi) > max(a, lo)
    ]
    fields = {
        "uncontended_reference": STARVED_REFERENCE_KIND,
        "uncontended_cores": None,
        "starved_wall_s": None,
        "starved_lost_s": None,
        "starved_sibling_wall_s": None,
        "starved_sibling_lost_s": None,
        "starved_siblings": [],
        "starved_unattributed_wall_s": None,
        "starved_unattributed_lost_s": None,
        "starved_unknown": None,
    }
    if not clipped:
        return fields | {"starved_unknown": "no CPU samples for this element"}
    if others is None:
        return fields | {"starved_unknown": "no process intervals to tell when no other element was building"}
    active = others()
    absent = _absent_s(clipped, element, active)
    free = sorted((cores, seconds) for (_, _, cores, *_), seconds in zip(clipped, absent) if seconds > 0)
    free_s = sum(w for _, w in free)
    if free_s < STARVED_MIN_FREE_S:
        return fields | {
            "starved_unknown": f"{free_s:.0f} s sampled with no other element building, under the "
            f"{STARVED_MIN_FREE_S:.0f} s a reference rate needs"
        }
    reference = _weighted_quantile(free, STARVED_REFERENCE_QUANTILE * free_s)
    starved = [
        (a, b, cores)
        for a, b, cores, idle, host in clipped
        if cores < reference and _taken(cores, idle, host, reference)
    ]
    return fields | {
        "uncontended_cores": reference,
        "starved_wall_s": sum(b - a for a, b, _ in starved),
        "starved_lost_s": sum((b - a) * (1.0 - cores / reference) for a, b, cores in starved),
        **_starved_by_siblings(starved, active, element, reference),
    }


def compute_per_element_parallelism(records: list[dict], cpu_windows: Optional[dict] = None) -> list[dict]:
    """UX-32: for each BuildStream element, how much parallelism its own
    native build system actually achieved - the question Plane 2 exists
    to answer, and the one its report did not have a number for.

    Every input is already captured (`UX-11`'s timestamps, `UX-23`'s
    element tags, and the element's own `-jN` sitting verbatim in a
    recorded `cmd`); this only computes over them.

    Only matched records (real start *and* end observed) participate, for
    the same reason `compute_max_concurrency` excludes open ones.
    `cpu_windows` is `element_cpu_windows`' output, the serial fields' input.
    """
    clock = [0]
    configure = _ConfigurePhase()
    state = _PerElementParallelism(cpu_windows, clock, configure)
    for at, record in enumerate(records):
        clock[0] = at
        configure.add(record)
        state.add(record)
    return state.finish()


_THINLTO_INDEX = "-fthinlto-index="
_ANCESTOR_DEPTH = 64  # a DTLTO tree is link -> distributor -> backend; the cap only stops a pid cycle
# UX-1658: DTLTO names a backend's output `<module>.<task>.<link pid>.native.o` (LLVM 22 `LTO.cpp:2299,2365`).
_DTLTO_LINK_PID_RE = re.compile(r"\.\d+\.(\d+)\.native\.o(?=\s|$)")


def _uncovered(start: float, end: float, busy: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """`[start, end]` minus the union of `busy`, as the intervals left."""
    left, reach = [], start
    for a, b in sorted(busy):
        if a > reach:
            left.append((reach, min(a, end)))
        reach = max(reach, b)
    if reach < end:
        left.append((reach, end))
    return left


class _PerElementParallelism:
    """`compute_per_element_parallelism`, one record at a time.

    `UX-297`: what a profile needs from a work process is its two
    timestamps, so those go into per-element `array('d')`s as the
    stream passes; the binary name and the `-jN` are reduced on arrival
    and the command line is not kept. Same arithmetic, same order - the
    elements are profiled in the order the trace first named them,
    which is what the list-based version did with its `defaultdict`.
    """

    def __init__(
        self, cpu_windows: Optional[dict] = None, clock: Optional[list] = None, rows: Optional["_ConfigurePhase"] = None
    ):
        self.clock = clock or [0]
        # UX-1654: the fold's process rows, to find a ThinLTO backend's link; dropped by `resolve`.
        self.rows = rows
        self.lld_rows: set[int] = set()
        self.work_rows, self.work_at = array.array("q"), array.array("q")
        # Codex on #376: every closed row's start, so a reused pid's parent is the instance alive at a backend's start.
        self.noted_rows, self.noted_starts = array.array("q"), array.array("d")
        self.backends: list[tuple[int, float, float, int, str, int]] = []  # the last: the link pid its output names
        self.reshaped: dict[str, int] = {}
        self.starts: dict[str, array.array] = {}
        self.ends: dict[str, array.array] = {}
        self.unclassified: dict[str, dict[str, int]] = {}
        self.requested: dict[str, Optional[int]] = {}
        # UX-1358: every process's span bounds the element; a non-orchestration one can own a serial stretch.
        self.span: dict[str, list[float]] = {}
        # UX-1439, UX-3782: per process row 0, or 1 + the owner's index into `signatures`: four bytes a process.
        self.owners: dict[str, array.array] = {}
        self.signature_ids: dict[str, int] = {}
        # UX-3782: `resolve` leaves a digest per signature, and the texts aside until the report names a few of them.
        self.signatures = array.array("Q")
        self.texts: list = []
        self.processes: dict[str, tuple[array.array, array.array]] = {}
        # UX-1577: each make/ninja `-jN` invocation's start, end, N and process row; owners carry their row too.
        self.jobs: dict[str, tuple[array.array, ...]] = {}
        # Codex on #366: each process row's pid, ppid and sandbox (an index into `sandbox_ids`), for the -j1 ancestry;
        # UX-3782: `resolve` turns them into `held` and drops them, for a chain never leaves its sandbox.
        self.lineage: dict[str, tuple[array.array, array.array, array.array]] = {}
        self.sandbox_ids: dict[str, int] = {}
        self.held: dict[str, dict[tuple[float, float], tuple[array.array, array.array]]] = {}
        # UX-1397 review 3: `(start, reuse instant or None)` of a process with no observed exit.
        self.unexited: dict[str, list[tuple[float, Optional[float]]]] = {}
        self.latest = float("-inf")
        self.cpu_windows = cpu_windows or {}
        self.first: dict[str, int] = {}
        self.unclassified_first: dict[tuple[str, str], int] = {}

    def _signature_id(self, signature: str) -> int:
        return self.signature_ids.setdefault(signature, len(self.signature_ids))

    def _sandbox_id(self, sandbox: str) -> int:
        return self.sandbox_ids.setdefault(sandbox, len(self.sandbox_ids))

    def _note_process(self, r, element: str) -> int:
        """The closed process's row: its span, and the pid, ppid and sandbox its -j1 ancestry is read from."""
        row = len(self.processes[element][0])
        self.processes[element][0].append(r["start_ts"])
        self.processes[element][1].append(r["end_ts"])
        lineage = self.lineage[element]
        lineage[0].append(r.get("pid", -1))
        lineage[1].append(-1 if r.get("ppid") is None else r["ppid"])
        lineage[2].append(self._sandbox_id(r.get("invocation") or element))
        return row

    def add(self, r, facts: Optional[_CommandFacts] = None):
        if r["open"] or r["end_ts"] is None:
            if r.get("start_ts") is not None:
                self.unexited.setdefault(r["element"], []).append((r["start_ts"], r.get("end_bound_ts")))
            return
        self.latest = max(self.latest, r["end_ts"])
        element = r["element"]
        if element not in self.starts:
            self.starts[element] = array.array("d")
            self.ends[element] = array.array("d")
            self.unclassified[element] = {}
            self.requested[element] = None
            self.span[element] = [r["start_ts"], r["end_ts"]]
            self.owners[element] = array.array("I")
            self.processes[element] = (array.array("d"), array.array("d"))
            self.jobs[element] = (array.array("d"), array.array("d"), array.array("l"), array.array("q"))
            self.lineage[element] = (array.array("q"), array.array("q"), array.array("l"))
            self.first[element] = self.clock[0]
        span = self.span[element]
        span[0], span[1] = min(span[0], r["start_ts"]), max(span[1], r["end_ts"])
        row = self._note_process(r, element)
        facts = facts or _CommandFacts(r["cmd"])
        name = facts.binary
        kind = classify_binary(name)
        self._note_thinlto(r, name, kind)
        owner = kind != "orchestration"
        self.owners[element].append(
            1 + self._signature_id(facts.signature.strip()[:_SERIAL_SIGNATURE_CHARS]) if owner else 0
        )
        if kind == "work":
            self.starts[element].append(r["start_ts"])
            self.ends[element].append(r["end_ts"])
        elif kind == "unclassified":
            counts = self.unclassified[element]
            if name not in counts:
                counts[name] = 0
                self.unclassified_first[(element, name)] = self.clock[0]
            counts[name] += 1
        if name in ("make", "gmake", "ninja"):
            match = _REQUESTED_JOBS_RE.search(r["cmd"])
            if match:
                # Highest wins: an element can run several `make`
                # invocations (configure probes, install), and the
                # real build one is the one that asked for the most.
                value = int(match.group(1))
                jobs = self.jobs[element]
                jobs[0].append(r["start_ts"])
                jobs[1].append(r["end_ts"])
                jobs[2].append(value)
                jobs[3].append(row)
                current = self.requested[element]
                self.requested[element] = value if current is None else max(current, value)

    def _note_thinlto(self, r, name: str, kind: str) -> None:
        """UX-1654: a work process's row and slot, an `ld.lld`'s row, a ThinLTO backend's owner row - before they land."""
        if self.rows is None:
            return
        element, row = r["element"], self.clock[0]
        self.noted_rows.append(row)
        self.noted_starts.append(r["start_ts"])
        if kind == "work":
            self.work_rows.append(row)
            self.work_at.append(len(self.starts[element]))
        if _LLD_RE.fullmatch(name):
            self.lld_rows.add(row)
        elif _THINLTO_INDEX in r["cmd"] and kind != "orchestration":
            named = _DTLTO_LINK_PID_RE.search(r["cmd"])
            at = len(self.owners[element])
            self.backends.append((row, r["start_ts"], r["end_ts"], at, element, int(named.group(1)) if named else -1))

    def rekey(self, key_of) -> None:
        _rekey(self.first, key_of)
        _rekey(self.unclassified_first, key_of)

    @staticmethod
    def _waiting_on(rows, backend, lld: set, work_by_key: dict, parent: dict):
        """The work slots of every ancestor alive when a ThinLTO backend started, or None with no `ld.lld` among them.

        UX-1658: a chain broken by an unrecorded (static) distributor is walked again from the link its output names."""
        index = (lld, work_by_key, parent)
        slots = _PerElementParallelism._walk(rows, backend, index, rows.rows_ppid[backend[0]], named=False)
        if slots is None and backend[5] >= 0:
            slots = _PerElementParallelism._walk(rows, backend, index, backend[5], named=True)
        return slots

    @staticmethod
    def _walk(rows, backend, index: tuple, current: int, named: bool):
        """The slots up from `current`, or None with no `ld.lld`; a `named` walk needs `current` a link alive then."""
        lld, work_by_key, parent = index
        row, start, _, _, element, _ = backend
        sandbox = rows.rows_sandbox[row]
        slots, linked = [], False
        for _ in range(_ANCESTOR_DEPTH):
            if current == rows._NO_PARENT:
                break
            key = rows._key(sandbox, current)
            hit = next((w for w in work_by_key.get(key, ()) if w[4] == element and w[1] <= start <= w[2]), None)
            if hit is None:
                if named and not slots:
                    return None  # the named pid is no link alive at the backend's start
                current = _PerElementParallelism._parent_at(parent, key, start, rows._NO_PARENT)
                continue
            if named and not slots and hit[0] not in lld:
                return None
            slots.append(hit[3])
            linked = linked or hit[0] in lld
            current = rows.rows_ppid[hit[0]]
        return slots if linked else None

    @staticmethod
    def _parent_at(parent: dict, key: int, start: float, none: int) -> int:
        """The ppid of the instance of `key` that started last at or before `start`; the last writer's if none did."""
        found = parent.get(key)
        if found is None:
            return none
        if isinstance(found, int):
            return found
        last, timed = found
        best = max((t for t in timed if t[0] <= start), default=None)
        return last if best is None else best[1]

    def resolve(self, aside: Optional[str] = None) -> None:
        """The answers that need a process's ancestry, read here and the ancestry dropped (UX-3782). Idempotent."""
        self._resolve_backends()
        if self.signature_ids:
            texts, self.signature_ids = self.signature_ids, {}
            self.signatures.extend(map(_digest, texts))
            self.texts.append(_put_aside(((_digest(text), text) for text in texts), aside))
        lineage, self.lineage, self.sandbox_ids = self.lineage, {}, {}
        for element, pids in lineage.items():
            jobs = self.jobs[element]
            ones = {row: (start, end) for start, end, width, row in zip(*jobs) if width == 1}
            if ones:
                columns = self.processes[element]
                parents = _parent_rows(*columns, *pids)
                owners = ((*span, row) for row, span in enumerate(zip(*columns)) if self.owners[element][row])
                self.held[element] = _held_under(ones, owners, parents, _innermost_jobs_one(zip(*jobs[:3])))
        self.jobs = {element: jobs[:3] for element, jobs in self.jobs.items()}

    def _resolve_backends(self) -> None:
        """UX-1654: a DTLTO backend belongs to the `ld.lld` that spawned it, which it is not a separate owner beside.

        The backend's wall is already inside the link's, so its owner entry is dropped (the link's stands) and every
        work ancestor of it - the link, the clang driver above it - keeps only the stretches with no backend alive.
        A backend counts from its start: a pid reused later does not start inside the old link. Idempotent."""
        backends, rows, lld, work_rows, work_at = self.backends, self.rows, self.lld_rows, self.work_rows, self.work_at
        noted = zip(self.noted_rows, self.noted_starts)
        self.backends, self.rows, self.lld_rows = [], None, set()
        self.work_rows, self.work_at = array.array("q"), array.array("q")
        self.noted_rows, self.noted_starts = array.array("q"), array.array("d")
        if not (backends and lld and rows):
            return
        work_by_key: dict[int, list] = {}
        for row, at in zip(work_rows, work_at):
            element = rows.elements[row]
            entry = (row, self.starts[element][at], self.ends[element][at], at, element)
            work_by_key.setdefault(rows._key(rows.rows_sandbox[row], rows.rows_pid[row]), []).append(entry)
        parent: dict = {
            rows._key(rows.rows_sandbox[i], rows.rows_pid[i]): rows.rows_ppid[i] for i in range(len(rows.rows_pid))
        }
        timed: dict[int, list] = {}
        for row, begun in noted:
            timed.setdefault(rows._key(rows.rows_sandbox[row], rows.rows_pid[row]), []).append(
                (begun, rows.rows_ppid[row])
            )
        for key, instances in timed.items():
            if len(instances) > 1:
                parent[key] = (parent[key], instances)
        covered: dict[str, dict[int, list[tuple[float, float]]]] = {}
        for backend in backends:
            slots = self._waiting_on(rows, backend, lld, work_by_key, parent)
            if slots is None:
                continue
            _, start, end, owner_at, element, _ = backend
            self.owners[element][owner_at] = 0
            for at in slots:
                covered.setdefault(element, {}).setdefault(at, []).append((start, end))
        self._split(covered)

    def _split(self, covered: dict) -> None:
        """Each waiting work interval becomes the stretches with no backend of it alive."""
        for element, busy in covered.items():
            starts, ends = array.array("d"), array.array("d")
            for at, (a, b) in enumerate(zip(self.starts[element], self.ends[element])):
                for x, y in _uncovered(a, b, busy[at]) if at in busy else [(a, b)]:
                    starts.append(x)
                    ends.append(y)
            self.reshaped[element] = self.reshaped.get(element, 0) + len(starts) - len(self.starts[element])
            self.starts[element], self.ends[element] = starts, ends

    def absorb(self, other: "_PerElementParallelism") -> None:
        for element, delta in other.reshaped.items():
            self.reshaped[element] = self.reshaped.get(element, 0) + delta
        known = len(self.signatures)
        self.signatures.extend(other.signatures)
        self.texts += other.texts
        for element in other.starts:
            theirs = other.owners[element]
            theirs = array.array("I", (at and at + known for at in theirs)) if known else theirs
            held = other.held.get(element) or {}
            if element not in self.starts:
                self.starts[element] = other.starts[element]
                self.ends[element] = other.ends[element]
                self.span[element] = other.span[element]
                self.unclassified[element] = other.unclassified[element]
                self.requested[element] = other.requested[element]
                self.processes[element] = other.processes[element]
                self.jobs[element] = other.jobs[element]
                self.first[element] = other.first[element]
                self.owners[element] = theirs
                self.held[element] = held
                continue
            self.starts[element].extend(other.starts[element])
            self.ends[element].extend(other.ends[element])
            span, own = self.span[element], other.span[element]
            span[0], span[1] = min(span[0], own[0]), max(span[1], own[1])
            counts = self.unclassified[element]
            for name, count in other.unclassified[element].items():
                counts[name] = counts.get(name, 0) + count
            requested = [value for value in (self.requested[element], other.requested[element]) if value is not None]
            self.requested[element] = max(requested, default=None)
            for column, values in zip(self.processes[element], other.processes[element]):
                column.extend(values)
            mine = self.held.setdefault(element, {})
            for make, found in held.items():
                both = (
                    [*zip(*mine[make]), *zip(*found)] if make in mine else None
                )  # two sandboxes' makes at one instant
                mine[make] = _reaching(both) if both else found
            for column, values in zip(self.jobs[element], other.jobs[element]):
                column.extend(values)
            self.owners[element].extend(theirs)
            self.first[element] = min(self.first[element], other.first[element])
        _absorb_first(self.unclassified_first, other.unclassified_first)
        for element, lost in other.unexited.items():
            self.unexited.setdefault(element, []).extend(lost)
        self.latest = max(self.latest, other.latest)

    def reorder(self) -> None:
        self.starts = _first_seen(self.starts, self.first)
        for element, counts in self.unclassified.items():
            self.unclassified[element] = {
                name: counts[name] for name in sorted(counts, key=lambda n: self.unclassified_first[(element, n)])
            }

    def _active(self) -> _ActiveIntervals:
        """Closed processes are certain. A lost exit is only possible: from its start to the trace's last finish when
        nothing bounds it, to the reuse instant when a reused pid does. Every CPU-sampled window is possible too."""
        maybe = []
        for element, lost in self.unexited.items():
            for at, bound in lost:
                maybe.append((at, max(at, self.latest if bound is None else bound), element))
        for element, rows in self.cpu_windows.items():
            maybe.extend((a, b, element) for a, b, *_ in rows)
        return _ActiveIntervals(self.processes, maybe)

    def _name_owners(self, profiles: list[dict]) -> None:
        """Each profile's serial owners by their text, a tie by it too, and the most costly kept."""
        named = {digest: "" for profile in profiles for digest, _seconds in profile["serial_owners"]}
        for digest, text in itertools.chain.from_iterable(map(_put_back, self.texts if named else ())):
            if digest in named:
                named[digest] = text
        for profile in profiles:
            ranked = sorted(((-seconds, named[digest]) for digest, seconds in profile["serial_owners"]))
            profile["serial_owners"] = [
                {"signature": text, "wall_s": -seconds} for seconds, text in ranked[:SERIAL_OWNERS_SHOWN]
            ]

    def finish(self):
        self.resolve()
        profiles = []
        active = functools.cache(self._active)
        for element in self.starts:
            work_intervals = list(zip(self.starts[element], self.ends[element]))
            unclassified = self.unclassified[element]
            requested_jobs = self.requested[element]
            profile = _concurrency_profile(work_intervals)
            owners = zip(*self.processes[element], self.owners[element])
            serial = _serial_fields(
                self.cpu_windows.get(element),
                (self.span[element][0], self.span[element][1]),
                list(zip(*self.processes[element])),
                ((start, end, self.signatures[at - 1]) for start, end, at in owners if at),
                _jobs_one_held(zip(*self.jobs[element]), self.held.get(element, {})),
            )
            profiles.append(
                {
                    "element": element,
                    "work_process_count": len(work_intervals) - self.reshaped.get(element, 0),
                    "peak_work_concurrency": profile["peak"],
                    "mean_work_concurrency": profile["mean"],
                    "work_span_s": profile["span_s"],
                    "work_process_lifetime_s": profile["total_lifetime_s"],
                    "requested_jobs": requested_jobs,
                    # `UX-894`: the recipe's own `-jN` stays published -
                    # it is what a recipe author edits - but it is no
                    # longer the denominator. The element's *resolved*
                    # width is in `graph.json`, which the capture writes
                    # after this report, so these three are filled by
                    # `bga.plane2.apply_resolved_widths` the first time a
                    # graph is in hand. Absent, not a guess: an element
                    # with no resolved width gets no ratio. Note the ratio
                    # is NOT on its own the finding - an element pinned to
                    # one job achieves 100% of what it was granted while
                    # being exactly the problem. See `findings` below.
                    "resolved_jobs": None,
                    "jobs_denominator": None,
                    "achieved_vs_requested": None,
                    "unclassified_binaries": dict(sorted(unclassified.items(), key=lambda kv: -kv[1])),
                    # UX-1358: sampled wall time at <= SERIAL_CORES_LINE cores busy, or unknown and why.
                    **serial,
                    **_starved_fields(
                        self.cpu_windows.get(element),
                        (self.span[element][0], self.span[element][1]),
                        element,
                        active,
                    ),
                }
            )
        self._name_owners(profiles)
        # Two distinct real findings, decided across the whole trace rather
        # than per element in isolation:
        #
        #  - `pinned_to_one_job`: this element asked for `-j1` while other
        #    elements in the same build asked for more. That is the
        #    `notparallel: True` case (UX-31), and it is invisible to any
        #    achieved-vs-requested ratio, because an element pinned to one
        #    job gets exactly what it asked for.
        #  - `underachieved_requested_jobs`: this element asked for real
        #    parallelism and got essentially none - a serializing Makefile, a
        #    dependency chain inside the element, or contention.
        peak_requested = max(
            (p["requested_jobs"] for p in profiles if p["requested_jobs"] is not None),
            default=None,
        )
        for profile in profiles:
            requested = profile["requested_jobs"]
            findings = []
            if requested == 1 and peak_requested is not None and peak_requested > 1:
                findings.append("pinned_to_one_job")
            elif (
                requested is not None
                and requested > 1
                and profile["peak_work_concurrency"] < requested * _UNDERPARALLEL_RATIO
            ):
                findings.append("underachieved_requested_jobs")
            profile["findings"] = findings
        profiles.sort(key=lambda p: -p["work_span_s"])
        return profiles


def assess_element_attribution(by_element: dict[str, int]) -> dict:
    """UX-56: is the per-element split real, or did every process land in
    one bucket that is not an element?

    Plane 2 tags each traced process with an element name taken from
    bwrap's `--dir` option, whose last path segment is the element in
    BuildStream's *default* build-root layout - which is what every
    project in `examples/` uses. A real project may set its own
    `build-root`, and `freedesktop-sdk` does: `/buildstream-build`. On a
    real 127,630-process capture of it, **126,871 processes (99.4%) were
    tagged `buildstream-build`**, one bucket that is not an element, and
    every per-element number in this report was therefore a whole-build
    number wearing an element's name - `peak_work_concurrency` 1019
    against 4 requested jobs, `achieved_vs_requested` 254.75, and 44,145
    seconds of "recoverable" time inside a 2,796-second build.

    The test is deliberately narrow and syntactic: a BuildStream element
    name ends in `.bst`. Nothing else in this report can tell a real
    element name from a directory that happens to be named after one, and
    a heuristic that tried would fail in the direction that matters -
    publishing per-element figures nobody can act on.

    Returns a dict; `reliable` false means every consumer should refuse
    the per-element view rather than render it (this repository's
    established posture since `UX-46`: refuse rather than guess).
    """
    total = sum(by_element.values())
    recognized = {k: v for k, v in by_element.items() if k.endswith(".bst")}
    recognized_processes = sum(recognized.values())
    largest = max(by_element.items(), key=lambda kv: kv[1], default=(None, 0))
    unrecognized = {k: v for k, v in by_element.items() if not k.endswith(".bst")}
    largest_unrecognized = max(unrecognized.items(), key=lambda kv: kv[1], default=(None, 0))

    # UX-66: validity and coverage are different properties, and the
    # original rule (`recognized_processes == total`) conflated them.
    #
    # That was right when the measured answer was 0.6% and every
    # per-element figure was fiction. After `UX-64` it is wrong: round 8
    # measured 86.1% of processes correctly named, every resolved name
    # valid against the declared graph, and the residue sitting in an
    # explicitly *unresolved* bucket - and the report still refused,
    # citing `components/bison.bst`, which is an element, as evidence
    # that attribution had failed.
    #
    # So the question a consumer needs answered is "are the names I have
    # real?", not "do I have all of them". Coverage is reported
    # separately, the way `UX-45` reports measured CPU time and `UX-63`
    # measured memory: a partial measurement is published with its
    # coverage, not withheld.
    usable = bool(recognized) and recognized_processes > 0
    share = recognized_processes / total if total else 0.0
    note = None
    if not by_element:
        note = "no process carried an element tag at all"
    elif not usable:
        note = (
            f"none of {total} traced processes carry a name that looks like a "
            f"BuildStream element (ending in '.bst'); the largest bucket is "
            f"{largest[0]!r} with {largest[1]} processes. The element tag "
            "comes from bwrap's --dir, which is the element only under "
            "BuildStream's default build-root layout - a project that "
            "sets its own build-root collapses every element into one "
            "bucket. Per-element figures in this report are not per-"
            "element and must not be read as such."
        )
    elif recognized_processes < total:
        note = (
            f"{recognized_processes} of {total} traced processes ({share:.1%}) "
            f"are attributed to a named element; the remaining "
            f"{total - recognized_processes} are in the unresolved bucket "
            f"{largest_unrecognized[0]!r}, whose sandbox could not be matched "
            "to exactly one element. Per-element figures below "
            "cover the attributed share only - they are correct for the "
            "elements named, and silent about the rest."
        )
    return {
        # Whether the names present are real element names. False means
        # refuse the per-element view entirely.
        "reliable": usable,
        "tagged_processes": total,
        "recognized_processes": recognized_processes,
        # UX-66: coverage, published rather than folded into `reliable`.
        "attributed_share": share,
        "unattributed_processes": total - recognized_processes,
        "unresolved_bucket": largest_unrecognized[0],
        "recognized_elements": sorted(recognized),
        "largest_bucket": largest[0],
        "largest_bucket_processes": largest[1],
        "note": note,
    }


def compute_max_concurrency(records: list[dict]) -> int:
    """A real sweep over process intervals - matched (start+end known)
    records only. Open (unmatched) records are deliberately excluded,
    not extended to the trace's last timestamp: a real run against
    examples/05-cmake-cpp-toolchain showed every open record is a `sh -c
    '<single command>'` wrapper whose *own* process exits via `_exit()`
    once its forked child (the real command) completes - `_exit()`
    bypasses libc's normal exit path, so `__attribute__((destructor))`
    never fires for it (see hook.c's own header for the confirmed
    mechanism). Such a wrapper is typically done in milliseconds, not
    "still running" - extending it to the trace's last timestamp (an
    earlier version of this function did exactly that) produced a
    max_concurrency of 24 for a real `-j4` build, an obviously inflated,
    physically implausible number. Excluding them instead makes this
    figure a real, honest lower bound rather than a false one."""
    state = _MaxConcurrency()
    for record in records:
        state.add(record)
    return state.finish()


class _MaxConcurrency:
    """`compute_max_concurrency`, one record at a time.

    `UX-297`: the sweep needs two timestamps per matched process and
    nothing else, so it keeps two `array('d')` - 16 bytes a process
    against the ~1.2 kB the record itself costs - and never holds the
    records.
    """

    def __init__(self):
        self.starts = array.array("d")
        self.ends = array.array("d")
        self.runs: list[tuple[array.array, array.array]] = []  # UX-3782: settled shards' own, each column sorted

    def add(self, record):
        if record["open"]:
            return
        self.starts.append(record["start_ts"])
        self.ends.append(record["end_ts"])

    def settle(self) -> None:
        """This shard's columns sorted, so `finish` merges them and copies none."""
        if self.starts:
            self.runs.append((array.array("d", sorted(self.starts)), array.array("d", sorted(self.ends))))
            self.starts, self.ends = array.array("d"), array.array("d")

    def absorb(self, other: "_MaxConcurrency") -> None:
        self.starts.extend(other.starts)
        self.ends.extend(other.ends)
        self.runs.extend(other.runs)

    def finish(self):
        """The same sweep, walked over two sorted arrays.

        The list-of-points version built one tuple per endpoint - two
        per process, ~29 MB on a 200,000-process trace, allocated at
        the exact moment the aggregates are all live. Two sorted arrays
        and two cursors give the identical answer with no allocation
        past the sort: an end at the same timestamp as a start is taken
        first, which is what `sort(key=(ts, delta))` did with `-1`
        ordering before `+1`.
        """
        self.settle()
        ends = heapq.merge(*(ends for _starts, ends in self.runs))
        current = peak = 0
        closing = next(ends, math.inf)
        for start in heapq.merge(*(starts for starts, _ends in self.runs)):
            while closing <= start:
                current -= 1
                closing = next(ends, math.inf)
            current += 1
            if current > peak:
                peak = current
        return peak


# UX-105: the four bytes that start every ELF file, and the program
# header type that means "this binary asks the dynamic linker to run
# it". A binary with no `PT_INTERP` never invokes `ld.so`, so
# `LD_PRELOAD` never reaches it and the hook cannot record it - which is
# the whole of Plane 2's blind spot, and it is knowable from the file
# before anything runs.
_ELF_MAGIC = b"\x7fELF"
_PT_INTERP = 3
_ET_EXEC = 2


def classify_elf(path: str) -> Optional[str]:
    """`"static"` | `"dynamic"` | `"library"` | None for a non-ELF file.

    Pure stdlib: a 64-byte header, then the program header table, read
    with `struct`. No new dependency for what is a fixed, documented
    layout - and one this repository can afford to get exactly right
    rather than approximately. 32- and 64-bit, either endianness,
    because a cross-built sysroot is exactly the case where this
    question matters.

    **`e_type` decides as much as `PT_INTERP` does**, and finding that
    out was the first thing running it taught: `examples/06`'s staged
    glibc toolchain reported five "static executables" that are
    `ld-linux-x86-64.so.2` and three copies of `liblto_plugin.so`.
    Shared objects have no `PT_INTERP` either - they are loaded, not
    exec'd - so `PT_INTERP` alone calls every library on the system a
    static binary.

    So:

    - `ET_EXEC` without `PT_INTERP` -> **static**: a classic static
      executable, the thing `LD_PRELOAD` cannot reach.
    - anything with `PT_INTERP` -> **dynamic**, `ET_EXEC` or PIE alike.
    - `ET_DYN` without `PT_INTERP` -> **library**, reported separately.

    The last bucket carries the one real ambiguity, stated rather than
    resolved: a *static-PIE* executable is `ET_DYN` with no `PT_INTERP`
    and is indistinguishable from a shared object without parsing the
    dynamic section for `DT_SONAME`/`DT_NEEDED`. Static-PIE is rare and a
    library is not; counting the bucket as libraries under-reports the
    blind spot rather than over-reporting it, which is the safe
    direction for a number whose whole job is to say "the trace may be
    missing something".

    A file that cannot be read, or is truncated mid-header, returns
    None: "not classifiable" and "not static" are different answers and
    only one of them is safe to act on.
    """
    try:
        with open(path, "rb") as handle:
            header = handle.read(64)
            if len(header) < 20 or header[:4] != _ELF_MAGIC:
                return None
            is_64 = header[4] == 2
            endian = "<" if header[5] == 1 else ">"
            e_type = struct.unpack_from(endian + "H", header, 16)[0]
            if is_64:
                phoff, phentsize, phnum = (
                    struct.unpack_from(endian + "Q", header, 32)[0],
                    *struct.unpack_from(endian + "HH", header, 54),
                )
            else:
                phoff, phentsize, phnum = (
                    struct.unpack_from(endian + "I", header, 28)[0],
                    *struct.unpack_from(endian + "HH", header, 42),
                )
            if not phnum:
                # No program headers at all: a relocatable object or a
                # static library, not an executable this can speak about.
                return None
            handle.seek(phoff)
            table = handle.read(phentsize * phnum)
            for index in range(phnum):
                entry = table[index * phentsize : (index + 1) * phentsize]
                if len(entry) < 4:
                    break
                if struct.unpack_from(endian + "I", entry, 0)[0] == _PT_INTERP:
                    return "dynamic"
            return "static" if e_type == _ET_EXEC else "library"
    except (OSError, struct.error):
        return None


def _shebang_interpreter(path: str) -> Optional[str]:
    """The interpreter a `#!` script names, or None.

    One level only, deliberately (`UX-105` scopes deeper chains out): a
    script is classified as whatever its interpreter is, because that is
    the process that actually execs and therefore the process the hook
    either sees or does not.
    """
    try:
        with open(path, "rb") as handle:
            first = handle.readline(256)
    except OSError:
        return None
    if not first.startswith(b"#!"):
        return None
    parts = first[2:].decode("utf-8", "replace").split()
    if not parts:
        return None
    # `#!/usr/bin/env python3` names the interpreter in the second word.
    if os.path.basename(parts[0]) == "env" and len(parts) > 1:
        return parts[1]
    return parts[0]


def census_static_executables(root: str) -> dict:
    """Every executable under `root`, classified.

    Returns `{"static": [paths], "dynamic": int, "libraries": int,
    "unclassified": int, "scripts": int}` with paths relative to `root`,
    sorted - two scans of one tree must produce identical output, and a
    set would not.

    Symlinks are followed to classify but reported at the name that was
    walked, since that is the name a build command would exec. A symlink
    loop or a dangling link is unclassified rather than an error: a
    census that dies on a broken link in a staged sysroot is a census
    nobody runs.
    """
    static: list[str] = []
    dynamic = libraries = unclassified = scripts = 0
    if not os.path.isdir(root):
        return {"static": [], "dynamic": 0, "libraries": 0, "unclassified": 0, "scripts": 0}
    for current, _dirs, files in os.walk(root):
        for name in sorted(files):
            path = os.path.join(current, name)
            try:
                if not os.access(path, os.X_OK) or not os.path.isfile(path):
                    continue
            except OSError:
                continue
            verdict = classify_elf(path)
            if verdict is None:
                interpreter = _shebang_interpreter(path)
                if interpreter is None:
                    unclassified += 1
                    continue
                # A script is whatever its interpreter is - that is the
                # process that execs, and so the one the hook sees or
                # does not. The interpreter is resolved inside this same
                # root when it is there, since that is what the sandbox
                # would run.
                scripts += 1
                staged = os.path.join(root, interpreter.lstrip("/"))
                verdict = classify_elf(staged)
                if verdict is None:
                    unclassified += 1
                    continue
            if verdict == "static":
                static.append(os.path.relpath(path, root))
            elif verdict == "library":
                libraries += 1
            else:
                dynamic += 1
    return {
        "static": sorted(static),
        "dynamic": dynamic,
        # Shared objects with the executable bit, which every sysroot
        # has. Counted, not listed: they are not programs a build execs.
        "libraries": libraries,
        "unclassified": unclassified,
        "scripts": scripts,
    }


_ELEMENT_YAML_CACHE: dict[tuple, Optional[dict]] = {}


def read_element_yaml(path: str) -> Optional[dict]:
    """One parse of one `.bst` file, shared by every reader that wants one.

    `None` means "could not be read", which is not the same answer as an
    element that declares nothing - both callers here already
    distinguished the two and keep doing so.

    UX-168: the census parsed each element file twice, once for its
    declared build dependencies and once for its local sources, and YAML
    parsing was where its time went: 5.0s of 5.9s under cProfile on a
    synthetic 1,000-element project. The cache is keyed on the file's
    mtime and size as well as its path, so a project edited between two
    calls inside one process is re-read rather than remembered wrong.

    UX-77: `yaml` stays imported inside the function. A module-scope
    import made `bga capture --help` fail outright on an install without
    PyYAML, and that is still true here.
    """
    import yaml

    try:
        stat = os.stat(path)
    except OSError:
        return None
    key = (path, stat.st_mtime_ns, stat.st_size)
    if key in _ELEMENT_YAML_CACHE:
        return _ELEMENT_YAML_CACHE[key]
    try:
        with open(path, encoding="utf-8") as handle:
            # libyaml's loader wherever the binding was built with it;
            # the pure-Python scanner is several times slower and this
            # is the census's dominant cost.
            loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
            data = yaml.load(handle, Loader=loader) or {}
    except (OSError, yaml.YAMLError):
        data = None
    else:
        data = data if isinstance(data, dict) else {}
    _ELEMENT_YAML_CACHE[key] = data
    return data


def _local_source_paths(project_dir: str, element: str) -> list[str]:
    """The directories an element stages from its own `local` sources.

    Read from the `.bst` file for the same reason
    `read_declared_build_deps` reads its own: this must work against a
    project directory without invoking BuildStream. Only `local`
    sources - a `git` or `tar` source is not on disk before a fetch, and
    a census that silently skipped one would be worse than one that says
    it only sees local sources.
    """
    path = os.path.join(elements_dir_for(project_dir), element)
    data = read_element_yaml(path)
    if data is None:
        return []
    paths = []
    for source in data.get("sources") or []:
        if isinstance(source, dict) and source.get("kind") == "local":
            local = source.get("path")
            if local:
                paths.append(os.path.join(project_dir, local))
    return paths


def census_spine_verdicts(project_dir: str) -> dict[str, bool]:
    """UX-113: `{element: does the hook need help here}`, from the census.

    True where the element's sandbox stages at least one static
    executable - the case the `LD_PRELOAD` hook structurally cannot see.
    An element the census cannot assess is simply absent, and the shim
    traces what it has no verdict for: "not assessed" and "assessed and
    clean" are different claims, and only one of them is safe to skip.

    Returns `{}` on any failure, which the shim reads as "no census" and
    therefore traces everything - the safe direction for a policy whose
    whole purpose is to not lose coverage.
    """
    try:
        elements = discover_element_names(project_dir)
        if not elements:
            return {}
        census = census_project(project_dir, elements)
    except (OSError, ValueError):
        return {}
    # `UX-376`: recorded on the function so the caller can say *why* an
    # element is traced without running the census a second time - it is
    # the expensive step (`UX-183` measured minutes on freedesktop-sdk).
    census_spine_verdicts.last_unassessable = set(census.get("elements_unassessable") or ())
    # `UX-376`: an unassessable element gets the spine. The docstring
    # above always said "not assessed" and "assessed and clean" are
    # different claims and only one is safe to skip - and until this
    # item every element was reported as assessed, because the census
    # answered from local sources for elements whose sandboxes are
    # mostly built. Measured on a fixture where one element produces a
    # `-static` tool and a later one runs it 200 times: `auto` traced 21
    # processes of 221 and printed "the spine is not needed".
    return {
        element: bool(entry.get("static_count")) or not entry.get("assessable", True)
        for element, entry in (census.get("per_element") or {}).items()
    }


def format_census_coverage(project_dir: str, verdicts: dict[str, bool], unassessable: Optional[set[str]] = None) -> str:
    """One line naming what `--trace-spine=auto` decided, and on what.

    `UX-160` item 3. The unassessed count is the number that matters:
    those elements are traced by the fail-safe, so a large one means
    `auto` is really `on` and the build is paying full spine price.
    Until `UX-108` measures that price, this line is the user's only
    hint that it is being charged.
    """
    declared = discover_element_names(project_dir)
    unassessable = set(unassessable or ())
    assessed = len(verdicts) - len(unassessable & set(verdicts))
    # `UX-376`: the two reasons an element gets the spine, counted
    # apart. They are different facts and a reader should do different
    # things about them: "something static is staged here" is a
    # property of the project, and "part of what will be staged here
    # does not exist yet" is a limit of the instrument.
    static = sum(1 for element, needs in verdicts.items() if needs and element not in unassessable)
    produced = len(unassessable & set(verdicts))
    unassessed = max(0, len(declared) - len(verdicts))
    # UX-168 item 5: "0 with static binaries (spine traced)" made the
    # parenthetical describe the zero elements, which is a riddle.
    # `UX-376`: and the sentence must not claim more than the census
    # can support. "None with static binaries (the spine is not needed)"
    # was printed for a build in which the spine was the difference
    # between 21 processes and 221, because the tool the build produced
    # was outside what a census of `local` sources can see.
    if static:
        line = (
            f"Census: {assessed} of {len(declared)} element(s) assessed, "
            f"{static} with static binaries (those get the spine)"
        )
    elif assessed:
        line = f"Census: {assessed} of {len(declared)} element(s) assessed, none of those staged a static binary"
        # `UX-376` removed this parenthetical because it had been
        # printed for a build where the spine was the difference
        # between 21 processes and 221 - but it removed it from the
        # case that *can* support it too. The claim is sound exactly
        # when the census saw the whole project: every declared element
        # assessed, none deferred to what the build produces, none
        # skipped. That is the reader's all-clear and it is true there.
        # UX-3062: under bazel it is, whatever is staged.
        if not produced and not unassessed and "bazel_build" not in read_element_kinds(project_dir).values():
            line += " (the spine is not needed)"
    else:
        line = f"Census: 0 of {len(declared)} element(s) could be assessed"
    if produced:
        line += (
            f"; {produced} stage what this build produces and cannot be assessed before it runs - those get the spine"
        )
    if unassessed:
        line += f"; {unassessed} unassessed and therefore traced by default - `auto` is behaving as `on` for those"
    return line


def census_project(project_dir: str, elements: list[str]) -> dict:
    """UX-105: which elements have a static executable in their sandbox,
    and which are therefore invisible to Plane 2 in part or in whole.

    Every Plane 2 report carries the same footnote - statically-linked
    processes ran but produced no trace entry, and the hook "cannot
    detect its own absence". It is honest and useless in equal measure:
    it fires identically on a capture that missed nothing and one that
    missed everything. `examples/01`'s manual elements run static
    busybox and their Plane 2 capture is empty; only a reader who knows
    the staging script would guess why.

    An element's sandbox holds what its own sources stage *and* what its
    build dependencies stage, so the census propagates over the declared
    build closure. Reported per element, so the disclaimer can name the
    element rather than the toolchain.

    **What this bounds, and what it does not.** It reads the project's
    own `local` sources - the files on disk before anything runs. A
    binary arriving from a remote artifact cache is not visible to it,
    and neither is one produced by the build. So a zero here is "nothing
    this project stages is static", not "nothing static will run"; the
    honest limit `UX-105` names, and the one `UX-106`'s spine is for.

    A staged-but-never-exec'd static binary inflates the *risk* count,
    not the *missed process* count - this bounds what the hook can miss,
    and only a spine measures what it did.
    """
    declared = read_declared_build_deps(project_dir, elements)
    own: dict[str, dict] = {}
    # UX-183: on freedesktop-sdk this walks every `local` source of every
    # element before the build starts - minutes, behind one phase line.
    census_tick = progress.ticker("census", total=len(elements))
    for index, element in enumerate(elements, 1):
        census_tick.step(index)
        merged = {"static": [], "dynamic": 0, "libraries": 0, "unclassified": 0, "scripts": 0}
        for root in _local_source_paths(project_dir, element):
            counted = census_static_executables(root)
            merged["static"].extend(counted["static"])
            for key in ("dynamic", "libraries", "unclassified", "scripts"):
                merged[key] += counted[key]
        merged["static"] = sorted(set(merged["static"]))
        own[element] = merged
    census_tick.done()

    # UX-168: the closure was recomputed from scratch for every element,
    # and recursively, so a project whose graph is a chain cost O(V*E)
    # and needed one Python frame per link. Measured on a synthetic
    # 1,000-element project (each element depending on the previous
    # five): 2.04s before this memo.
    closures: dict[str, set[str]] = {}

    def _closure(element: str) -> set[str]:
        """Everything reachable from `element` over declared build deps.

        Plain iterative reachability, short-circuited by `closures`
        wherever a dependency's own answer is already complete. Written
        so a dependency cycle cannot mislead it: every entry it stores
        is a *finished* reachable set, so consuming one is always safe -
        which a post-order memo would not be.
        """
        cached = closures.get(element)
        if cached is not None:
            return cached
        seen: set[str] = set()
        stack = list(declared.get(element) or [])
        while stack:
            dependency = stack.pop()
            if dependency in seen:
                continue
            seen.add(dependency)
            memo = closures.get(dependency)
            if memo is not None:
                seen.update(memo)
            else:
                stack.extend(declared.get(dependency) or [])
        closures[element] = seen
        return seen

    def _prime_closures() -> None:
        """Resolve dependencies before dependents, so each `_closure`
        walk stops at the first memo instead of re-walking the tree.

        Without this the saving depends on the order `elements` happens
        to arrive in; a list in reverse dependency order would memoize
        every answer and still walk the whole graph for each one.
        """
        visited: set[str] = set()
        for root in list(declared):
            if root in visited:
                continue
            stack = [(root, iter(declared.get(root) or []))]
            visited.add(root)
            while stack:
                name, pending = stack[-1]
                for dependency in pending:
                    if dependency in visited:
                        continue
                    visited.add(dependency)
                    stack.append((dependency, iter(declared.get(dependency) or [])))
                    break
                else:
                    stack.pop()
                    _closure(name)

    _prime_closures()

    # `UX-376`: which dependencies this build produces rather than
    # stages. Read once for the whole census.
    kinds = read_element_kinds(project_dir)

    per_element = {}
    for element in elements:
        static = set(own[element]["static"])
        staged_by = {name: sorted(own.get(name, {}).get("static") or []) for name in _closure(element)}
        for names in staged_by.values():
            static.update(names)
        # `UX-376`: what this element's sandbox will hold that the
        # census never saw. It reads `local` sources - files on disk
        # before anything runs - so a dependency whose artifact this
        # build *produces* stages contents that do not exist yet. An
        # `import` element stages its sources verbatim and is therefore
        # assessable; every other kind runs commands and produces
        # something new.
        produced = sorted(name for name in _closure(element) if kinds.get(name, "unknown") != "import")
        per_element[element] = {
            "static_executables": sorted(static),
            "static_count": len(static),
            "own_static": own[element]["static"],
            "staged_by_dependencies": {name: names for name, names in sorted(staged_by.items()) if names},
            "dynamic_executables": own[element]["dynamic"],
            # "assessed and clean" and "not assessed" are different
            # claims and only one of them is safe to act on, which is
            # the rule `census_spine_verdicts` was already written to -
            # it just had no unassessable elements to apply it to.
            "assessable": not produced,
            "unassessable_because": produced,
        }
    total_static = sorted({name for entry in per_element.values() for name in entry["static_executables"]})
    return {
        "per_element": per_element,
        "static_executables": total_static,
        "elements_at_risk": sorted(element for element, entry in per_element.items() if entry["static_count"]),
        # `UX-376`: the elements this census could not answer for. Named
        # rather than folded into `elements_at_risk`, because the reason
        # is different and so is what a reader should do about it: a
        # risk is "something static is staged here", and this is "part
        # of what will be staged here does not exist yet".
        "elements_unassessable": sorted(element for element, entry in per_element.items() if not entry["assessable"]),
        "note": (
            "Read from the project's own `local` sources before anything runs: an "
            "ELF executable with no PT_INTERP never invokes the dynamic linker, so "
            "LD_PRELOAD never reaches it. A binary arriving from a remote artifact "
            "cache or produced by the build is not visible here, and a "
            "staged-but-never-exec'd static binary inflates the risk count rather "
            "than the missed-process count — this bounds what Plane 2 can miss, not "
            "what it did miss."
        ),
    }


def read_element_kinds(project_dir: str) -> dict[str, str]:
    """`{element_uid: kind}` read from the element files themselves.

    UX-68 needs this to explain *why* a dependency staged nothing: a
    `stack` is pure aggregation with no artifact content of its own, so
    "nobody opened its files" is guaranteed rather than informative.

    Read from the `.bst` files rather than from `bst show`, for the same
    reason `read_declared_build_deps` does: this must work against a
    project directory without invoking BuildStream, and the kind is a
    plain top-level key. A file that cannot be read is simply absent from
    the mapping - the caller degrades to a reason without the kind, never
    to a wrong one.
    """
    kinds: dict[str, str] = {}
    elements_dir = elements_dir_for(project_dir)
    if not os.path.isdir(elements_dir):
        return kinds
    for root, _dirs, files in walk_elements(project_dir):
        for name in files:
            if not name.endswith(".bst"):
                continue
            path = os.path.join(root, name)
            uid = os.path.relpath(path, elements_dir)
            try:
                with open(path, errors="replace") as handle:
                    for line in handle:
                        if line.startswith("kind:"):
                            kinds[uid] = line.split(":", 1)[1].strip()
                            break
            except OSError:
                continue
    return kinds


#: Shell words that begin a *construct* rather than name a program.
#: The leading token of `for f in *.c; do` is `for`, and a check that
#: reported it as a binary nobody observed would be noise on every
#: element that writes a loop.
_SHELL_KEYWORDS = frozenset(
    (
        "if",
        "then",
        "else",
        "elif",
        "fi",
        "for",
        "while",
        "until",
        "do",
        "done",
        "case",
        "esac",
        "in",
        "function",
        "select",
        "time",
        "{",
        "}",
        "(",
        ")",
        "[",
        "[[",
        "!",
        "&&",
        "||",
        ";",
        "coproc",
    )
)

#: Builtins the shell runs itself: no `execve`, so no record, so their
#: absence is not evidence of anything. `cd` and `export` are the two
#: every `build-commands` block uses.
_SHELL_BUILTINS = frozenset(
    (
        "cd",
        "export",
        "set",
        "unset",
        "shift",
        "return",
        "exit",
        "eval",
        "exec",
        "source",
        ".",
        "alias",
        "unalias",
        "local",
        "readonly",
        "trap",
        "wait",
        "umask",
        "read",
        "echo",
        "printf",
        "test",
        "true",
        "false",
        "pwd",
        "break",
        "continue",
        "let",
        ":",
    )
)


def _named_binaries(commands) -> tuple[list[str], list[str]]:
    """`(binaries named, lines this could not read)` for one command block.

    `UX-385`'s Out of Scope is the whole of the parsing policy: **the
    leading token of each line is what this compares**, and a command
    assembled at runtime is out of reach by construction. So rather than
    parse shell, every line this cannot answer for is *counted and
    returned* - the published block says how many it skipped, because
    "named nothing" and "could not read what it named" are different
    facts and a reader does different things about them.

    What is skipped, and why each one is not evidence: a shell keyword
    or builtin never reaches `execve`, so no record could exist for it;
    a token still holding a `%{...}` substitution is a name BuildStream
    resolves and this does not; a leading `VAR=value` is an environment
    prefix rather than a program.
    """
    named: list[str] = []
    unread: list[str] = []
    for entry in commands or []:
        if not isinstance(entry, str):
            continue
        for raw in entry.splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            # A pipeline or a list is several commands; each segment's
            # own leading token is a program name, so they all count.
            for segment in re.split(r"[|;]|&&|\|\|", line):
                # Leading keywords are *consumed* rather than skipped:
                # the program in `do gcc -c $f` is the second word, and
                # a check that stopped at `do` would miss every command
                # inside a loop - which is where a generated tool tends
                # to be run.
                words = segment.strip().split()
                # A loop or case *header* names a variable and a word
                # list, never a program: `for f in *.c` would otherwise
                # report `f`. Dropped whole rather than word by word.
                if words and words[0] in ("for", "select", "case"):
                    continue
                while words and (
                    words[0] in _SHELL_KEYWORDS or ("=" in words[0] and "/" not in words[0].split("=", 1)[0])
                ):
                    words.pop(0)
                if not words:
                    continue
                token = words[0]
                if token in _SHELL_BUILTINS:
                    continue
                # What is left of `if [ -f x ]` after `if` and `[` is a
                # test flag. An option is not a program name at any
                # position, so this is a rule rather than a special case.
                if token.startswith("-") or token in ("]", "]]"):
                    continue
                if "%{" in token or "$" in token or "`" in token:
                    unread.append(segment.strip())
                    continue
                named.append(os.path.basename(token))
    return sorted(set(named)), unread


def _all_reused(plane1_log_path: Optional[str], element_logs_dir: Optional[str]) -> list[str]:
    """UX-3621: the elements that ran no command, since an action cache answered each."""
    if not plane1_log_path or not os.path.exists(plane1_log_path):
        return []
    found = reuse_log.reused(list(_build_logs(plane1_log_path)), element_logs_dir, True)["elements"]
    return [element for element, counts in found.items() if not counts["ran"]]


def detect_named_but_unobserved(
    project_dir: Optional[str], elements: list[str], observed: dict[str, set[str]], reused: Sequence[str] = ()
) -> dict:
    """`UX-385`: the binaries an element names and no record for it shows.

    `UX-105` established that the LD_PRELOAD hook "cannot detect its own
    absence", and `UX-376` stopped the spine policy from *assuming* it
    could. Neither closes the case where the spine is off - by policy,
    by `--trace-spine=off`, or on an older capture - and a statically
    linked binary ran anyway.

    It is detectable, and one capture holds both halves. An element's
    `build-commands` name the binaries it invokes; its records name the
    binaries the hook saw. Measured on `UX-376`'s fixture with the spine
    off:

    ```text
    consumer.bst build-commands name   codegen
    consumer.bst records name          sh, mkdir
    ```

    **Evidence, not a verdict.** A command under a shell conditional
    that did not fire, or one an element inherits from a `.bst` include,
    is named and legitimately never ran - so the published key is
    `named_not_observed` and the note says what it does and does not
    mean. Calling it "missed" would be a finding, and this is the
    measurement a finding would one day rest on.
    """
    per_element: dict[str, dict] = {}
    observed = observed or {}
    if project_dir:
        elements_dir = elements_dir_for(project_dir)
        for element in elements or []:
            data = read_element_yaml(os.path.join(elements_dir, element))
            if data is None:
                continue
            config = data.get("config") or {}
            commands = []
            for key in ("configure-commands", "build-commands", "install-commands"):
                commands.extend(config.get(key) or [])
            named, unread = _named_binaries(commands)
            if not named and not unread:
                continue
            seen = set(observed.get(element) or ())
            per_element[element] = {
                "named": named,
                "observed": sorted(seen),
                "named_not_observed": sorted(set(named) - seen),
                "commands_not_read": len(unread),
            }

    gap = sorted(uid for uid, entry in per_element.items() if entry["named_not_observed"] and uid not in reused)
    return {
        "available": bool(project_dir),
        "per_element": per_element,
        "elements_with_gap": gap,
        # UX-3621: absent when an action cache answered no element whole.
        **({"reused_elements": sorted(reused)} if reused else {}),
        "note": (
            "A binary an element's commands name and no record for that "
            "element carries. This is evidence and not a verdict: a "
            "command under a shell conditional that did not fire is "
            "named and legitimately never ran, and `commands_not_read` "
            "counts the lines whose program name is assembled at "
            "runtime, which the leading-token comparison cannot reach. "
            "Where the ptrace spine ran, a name here is close to a "
            "statically linked process the hook could not see; where it "
            "did not, that is what it would take to tell them apart."
            if project_dir
            else "Needs the BuildStream project directory to read each element's own commands - pass --project-dir."
        ),
    }


def _build_deps_of(data: dict) -> list[str]:
    """The build dependencies one element's `depends:` and `build-depends:` name, each once (`UX-2843`)."""
    deps: dict[str, None] = {}
    for key in ("depends", "build-depends"):
        entries = data.get(key)
        for entry in entries if isinstance(entries, list) else []:
            # Shorthand `- foo.bst` in `depends:` is a build and a runtime dependency.
            names, junction = entry, None
            if isinstance(entry, dict):
                if entry.get("type") == "runtime":
                    continue
                names, junction = entry.get("filename"), entry.get("junction")
            for name in names if isinstance(names, list) else [names]:
                if name:
                    deps[f"{junction}:{name}" if junction else str(name)] = None
    return list(deps)


def read_declared_build_deps(project_dir: str, elements: list[str]) -> dict[str, list[str]]:
    """`{element: [directly declared build dependencies]}`, read from the
    element files themselves.

    "Declared" here has to mean *what the user wrote in the `.bst` file*,
    because that is what a removal recommendation would edit. An earlier
    version derived the direct set by subtracting transitive closures out
    of `bst show --deps build`, and it was wrong on real data: `lib-b.bst`
    declares `lib-a`, `core`, `codegen` and `toolchain` outright, but
    `codegen` and `core` are also inside `lib-a`'s own closure, so
    subtraction classified them as indirect and dropped three of the four
    declarations. The dependency being redundant is precisely the thing
    being detected - inferring directness from the closure hides it.

    Only `build`-type edges are returned. A `runtime` dependency is by
    definition not read during the build, so this analysis says nothing
    about one and must not propose removing it.
    """
    elements_dir = elements_dir_for(project_dir)
    declared: dict[str, list[str]] = {}
    for element in elements:
        path = os.path.join(elements_dir, element)
        # UX-168: one shared, memoised parse - the census used to read
        # every element file here and again in `_local_source_paths`.
        data = read_element_yaml(path)
        if data is None:
            continue
        declared[element] = _build_deps_of(data)
    return declared


def read_artifact_contents(project_dir: str, elements: list[str]) -> dict[str, set[str]]:
    """`{element: {absolute staged paths}}` via `bst artifact list-contents`.

    This is the half UX-46 called "the half that does not exist yet".
    BuildStream stages every build dependency into one shared sandbox
    root, so by the time a compiler runs, a dependency's headers are
    indistinguishable from the base sysroot - a path carries no element
    identity. `bst artifact list-contents` supplies the inverse mapping
    directly, from BuildStream's own artifact metadata, with no
    re-staging and no per-element rebuild.

    Contents are reported relative to the artifact root (`usr/include/x.hpp`),
    and staged at the sandbox root, so each is prefixed with `/`.

    An element whose artifact cannot be read (never built, or pulled
    without contents) maps to an empty set, and the caller must treat
    that as "unknown", never as "staged nothing" - the latter would make
    every dependency look unused.
    """
    # Every requested element gets a key: `_list_contents` seeds the
    # ones it was asked for, and the halving below assigns the rest. An
    # element that ends up absent would read as "staged nothing" rather
    # than "unknown", which is the one way this function can make every
    # dependency look unused.
    contents: dict[str, set[str]] = {}
    # `UX-519`: the unit is the batch, because after `UX-518` a batch is
    # one `bst` invocation and the per-element step no longer happens.
    groups = list(_chunks(list(elements), LIST_CONTENTS_CHUNK, LIST_CONTENTS_ARGV_BYTES))
    tick = progress.ticker("artifact contents", total=len(groups))

    def read(part: list[str], index: int, calls: int) -> bool:
        """One call into `contents`; True when `part` needs no retry."""
        if calls:
            tick.note(f"{index}/{len(groups)} retry {calls}")
        found = _list_contents(project_dir, part)
        if found is not None:
            contents.update(found)
        elif len(part) == 1:
            contents[part[0]] = set()
        return found is not None or len(part) == 1

    for index, group in enumerate(groups, 1):
        tick.step(index)
        # `UX-518`: a group is all-or-nothing - one unresolvable name exits
        # 255 and takes every element beside it. UX-1433: a failed part is
        # halved while one half reads, at most 17 calls for one bad name
        # among 200; when both halves of a part of at most 200 fail too the
        # failures are dense, and its names go one call each, as before.
        calls = 1
        pending = [] if read(group, index, 0) else [group]
        while pending:
            part = pending.pop()
            failed = []
            for half in (part[: len(part) // 2], part[len(part) // 2 :]):
                if not read(half, index, calls):
                    failed.append(half)
                calls += 1
            if len(failed) == 2 and len(part) <= LIST_CONTENTS_DENSE:
                for name in part:
                    read([name], index, calls)
                    calls += 1
            else:
                pending += failed
    tick.done()
    return contents


#: `UX-518`: elements per `bst artifact list-contents` call. The cost is
#: per *invocation* - measured on `examples/06`, 11 cached elements one
#: at a time took 14.82s against 1.59s in one call - so the ideal chunk
#: is "all of them". UX-1433: the output is read as a stream, so this
#: bounds nothing held; argv's length (`LIST_CONTENTS_ARGV_BYTES`) is
#: the real limit.
LIST_CONTENTS_CHUNK = 20000


#: UX-1433: argv bytes per call, far under Linux's 2 MiB `ARG_MAX` with any environment.
LIST_CONTENTS_ARGV_BYTES = 256 * 1024
#: A failed part this small whose halves both fail goes one call per name; a larger one is halved.
LIST_CONTENTS_DENSE = 200


def _chunks(items: list[str], size: int, max_bytes: Optional[int] = None):
    """Batches of `size` (and `max_bytes` of argv), no two names in one sharing a short
    spelling - `list-contents` heads a junctioned element by that alone (UX-1320)."""
    groups: list[tuple[list[str], set[str], list[int]]] = []
    for item in items:
        short = item.rsplit(":", 1)[-1]
        cost = len(item.encode()) + 1
        home = next(
            (
                g
                for g in groups
                if len(g[0]) < size and short not in g[1] and (max_bytes is None or g[2][0] + cost <= max_bytes)
            ),
            None,
        )
        if home is None:
            groups.append(home := ([], set(), [0]))
        home[0].append(item)
        home[1].add(short)
        home[2][0] += cost
    yield from (names for names, _, _ in groups)


def _list_contents(project_dir: str, group: list[str]) -> Optional[dict[str, set[str]]]:
    """One `bst artifact list-contents` call over `group`.

    `None` when the call failed - which is *not* the same as "these
    elements staged nothing", and the caller must not record it as one.

    The `<element>:` heading is the record separator. The per-element
    version discarded it, because with one element per call there was
    nothing to attribute; batched, it is the only thing that says which
    paths belong to whom. A heading is recognised by naming an element
    that was *asked for* rather than by its trailing colon, so a staged
    path that happens to end in one cannot open a new record.
    """
    if not group:
        return {}
    argv = ["bst", "artifact", "list-contents", *group]
    # UX-1320: bst heads a junctioned element by its project-relative name.
    wanted = {name.rsplit(":", 1)[-1]: name for name in group} | {name: name for name in group}
    read: dict[str, set[str]] = {name: set() for name in group}
    with progress.timed_call(argv) as call:
        # UX-1433: read as it is printed, so a call's size is bounded by argv, not by held output.
        with subprocess.Popen(
            argv, cwd=project_dir, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True
        ) as proc:
            _parse_list_contents(proc.stdout, wanted, read)
        call["exit"] = proc.returncode
    return read if proc.returncode == 0 else None


def _parse_list_contents(lines, wanted: dict[str, str], read: dict[str, set[str]]) -> None:
    """`list-contents` output into `read`, a heading naming an asked-for element opening its record."""
    current: Optional[str] = None
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.endswith(":") and stripped[:-1] in wanted:
            current = wanted[stripped[:-1]]
            continue
        if current is None:
            # Output before any heading. `bst` does not emit this today;
            # dropping it is the honest reading, because there is no
            # element to attribute it to and guessing would put one
            # element's files in another's set.
            continue
        read[current].add("/" + stripped.lstrip("/"))


# UX-68: the number of staged files below which "none were opened" says
# nothing. A BuildStream `stack` has no artifact content of its own - it
# is pure aggregation - so it stages a single marker and every stack
# dependency scores 0-of-1 by construction. Measured on a real
# freedesktop-sdk capture: every one of the 9 stack candidates staged
# exactly 1 file, against 128 to 9,443 for the real elements.
_MIN_STAGED_FILES_FOR_EVIDENCE = 2

# UX-1360: a staged file under one of these directories is a program the element may only have probed.
_EXECUTABLE_DIRS = frozenset({"bin", "sbin", "libexec"})


def _in_an_executable_dir(path: str) -> bool:
    return not _EXECUTABLE_DIRS.isdisjoint(path.split("/")[:-1])


def _staged_executables(staged: set[str]) -> int:
    """How many staged paths sit under a bin, sbin or libexec directory."""
    return sum(1 for path in staged if _in_an_executable_dir(path))


#: UX-1802: what a consumer opened of a dependency, by class; the first two are its interface.
OPENED_CLASSES = (
    "header",
    "pkg_config",
    "shared_library_linked",
    "static_library_linked",
    "executable_run",
    "directory",
    "other",
)
_HEADER_RE = re.compile(r"\.(?:h|hh|hpp|hxx|h\+\+|H|inc|inl|ipp|tcc|tpp)$")


def _interface_class(path: str) -> Optional[str]:
    """`header` or `pkg_config`, or None: a library or a program is neither, even under an include directory."""
    if _LIBRARY_RE.search(path) or _in_an_executable_dir(path):
        return None
    if path.endswith(".pc"):
        return "pkg_config"
    return "header" if _HEADER_RE.search(path) or "include" in path.split("/")[:-1] else None


def _classes_of(touched: set[str], directories: set[str], observed: dict) -> dict[str, int]:
    """How many of `touched` fall in each class. A library is linked only when a linker was first to open it."""
    counts: dict[str, int] = dict.fromkeys(OPENED_CLASSES, 0)
    linked, ran = observed.get("linked", ()), observed.get("ran", ())
    for path in touched:
        name = _interface_class(path)
        if name is None and path in linked:
            name = "static_library_linked" if path.endswith(".a") else "shared_library_linked"
        if path in directories:
            name = "directory"
        counts[name or ("executable_run" if path in ran else "other")] += 1
    return counts


_Paths = Union[str, set[str]]  # one path, or the several that end alike


def _last_two(path: str) -> str:
    """A path's last directory and name, which every alias of it with a directory of its own ends in."""
    return path[path.rfind("/", 0, path.rfind("/")) + 1 :]


def _backwards(path: str) -> str:
    return path[::-1]


class _Aliases:
    """UX-3293: a dependency's files, asked which opened paths are one of them under an alias of a directory above it:
    sixteen bytes a file, where every spelling of each was a string."""

    __slots__ = ("ends", "files")

    def __init__(self, files: set[str]):
        self.files = sorted(files, key=_backwards)  # so the files one tail ends stand together
        self.ends = array.array("q", sorted({hash(_last_two(path)) for path in files}))

    def among(self, opened: dict[Optional[int], _Paths]) -> set[str]:
        """The aliases among `_by_last_two`'s paths. Most have no file's last two components, which costs no path a look."""
        if len(self.ends) < 8 * len(opened):
            shared = [end for end in self.ends if end in opened]
        else:
            shared = [end for end in opened if end is not None and _holds(self.ends, end)]
        found = {path for path in opened.get(None, ()) if self._has(path)}
        for end in shared:
            found |= self._aliased(opened[end])
        return found

    def _aliased(self, paths: _Paths) -> set[str]:
        """The smaller side asks: the files that end as `paths` do spell their tails, or each path looks for its file."""
        if isinstance(paths, str):
            return {paths} if self._has(paths) else set()
        if len(paths) > 8:
            text = _last_two(next(iter(paths)))
            start = self._at(f"{text[::-1]}/")
            stop = self._at(f"{text[::-1]}0")  # "0" is what follows "/"
            if 8 * (stop - start) < len(paths):
                return {tail for file in self.files[start:stop] for tail in _tails_from(file, len(text))} & paths
        return {path for path in paths if self._has(path)}

    def _at(self, backwards: str) -> int:
        return bisect.bisect_left(self.files, backwards, key=_backwards)

    def _has(self, tail: str) -> bool:
        at = self._at(tail[::-1])
        return at < len(self.files) and self.files[at].endswith(tail)


def _tails_from(path: str, length: int) -> Iterator[str]:
    """`path`'s tails of more than `length` characters, each from a slash."""
    at = len(path) - length - 1
    while at >= 0:
        yield path[at:]
        at = path.rfind("/", 0, at)


def _by_last_two(paths: Iterable[str]) -> dict[Optional[int], _Paths]:
    """The paths that could be an alias, by the hash that `_Aliases` looks a file up by: nearly all alone, so with no
    set of their own. A path whose hash is another text's stands under None."""
    out: dict = {}
    for path in paths:
        if path[:1] == "/" and path.count("/") > 1:
            text = _last_two(path)
            held = out.setdefault(hash(text), path)
            if held is path:
                continue
            if _last_two(held if isinstance(held, str) else next(iter(held))) != text:
                out.setdefault(None, set()).add(path)
            elif isinstance(held, str):
                out[hash(text)] = {held, path}
            else:
                held.add(path)
    return out


def _implementation_of(staged: set[str]) -> tuple[set[str], set[str], _Aliases, set[str]]:
    """The directories a dependency staged, which `list-contents` lists beside the files, and what it staged beside
    its interface: its libraries' and programs' names, its files as an alias of a directory spells them, and
    the directories above them, both ways."""
    inside = {posixpath.dirname(path) for path in staged} & staged
    rest = {path for path in staged - inside if _interface_class(path) is None}
    programs = {posixpath.basename(path) for path in rest if _LIBRARY_RE.search(path) or _in_an_executable_dir(path)}
    above = {parent for path in rest for parent in _parents(path)}
    return inside, programs, _Aliases(rest), above | _tails(above)


def _why_not_interface_only(observed: dict, implementation: tuple, strays: Callable[[], tuple]) -> Optional[str]:
    """Why reads this capture could not name may include more than the interface, or None.

    `used` needs one read seen; "nothing else was read" needs all of them (UX-1802's `## Attacks`)."""
    if observed.get("no_stdio"):
        return "this capture's hook did not record the files read through `fopen`: capture again with this bga"
    if observed.get("unended"):
        return (
            f"{plural(observed['unended'], 'process', 'processes')} of this element ended without saying what it opened"
        )
    _inside, programs, aliases, directories = implementation
    unknown, names = strays()
    if alias := programs & names:
        return f"a file named {min(alias)} was opened under a path no dependency staged"
    if alias := aliases.among(unknown):
        return f"{min(alias)} was opened, and this dependency staged a file whose path ends so"
    if observed.get("dirfd") and directories & observed["paths"]:
        return f"{plural(observed['dirfd'], 'open')} under a directory of this dependency could not be named"
    return None


def _what_was_read(touched: set[str], observed: dict, implementation: tuple, strays: Callable[[], tuple]) -> dict:
    """A `used` row's `opened_by_class`, `interface_only` and, where a read went unnamed, `interface_doubt`."""
    classes = _classes_of(touched, implementation[0], observed)
    interface = 0 < classes["header"] + classes["pkg_config"] == len(touched) - classes["directory"]
    doubt = _why_not_interface_only(observed, implementation, strays) if interface else None
    said = {"opened_by_class": classes, "interface_only": interface and doubt is None}
    return {**said, "interface_doubt": doubt} if doubt else said


def _strays(opened, staged: list) -> tuple[dict[Optional[int], _Paths], set[str]]:
    """The files opened that none of this consumer's own dependencies staged, by their last two components and by name."""
    known: set[str] = set().union(*staged)
    return (
        _by_last_two(path for path in opened if path not in known),
        {posixpath.basename(path) for path in opened if path not in known},
    )


def _parents(path: str) -> Iterable[str]:
    while path.strip("/"):
        path = posixpath.dirname(path)
        yield path


def _tails(paths: set[str]) -> set[str]:
    """`/lib/x` of `/usr/lib/x`: each path as an alias of one of its leading directories spells it."""
    return {path[at:] for path in paths for at in range(1, len(path)) if path[at] == "/"}


def compute_element_opens_coverage(records: list[dict]) -> dict[str, dict]:
    """UX-107: per element, what share of its processes the *hook* could
    see - which is the share any opens-based finding speaks about.

    Empty by design on a capture with no spine records: without a second
    mechanism there is nothing to measure coverage against, and every
    pre-spine capture must go on producing exactly the analysis it always
    did. With the spine on, `spine-only` is a process the hook provably
    never entered, so the share stops being an assumption.
    """
    state = _ElementOpensCoverage()
    for record in records:
        state.add(record)
    return state.finish()


class _ElementOpensCoverage:
    """`compute_element_opens_coverage`, one record at a time. `UX-297`."""

    def __init__(self, clock: Optional[list] = None):
        self.clock = clock or [0]
        self.coverage: dict[str, dict] = {}
        self.saw_spine = False
        self.first: dict[str, int] = {}

    def add(self, record):
        if record.get("coverage") in (COVERAGE_BOTH, COVERAGE_SPINE_ONLY):
            self.saw_spine = True
        element = record.get("element") or "unknown"
        entry = self.coverage.get(element)
        if entry is None:
            entry = self.coverage[element] = {"processes": 0, "opens_covered": 0, "spine_only": 0, "hook_only": 0}
            self.first[element] = self.clock[0]
        entry["processes"] += 1
        if record.get("coverage") == COVERAGE_SPINE_ONLY:
            entry["spine_only"] += 1
        else:
            entry["opens_covered"] += 1
            entry["hook_only"] += record.get("coverage") != COVERAGE_BOTH

    def rekey(self, key_of) -> None:
        _rekey(self.first, key_of)

    def absorb(self, other: "_ElementOpensCoverage") -> None:
        self.saw_spine = self.saw_spine or other.saw_spine
        for element, theirs in other.coverage.items():
            entry = self.coverage.setdefault(element, dict.fromkeys(theirs, 0))
            for name, count in theirs.items():
                entry[name] += count
        _absorb_first(self.first, other.first)

    def reorder(self) -> None:
        self.coverage = _first_seen(self.coverage, self.first)

    def finish(self):
        if not self.saw_spine:
            return {}
        for entry in self.coverage.values():
            entry["opens_coverage"] = entry["opens_covered"] / entry["processes"]
        return self.coverage


#: UX-4344: CPU that no record holds is a static program's from a quarter second on, from 5% where that is over 50 ms, or where it is
#: half of the element's. A shell's own forks leave less: 3.9% and 0.12 s in real captures, 25 to 35 ms in builds of half a second.
UNSEEN_CPU_US = 250_000
UNSEEN_CPU_SHARE, UNSEEN_CPU_FLOOR_US = 0.05, 50_000


def _why_unseen(element: str, cpu: Optional[dict]) -> Optional[str]:
    """UX-4344: why some process of `element` ran that nobody saw, by the kernel's count of its CPU; None where none is known of."""
    if not cpu or not cpu["measured"]:
        return None
    missed, whole = cpu.get("missed_cpu_us"), cpu.get("kernel_cpu_us") or 0
    if missed is None:
        return f"how much CPU of {element} no record holds is not known, so a static program may have run"
    if whole and missed >= min(UNSEEN_CPU_US, max(UNSEEN_CPU_FLOOR_US, UNSEEN_CPU_SHARE * whole), whole / 2):
        return (
            f"{missed / 1000:,.0f} of the {whole / 1000:,.0f} ms of CPU of {element} went to processes that left no record, as a "
            "static program or a shell's own fork does"
        )
    return None


def _doubt_the_unseen(opens_by_element: dict, cpu_by_element: dict, coverage: Mapping) -> None:
    """Mark each element of which a program ran that nobody saw; not one whose every process the spine recorded, as it sees them all."""
    for element, observed in opens_by_element.items():
        by_spine = (coverage.get(element) or {}).get("hook_only", 1) == 0
        if not by_spine and (why := _why_unseen(element, cpu_by_element.get(element))):
            observed["unseen"] = why


def _why_perhaps_read(element: str, dep: str, staged: set, observed: dict) -> Optional[str]:
    """Why `element`, whose recorded opens touch nothing of `dep`, may have read it all the same; None when nothing says so."""
    if not staged.isdisjoint(observed.get("beside") or ()):  # UX-3430
        return f"a sandbox of this capture that could not be named opened files of {dep}, and may have been {element}'s"
    if lost := observed.get("unended"):
        return (
            f"{plural(lost, 'process', 'processes')} of {element} ended without saying what "
            f"{'it' if lost == 1 else 'they'} opened, and may have read {dep}"
        )
    if unseen := observed.get("unseen"):
        return f"{unseen}, and may have read {dep}; a capture with `--trace-spine=on` sees them"
    return None


def compute_declared_vs_used(
    opens_by_element: dict[str, dict],
    declared_deps: dict[str, list[str]],
    artifact_contents: dict[str, set[str]],
    element_kinds: Optional[dict[str, str]] = None,
    opens_coverage: Optional[dict[str, dict]] = None,
) -> dict:
    """Which declared build dependencies did each element never read?

    A dependency is a *candidate* for removal when the element's own
    sandbox opened none of the files that dependency staged. Deliberately
    not a verdict: a dependency can be needed at runtime, needed only by
    a configure-time probe whose result got cached, or needed for the
    mere existence of a directory. The output names the evidence and
    leaves the decision to the user, following the same posture UX-26 and
    UX-34 take toward omitted candidates.

    Safety rules, all of which make the analysis *refuse* rather than
    guess - the dangerous failure here is a confident false "unused" that
    gets a real dependency deleted:

    - an element with no observed opens at all is `uncovered`, not
      "used nothing". An element built entirely by statically-linked
      processes looks exactly like this (UX-11 Risk 2), and reporting
      every one of its dependencies as unused would be catastrophic.
    - an element whose hook dropped paths is `uncovered` too: a partial
      read set is precisely what turns a used dependency into a false
      unused.
    - UX-107: an element whose processes were not all reachable by the
      hook is `uncovered` by the *same* rule, now measured rather than
      assumed. `opens_coverage` (from `compute_element_opens_coverage`)
      names the share the spine proves the hook saw; anything below all
      of them leaves a process that could have opened the very file this
      analysis is about to call unread. Absent when the spine is off, and
      then nothing here changes.
    - a dependency whose artifact contents could not be read is skipped
      with a reason, never counted as unused.
    - UX-1360: a run binary is a read (the hook records `/proc/self/exe`);
      a dependency staging executables nobody opened or ran is skipped, as
      a `stat`/`access` probe of one is not recorded.
    - UX-4344: where the kernel charged an element more CPU than its records hold (`_doubt_the_unseen`), an unread
      dependency is skipped.
    """
    unused: list[dict] = []
    used: list[dict] = []
    # UX-68: kept separate rather than dropped - the pattern is real
    # and worth reviewing, it is just not an 'unused dependency'.
    aggregating: list[dict] = []
    uncovered: list[dict] = []
    skipped: list[dict] = []

    implementation = functools.cache(lambda dep: _implementation_of(artifact_contents[dep]))

    for element, deps in sorted(declared_deps.items()):
        observed = opens_by_element.get(element)
        measured = (opens_coverage or {}).get(element)
        cut, unnamed = (observed or {}).get("cut", 0), (observed or {}).get("unnamed_cuts", 0)
        nameless = (observed or {}).get("nameless")
        if cut or unnamed or nameless:  # UX-1611, UX-3088
            what = (
                f"the log cuts short {plural(cut, 'block')} of its opened paths"
                if cut
                else "a record of this capture was cut or lost, and any element's opened paths may be lost with it"
                if unnamed
                else f"a sandbox {nameless} and may have been this element's"
            )
            uncovered.append(
                {
                    "element": element,
                    "reason": f"{what}, so this element's read set may be incomplete and a dependency could look "
                    f"unused when it is not",
                }
            )
            continue
        if not observed or not observed["paths"]:
            # UX-107: the same conclusion, but said as a measurement
            # wherever one exists. "It may be built entirely by static
            # processes" is a guess the spine can settle: it counted the
            # processes and knows how many the hook could not enter.
            if measured and not measured["opens_covered"]:
                reason = (
                    f"0 of {measured['processes']} process(es) run for this "
                    f"element were reachable by the LD_PRELOAD hook - every one "
                    f"was statically linked and seen only by the ptrace spine, "
                    f"so its read set is unmeasured rather than empty"
                )
            else:
                reason = (
                    "no file opens observed for this element - it may be "
                    "built entirely by statically-linked processes, which "
                    "LD_PRELOAD cannot see"
                )
            uncovered.append({"element": element, "reason": reason})
            continue
        if measured and measured["opens_covered"] < measured["processes"]:
            # Exactly the treatment a dropped-path element gets, and for
            # exactly the same reason: a partial read set is what turns a
            # used dependency into a false unused. The difference is that
            # this one is a counted share rather than a suspicion.
            uncovered.append(
                {
                    "element": element,
                    "reason": f"only {measured['opens_covered']} of "
                    f"{measured['processes']} process(es) "
                    f"({measured['opens_coverage'] * 100:.0f}%) were "
                    f"reachable by the hook; the other "
                    f"{measured['spine_only']} ran statically and could "
                    f"have opened anything this analysis would call unread",
                }
            )
            continue
        if observed["dropped"]:
            uncovered.append(
                {
                    "element": element,
                    "reason": f"{observed['dropped']} path(s) exceeded the hook's "
                    f"per-process budget, so this element's read set is "
                    f"incomplete and a dependency could look unused when "
                    f"it is not",
                }
            )
            continue

        opened = observed["paths"]
        strays = functools.cache(functools.partial(_strays, opened, [artifact_contents.get(dep) or () for dep in deps]))
        for dep in sorted(deps):
            staged = artifact_contents.get(dep)
            if not staged:
                skipped.append(
                    {
                        "element": element,
                        "dependency": dep,
                        "reason": (
                            "artifact contents unavailable (not built, or pulled without contents)"
                            if staged is None
                            else "dependency staged no files - nothing to detect a read of"
                        ),
                    }
                )
                continue
            touched = opened & staged
            record = {
                "element": element,
                "dependency": dep,
                "staged_files": len(staged),
                "opened_files": len(touched),
            }
            if touched:
                record.update(_what_was_read(touched, observed, implementation(dep), strays))
                used.append(record)
            elif len(staged) < _MIN_STAGED_FILES_FOR_EVIDENCE:
                # UX-68: a dependency that staged (almost) nothing cannot
                # be shown unused by nobody reading it. A `stack` is the
                # systematic case - pure aggregation, no artifact content
                # of its own - and it brings its *transitive* closure into
                # the sandbox, which this comparison never looked at. On a
                # real capture 9 of 10 "unused" candidates were stacks
                # staging exactly 1 file, including `runtime-minimal.bst`,
                # whose closure is glibc and gcc-libs: content no compile
                # can avoid touching.
                record["reason"] = (
                    f"{dep} staged only {len(staged)} file(s) of its own"
                    + (f" (kind: {element_kinds[dep]})" if element_kinds and dep in element_kinds else "")
                    + " - it contributes content through its dependencies, "
                    "which this comparison does not attribute, so 'nobody "
                    "opened it' is not evidence of anything"
                )
                aggregating.append(record)
            elif executables := _staged_executables(staged):
                # UX-1360: the hook records the binary a process runs, not a `stat`/`access` probe of one.
                skipped.append(
                    {
                        "element": element,
                        "dependency": dep,
                        "reason": f"uncovered: {dep} stages {executables} executable(s), none opened or run "
                        f"during {element}'s build, and a stat/access probe of one (a configure `test -x`) "
                        "is not recorded",
                    }
                )
            elif unsure := _why_perhaps_read(element, dep, staged, observed):
                skipped.append({"element": element, "dependency": dep, "reason": unsure})
            else:
                record["evidence"] = f"0 of {len(staged)} files staged by {dep} were opened during {element}'s build"
                unused.append(record)

    covered_elements = [
        element
        for element in declared_deps
        if not (opens_coverage or {}).get(element)
        or (opens_coverage or {})[element]["opens_covered"] == (opens_coverage or {})[element]["processes"]
    ]
    return {
        # UX-107: an element whose every process was static has no opens
        # and is still something this analysis has a measured statement
        # about ("0 of 24 processes were reachable"), so coverage data
        # alone makes the analysis available.
        "available": bool(opens_by_element) or bool(opens_coverage),
        # UX-107: the share this analysis speaks for. Published because a
        # candidate list computed over a fraction of the processes and one
        # computed over all of them render identically otherwise.
        "opens_coverage": (
            {
                "elements_considered": len(declared_deps),
                "elements_fully_covered": len(covered_elements),
                "processes": sum(e["processes"] for e in opens_coverage.values()),
                "hook_covered_processes": sum(e["opens_covered"] for e in opens_coverage.values()),
            }
            if opens_coverage
            else None
        ),
        "unused_candidates": unused,
        # UX-68: dependencies that stage nothing of their own - stacks,
        # almost always. Reported separately because "nobody opened it"
        # is not evidence about them, and mixing them into the candidate
        # list made 9 of 10 real findings false positives.
        "aggregating_dependencies": aggregating,
        "used": used,
        "uncovered_elements": uncovered,
        "skipped": skipped,
        "note": (
            "A candidate is an element/dependency pair where none of the "
            "dependency's staged files were opened. This is evidence, not a "
            "verdict: runtime-only dependencies, cached configure probes, and "
            "dependencies needed only for a directory's existence all look the "
            "same from here. Elements with no observed opens, or with a "
            "truncated read set, are reported as uncovered rather than as "
            "having unused dependencies. A binary a process ran counts as "
            "read; a dependency staging executables that nobody opened or ran "
            "is skipped, since a stat/access probe is not recorded. A relative open is joined "
            "against its opener's cwd, or the directory it was opened under, and matched like an absolute one, but "
            "a path reached under another spelling - a symlink alias - is "
            "not matched, since the join is lexical and never resolves one. A "
            "dependency that an include or an option adds is not compared. "
            "In a used row, interface_only says that headers and .pc files were "
            "all it opened, as far as opens show: a library the loader maps, a "
            "dlopen, a stat or access probe and what a static binary reads are not recorded. A library or "
            "program counts under the first process to open it in a sandbox, so "
            "linked and run are at least what is said."
        ),
    }


def build_spans_from_wrapped_log(path: str) -> list[dict]:
    """UX-56: per-element BUILD spans in wall-clock seconds, from a
    wrapped BuildStream log.

    Wrapped specifically, and not raw: a raw log carries BuildStream's
    own *elapsed* prefix with no absolute anchor (`UX-06`), while the
    shim's invocation timestamps are real wall-clock. Correlating the two
    would need an anchor a raw log does not have, so this refuses rather
    than inventing one.

    Read straight from BuildStream's own `[hash][ build:element] START` /
    `SUCCESS` lines paired with the wrapper's UTC timestamp, rather than
    through the Chrome-trace event model - the question here is only
    "when was this element building", and going through the richer
    representation would couple this to its event shape for nothing.

    UX-3427: an element with no end line - `bst` was killed - ends at infinity: it may own any sandbox since its start.
    """
    try:
        from .bst_log_to_chrome_trace import BST_LOG_RE, PREFIX_RE, WrapperTraceConverter
    except ImportError:  # invoked as a script rather than as a package module
        from bst_log_to_chrome_trace import BST_LOG_RE, PREFIX_RE, WrapperTraceConverter

    converter = WrapperTraceConverter()
    open_starts: dict[str, float] = {}
    building: dict[str, tuple[float, list[str]]] = {}  # an element not ended -> (its start, its steps still open)
    spans: dict[str, dict] = {}
    with open(path, errors="replace") as handle:
        for line in handle:
            prefix = PREFIX_RE.match(line.strip())
            if not prefix or (ts := converter.parse_timestamp(prefix.group(1))) is None:
                continue
            match = BST_LOG_RE.search(prefix.group(2))
            own = line.strip()[: prefix.start(2)].endswith(": ")  # a failed element's own log is printed further in
            if own and (crash := _BUILD_CRASH_RE.search(prefix.group(2))):
                _end_the_build(building, spans, crash.group(1).strip(), ts / 1e6)
            if not match or match.group(3).strip() != "build":
                continue
            _elapsed, _hash, _action, element, status, message = match.groups()
            element = element.strip()
            seconds = ts / 1e6
            if own:
                _follow_the_build(building, element, status, message.strip(), seconds)
            if status == "START":
                open_starts[element] = seconds
            elif element in open_starts:
                _widen_the_span(spans, element, open_starts.pop(element), seconds)
    for element in list(building):
        _end_the_build(building, spans, element, math.inf)
    return sorted(spans.values(), key=lambda s: s["start"])


#: UX-3427: an element's last line when its job crashed, which `BST_LOG_RE` does not read.
_BUILD_CRASH_RE = re.compile(r"\[\s*build:([^\]]+)\]\s+BUG\b")


def _end_the_build(building: dict, spans: dict, element: str, end: float) -> None:
    """UX-3427: the span of an element still in `building`, which ends with no end line, runs from its first start to `end`."""
    if began := building.pop(element, None):
        _widen_the_span(spans, element, began[0], end)


def _widen_the_span(spans: dict, element: str, start: float, end: float) -> None:
    """`element`'s span with `start` and `end` in it: one element's steps may overlap or repeat."""
    span = spans.setdefault(element, {"element": element, "start": start, "end": end})
    span["start"], span["end"] = min(span["start"], start), max(span["end"], end)


def _follow_the_build(building: dict, element: str, status: str, message: str, seconds: float) -> None:
    """UX-3427: `building` after one BUILD line. An element ends with the step that began it, which names its log, or with
    a line that names no open step: a failed build's last line is the error's text."""
    if status == "START":
        steps = building.setdefault(element, (seconds, []))[1]
        if re.fullmatch(r"\S+/\S+\.log", message):  # a new try, whatever the last one left open
            steps.clear()
        steps.append(message)
        return
    steps = building.get(element, (0.0, []))[1]
    del steps[max((at for at, step in enumerate(steps) if step == message), default=0) :]
    if not steps:
        building.pop(element, None)


def sandbox_durations(records: Iterable[dict]) -> dict[str, float]:
    """UX-64: how long each sandbox was alive, in seconds, from its own
    processes' `CLOCK_MONOTONIC` stamps.

    The shim `execv`s and so cannot record an end, but it does not have
    to: every traced process carries `inv=` (`UX-56`), so a sandbox's
    length is `max(end_ts) - min(start_ts)` over the processes that ran
    inside it. Combined with the shim's wall-clock start this yields a
    real interval without needing any clock anchor at all - the monotonic
    stamps supply only the *delta*, which is unit-comparable across
    clocks, and the wall-clock start supplies the origin.

    The interval is very slightly *shorter* than the sandbox's true one:
    bwrap starts before its first traced process and exits after its
    last. That is milliseconds against BUILD spans of seconds to minutes,
    but it errs toward accepting a containment, so it is stated rather
    than assumed away.
    """
    state = _SandboxDurations()
    for record in records:
        state.add(record)
    return state.finish()


class _SandboxDurations:
    """`sandbox_durations`, one record at a time. `UX-297`."""

    def __init__(self):
        self.first: dict[str, float] = {}
        self.last: dict[str, float] = {}

    def add(self, record):
        key = record.get("invocation")
        if key is None:
            return
        key = str(key)
        start_ts = record.get("start_ts")
        if start_ts is not None:
            self.first[key] = min(self.first.get(key, start_ts), start_ts)
        end_ts = record.get("end_ts")
        if end_ts is not None:
            self.last[key] = max(self.last.get(key, end_ts), end_ts)

    def merge(self, other: "_SandboxDurations") -> None:
        """UX-1436: another shard's partial - the earliest first and the latest last, which is exact."""
        for key, ts in other.first.items():
            self.first[key] = min(self.first.get(key, ts), ts)
        for key, ts in other.last.items():
            self.last[key] = max(self.last.get(key, ts), ts)

    def finish(self):
        first, last = self.first, self.last
        return {key: last[key] - first[key] for key in first.keys() & last.keys() if last[key] >= first[key]}


_RUNNING_COMMANDS_RE = re.compile(r"^\[[^\]]*\] START\s+.*: Running commands$")
_STARTED_RE = re.compile(r"^\[[^\]]*\] START ")
#: A job's last line: `Build`, or the text of what failed it (UX-4467), whose line has the key; no block follows either.
_BUILD_END_RE = re.compile(r"^\[[^\]]*\] (?:(?:SUCCESS|FAILURE) .*: Build$|FAILURE \[[^\]]*\] .*\.bst: )")
DIGEST_SPAN_TOLERANCE_S = 1.0  # past the logged BUILD end
START_LINE_TOLERANCE_S = 1.5  # before its START line: `bst`'s 1 s print tick and the wrapper's 0.46 s (UX-3426, UX-64)


def log_command_digests(path: str) -> list[str]:
    """UX-1399: one digest per complete `Running commands` block of an element's build log."""
    return read_build_log(path)[0]


def read_build_log(path: str) -> tuple[list[str], bool]:
    """UX-1399: `(log_command_digests, whether the log reaches its terminal Build line)`."""
    return _read_blocks(path)[:2]


def _read_blocks(path: str) -> tuple[list[str], bool, bool]:
    """`read_build_log`'s answers, and whether the log ends inside a block, whose digest is then not known; a block an
    action cache answered ran in no sandbox, so it is none (UX-3621)."""
    blocks: list[list[str]] = []
    inside = ended = False
    answered: list[str] = []
    with open(path, errors="replace") as handle:
        for line in handle:
            line = line.rstrip("\n")
            if _RUNNING_COMMANDS_RE.match(line):
                blocks.append([])
                inside, answered = True, []
            elif inside and (line.startswith("    ") or not line.strip()):
                blocks[-1].append(line.strip())
            else:
                if inside and reuse_log.ANSWERED.match(line):
                    answered = blocks.pop()
                elif answered and reuse_log.RAN.match(line):
                    blocks.append(answered)  # the script printed the answer
                    answered = []
                inside = False
                ended = ended or bool(_BUILD_END_RE.match(line))
    if inside:
        blocks.pop()  # cut mid-block: a partial block's digest names nothing, and nothing after it is known
        ended = False
    return [digest for digest in map(digest_command_lines, blocks) if digest], ended, inside


def _default_element_logs_dir() -> str:
    try:
        from .bst_cache_logs import default_log_root
    except ImportError:  # invoked as a script rather than as a package module
        from bst_cache_logs import default_log_root
    return default_log_root()


def _read_named_log(element_logs_dir: Optional[str], relative: str) -> Optional[tuple[list[str], bool, bool]]:
    """`_read_blocks` of a regular file inside `element_logs_dir`, else None: Plane 1's text names the path."""
    path = reuse_log.named_log(element_logs_dir, relative)
    if path is None:
        return None
    try:
        return _read_blocks(path)
    except OSError:
        return None


class ElementLogs(NamedTuple):
    """UX-1399: what each element's build logs say about its sandboxes."""

    digests: dict[str, list[str]]  # commands digest -> elements whose complete block it is
    missing: set[str]  # a log absent, unreadable, or outside the log root
    without: set[str]  # a log that opens but ends before a complete block
    unended: set[str]  # a log with a complete block that ends before its terminal Build line
    no_sandbox: set[str]  # every log complete, with no block
    settled: set[str]  # every log complete: the element ran exactly its digests
    cut_inside: set[str]  # a log that ends inside a block

    def with_open(self, spans: list) -> "ElementLogs":
        """UX-3427: an element with no end line is settled too when its logs are read and end outside a block: `bst` writes
        and flushes a block before its sandbox starts, so those are all it had run."""
        still = {span["element"] for span in spans if span["end"] == math.inf}
        read = self.without | self.unended
        return self._replace(settled=self.settled | ((still & read) - self.missing - self.cut_inside))


def _build_logs(plane1_log_path: str) -> Iterator[tuple[str, str]]:
    """`(element, relative log path)` of each of Plane 1's BUILD START lines."""
    try:
        from .bst_log_to_chrome_trace import BST_LOG_RE
    except ImportError:  # invoked as a script rather than as a package module
        from bst_log_to_chrome_trace import BST_LOG_RE

    with open(plane1_log_path, errors="replace") as handle:
        for line in handle:
            match = BST_LOG_RE.search(line)
            if not match or match.group(3).strip() != "build" or match.group(5) != "START":
                continue
            relative = match.group(6).strip()
            if relative.endswith(".log"):
                yield match.group(4).strip(), relative


def element_command_digests(plane1_log_path: str, element_logs_dir: Optional[str]) -> ElementLogs:
    """UX-1399: `ElementLogs` over the build logs Plane 1's BUILD START lines name."""
    logs = ElementLogs({}, set(), set(), set(), set(), set(), set())
    ended: set[str] = set()
    for element, relative in _build_logs(plane1_log_path):
        read = _read_named_log(element_logs_dir, relative)
        if read is None:
            logs.missing.add(element)
            continue
        found, complete, inside = read
        if inside:
            logs.cut_inside.add(element)
        (ended if complete else logs.unended if found else logs.without).add(element)
        for digest in found:
            if element not in logs.digests.setdefault(digest, []):
                logs.digests[digest].append(element)
    logs.settled.update(ended - logs.missing - logs.without - logs.unended)
    ran_some = {element for elements in logs.digests.values() for element in elements}
    logs.no_sandbox.update(logs.settled - ran_some)
    return logs


def correlate_invocations(
    invocations: list[dict],
    build_spans: list[dict],
    durations: Optional[dict[str, float]] = None,
    command_digests: Optional[dict[str, list[str]]] = None,
    settled: Optional[set[str]] = None,
) -> dict:
    """UX-56/UX-64: recover each sandbox's real element by matching it
    against Plane 1's BUILD spans, when the name Plane 2 captured
    collapsed.

    Plane 2's element tag comes from bwrap's `--dir`, i.e. the build
    root. Under BuildStream's default per-element layout that *is* the
    element; under a project-wide override - `freedesktop-sdk` uses
    `build-root: /buildstream-build` - it is not. Round 7 measured what
    the tag actually contains across 25 real sandboxes: `buildstream-build`
    21 times, absent twice, and twice a *source subdirectory* name
    (`flit_core`, which is no element at all, and `expat`, which merely
    resembles one). A tag that is occasionally right by coincidence is
    worse than one uniformly wrong, because it survives a spot check.

    Matching is by **containment**: a sandbox whose whole interval lies
    inside exactly one element's BUILD span is that element's. With
    `durations` supplied the interval is real; without them only the
    start instant is known, which under `--builders 4` sits inside four
    overlapping spans and resolves almost nothing (round 7: 6 of 25).

    **No elimination.** An earlier version resolved further by assuming
    an element hosts at most one sandbox, so a resolved element could be
    struck from other candidate sets. Round 7 disproved the premise on
    real data: `components/bison.bst` hosted two sandboxes 4.1 seconds
    apart, and in the build's first 54 seconds 15 sandboxes ran against
    at most 10 concurrently-building elements. That assumption does not
    merely under-resolve, it can attribute a sandbox to the wrong
    element, so it is gone. What cannot be deduced is reported.

    UX-1399: a sandbox whose `commands_digest` names elements in
    `command_digests` is the one candidate whose BUILD span holds it, within
    `START_LINE_TOLERANCE_S` before and `DIGEST_SPAN_TOLERANCE_S` after, when every other element whose span holds it
    is `settled` - its logs complete, so its digests are all it ran; none,
    several, or an unsettled holder is ambiguous, never a guess. Timing alone stands in when the
    digest is absent, or no log holds it: then it is unmatched, counted `ruled_out_by_logs`, where every candidate is
    `settled`, and ambiguous beside one that is not (UX-3581): a sandbox with no label is in no log.

    Returns:
        `{"resolved": {invocation_id: element}, "ambiguous": [...],
          "unmatched": [...], "certain": int,
          "intervals_used": bool}`.
    """
    durations = durations or {}
    command_digests = command_digests or {}
    resolved: dict[str, str] = {}
    ambiguous: list[str] = []
    unmatched: list[str] = []
    mechanisms = {"by_commands": 0, "by_commands_and_timing": 0, "by_timing": 0}
    settled = settled or set()
    ruled_out_by_logs = 0

    for invocation in invocations:
        key = str(invocation.get("invocation_id"))
        by_commands = command_digests.get(invocation.get("commands_digest") or "", [])
        started = invocation.get("started_at")
        if started is None:
            (ambiguous if by_commands else unmatched).append(key)
            continue
        finished = started + durations.get(key, 0.0)
        if by_commands:
            holding = [
                span["element"]
                for span in build_spans
                if span["start"] - START_LINE_TOLERANCE_S <= started
                and finished <= span["end"] + DIGEST_SPAN_TOLERANCE_S
            ]
            fits = [element for element in holding if element in by_commands]
            if len(fits) == 1 and all(element in settled for element in holding if element not in fits):
                resolved[key] = fits[0]
                mechanisms["by_commands" if len(by_commands) == 1 else "by_commands_and_timing"] += 1
            else:
                ambiguous.append(key)
            continue
        # Matched on the sandbox's **end**, not its start or its whole
        # interval, and that is a measured choice rather than a tidy one.
        #
        # Plane 1 timestamps a line when the *wrapper reads* it, which
        # lags the event. Measured on a real traced build: every one of 9
        # sandboxes began BEFORE its element's logged BUILD START, by
        # 0.18s to 0.46s, so requiring the start inside the span rejects
        # nearly everything (7 of 9 came back unmatched). The same lag
        # makes the span systematically *shorter* than the sandbox, so
        # "sandbox no longer than its span" fails too - `app.bst`'s
        # sandbox ran 2.03s against a 1.62s span.
        #
        # The end is the reliable edge: BuildStream cannot log an
        # element's terminal status until its sandbox has finished, so a
        # sandbox's last process must exit before its span ends. Using it
        # alone resolved 8 of those 9 sandboxes, against 2 for whole-
        # interval containment.
        # UX-3428: a short sandbox can end before its START line is printed, as `by_commands` allows from its start.
        matching = [
            span["element"]
            for span in build_spans
            if (span["start"] <= finished or span["start"] - START_LINE_TOLERANCE_S <= started)
            and finished <= span["end"]
        ]
        if invocation.get("commands_digest") and settled.issuperset(matching) and matching:
            ruled_out_by_logs += 1
            matching = []
        if not matching:
            # No span contains the whole interval. Either the sandbox
            # belongs to no BUILD at all, or it outlived every candidate -
            # both are "cannot say", never a nearest-match.
            unmatched.append(key)
        elif len(matching) == 1:
            resolved[key] = matching[0]
            mechanisms["by_timing"] += 1
        else:
            ambiguous.append(key)

    return {
        **mechanisms,
        "resolved": resolved,
        "ambiguous": sorted(ambiguous),
        "unmatched": sorted(unmatched),
        "ruled_out_by_logs": ruled_out_by_logs,
        "certain": len(resolved),
        # Whether the match used real intervals or only start instants -
        # the difference between a strong constraint and a weak one, and
        # a reader should not have to infer which they got.
        "intervals_used": bool(durations),
    }


def apply_correlation(records: list[dict], resolved: dict[str, str]) -> int:
    """Relabel every traced process whose sandbox was resolved. Returns
    how many records were relabelled.

    Applied to the *whole* sandbox at once, which is the property that
    makes this worth doing: one correlated invocation fixes every process
    that ran inside it, however many thousands.
    """
    relabelled = 0
    for record in records:
        element = resolved.get(str(record.get("invocation")))
        if element and record.get("element") != element:
            record["element"] = element
            relabelled += 1
    return relabelled


def compute_binary_cost(records: list[dict], top_n: int = 5) -> dict:
    """UX-69: per element, which binaries actually burned the time.

    The report has always ranked binaries by **invocation count**, and on
    a real capture that hides the answer. For `cmake-stage1.bst` - the
    element Plane 1 correctly identifies as 43.5% of the critical path -
    the top five by count are `sh`, `as`, `ninja`, `gcc`, `cc1`, while
    the actual cost is:

        cc1plus    885 procs   4352.6 CPU s   <- absent from the count top 5
        as        1918 procs    397.5 CPU s
        cc1       1034 procs    252.9 CPU s
        dwz          1 proc     137.0 CPU s   <- one process, invisible by count

    `cc1plus` dominating by 10x is the heavy-C++-template signal; `dwz`
    holding 138 seconds of wall time in a *single* process is a
    serialization point. Counting can see neither.

    Everything here comes from records already captured (`UX-45`'s
    `cpu_us`, the paired `duration_s`), so this is a missing analysis
    rather than a missing measurement.

    CPU and wall are both reported because they answer different
    questions: CPU says what is expensive, wall says what is *blocking*.
    A single-process finding is called out separately, since one process
    holding N seconds cannot be parallelised away while N processes can.
    """
    state = _BinaryCost()
    for record in records:
        state.add(record)
    return state.finish(top_n=top_n)


class _BinaryCost:
    """`compute_binary_cost`, one record at a time. `UX-297`."""

    def __init__(self, clock: Optional[list] = None):
        self.clock = clock or [0]
        self.per_element: dict[str, dict] = {}
        self.first: dict[str, int] = {}
        self.first_binary: dict[tuple[str, str], int] = {}

    def add(self, record, facts: Optional[_CommandFacts] = None):
        element = record.get("element")
        if not element:
            return
        binary = (facts or _CommandFacts(record.get("cmd") or "")).cost_binary
        entry = self.per_element.get(element)
        if entry is None:
            entry = self.per_element[element] = {}
            self.first[element] = self.clock[0]
        stat = entry.get(binary)
        if stat is None:
            # UX-1439: wall in integer nanoseconds, so shards sum it exactly.
            stat = entry[binary] = {"count": 0, "cpu_us": 0, "wall_ns": 0, "measured": 0, "forks_cpu_us": 0}
            self.first_binary[(element, binary)] = self.clock[0]
        stat["count"] += 1
        if record.get("cpu_us") is not None:
            stat["cpu_us"] += record["cpu_us"]
            stat["measured"] += 1
        if "forks_cpu_us" in record:
            stat["cpu_us"] += record["forks_cpu_us"]
            stat["forks_cpu_us"] += record["forks_cpu_us"]
        if record.get("duration_s") is not None:
            stat["wall_ns"] += _ns(record["duration_s"])

    def rekey(self, key_of) -> None:
        _rekey(self.first, key_of)
        _rekey(self.first_binary, key_of)

    def absorb(self, other: "_BinaryCost") -> None:
        for element, binaries in other.per_element.items():
            entry = self.per_element.setdefault(element, {})
            for binary, theirs in binaries.items():
                stat = entry.setdefault(binary, dict.fromkeys(theirs, 0))
                for name, value in theirs.items():
                    stat[name] += value
        _absorb_first(self.first, other.first)
        _absorb_first(self.first_binary, other.first_binary)

    def reorder(self) -> None:
        self.per_element = _first_seen(self.per_element, self.first)
        for element, binaries in self.per_element.items():
            order = sorted(binaries, key=lambda b: self.first_binary[(element, b)])
            self.per_element[element] = {binary: binaries[binary] for binary in order}

    def observed(self) -> dict[str, set[str]]:
        """`{element: {binary, ...}}`, uncapped.

        `UX-385` needs every binary an element's records name, and
        `finish` keeps only the top `n` by count and by CPU - so a tool
        that ran once would look unobserved if this read the published
        block instead. The counter above already holds the full set; it
        costs an accessor rather than a pass.
        """
        return {element: set(binaries) for element, binaries in self.per_element.items()}

    def finish(
        self,
        top_n: int = 5,
        blocked: Optional[dict[str, dict[str, int]]] = None,
        unparented: Optional[dict[str, int]] = None,
    ):
        result: dict[str, dict] = {}
        for element, stats in self.per_element.items():
            binaries = {b: {**v, "wall_s": v["wall_ns"] / 1e9} for b, v in stats.items()}
            waits = (blocked or {}).get(element) or {}
            by_cpu = sorted(binaries.items(), key=lambda kv: -kv[1]["cpu_us"])
            measured_cpu = sum(v["cpu_us"] for v in binaries.values())
            if not measured_cpu:
                # UX-45's rule: no CPU coverage means say so, never fall back
                # to ranking by count while looking like a cost ranking.
                result[element] = {
                    "available": False,
                    "note": "no CPU time was measured for this element's processes",
                }
                continue
            serial = [
                {"binary": b, "cpu_us": v["cpu_us"], "wall_s": v["wall_s"]}
                for b, v in by_cpu[:top_n]
                if v["count"] == 1 and v["wall_s"] > 0
            ]
            result[element] = {
                "available": True,
                "measured_cpu_us": measured_cpu,
                "by_cpu": [
                    {
                        "binary": b,
                        "count": v["count"],
                        "cpu_us": v["cpu_us"],
                        "wall_s": round(v["wall_s"], 1),
                        "cpu_share": v["cpu_us"] / measured_cpu,
                    }
                    for b, v in by_cpu[:top_n]
                ],
                "by_count": [
                    {"binary": b, "count": v["count"]}
                    for b, v in sorted(binaries.items(), key=lambda kv: -kv[1]["count"])[:top_n]
                ],
                # UX-69: one process holding real wall time cannot be
                # parallelised away - a different fix from N processes.
                "single_process_costs": serial,
                # UX-1275: processes whose parent the capture missed; their ancestor's blocked time holds their run.
                **({"blocked_unparented": unparented[element]} if unparented and element in unparented else {}),
                # UX-1183: the membership whole; `top_n` bounds the two rankings only.
                "binaries": [
                    {"binary": b, "count": v["count"], "cpu_us": v["cpu_us"], "wall_s": round(v["wall_s"], 3)}
                    # UX-1275: additive; absent when no process of the pair had CPU and an exit.
                    | ({"blocked_us": waits[b]} if b in waits else {})
                    | ({"forks_cpu_us": v["forks_cpu_us"]} if v["forks_cpu_us"] else {})  # UX-4463: the part
                    for b, v in by_cpu
                ],
            }
        return result


class _BlockedTime:
    """`UX-1275`: per (element, binary), lifetime - own CPU - time with a live child, in microseconds.

    Wall minus CPU cannot rank where time is blocked: `make`'s wall is its children's lifetimes.
    A child's parent is the same sandbox's process with its `ppid` whose span holds the child's
    start, so a recycled pid resolves to the occupant that was alive. A process with no CPU
    measured or no observed exit contributes nothing. Sandbox, pid, ppid and CPU are read from
    `_ConfigurePhase`'s rows rather than kept twice.
    """

    _NONE = -1.0

    def __init__(self, rows: "_ConfigurePhase"):
        self.rows = rows
        self.pair_ids: dict[str, dict[str, int]] = {}
        self.pair_names: list[tuple[str, str]] = []
        self.start = array.array("d")
        self.end = array.array("d")
        self.pair = array.array("i")
        self.unparented: dict[str, int] = {}

    def add(self, record, facts: Optional[_CommandFacts] = None):
        self.start.append(record["start_ts"])
        end = record.get("end_ts")
        self.end.append(self._NONE if end is None or record.get("open") else end)
        element = record.get("element")
        if not element:
            self.pair.append(-1)
            return
        binary = (facts or _CommandFacts(record.get("cmd") or "")).cost_binary
        ids = self.pair_ids.setdefault(element, {})
        pair = ids.get(binary)
        if pair is None:
            pair = ids[binary] = len(self.pair_names)
            self.pair_names.append((element, binary))
        self.pair.append(pair)

    def _parent_key(self, index: int) -> int:
        ppid = self.rows.rows_ppid[index]
        return -1 if ppid == self.rows._NO_PARENT else self.rows._key(self.rows.rows_sandbox[index], ppid)

    def _parent(self, child: int, latest: dict, previous) -> int:
        index = latest.get(self._parent_key(child), -1)
        at = self.start[child]
        while index >= 0:
            end = self.end[index]
            if index != child and self.start[index] <= at and (end == self._NONE or at <= end):
                return index
            index = previous[index]
        return -1

    def _parents(self):
        """`(latest, previous)`: the last process per parent key, and the chain back through a recycled pid."""
        count = len(self.start)
        rows = self.rows
        wanted = {self._parent_key(index) for index in range(count)}
        # Only processes some record names as a parent are indexed.
        latest: dict[int, int] = {}
        previous = array.array("q", bytes(8 * count))
        for index in range(count):
            key = rows._key(rows.rows_sandbox[index], rows.rows_pid[index])
            if key in wanted:
                previous[index] = latest.get(key, -1)
                latest[key] = index
        return latest, previous

    def _count_unparented(self, orphans: list[int]) -> None:
        """Per element, processes with no recorded parent beyond each sandbox's earliest: a missed intermediate's
        child is not subtracted from its real ancestor, whose blocked time then holds the child's run."""
        rootless: dict[int, list[int]] = {}
        for child in orphans:
            seen = rootless.setdefault(self.rows.rows_sandbox[child], [0, child])
            seen[0] += 1
            if self.start[child] < self.start[seen[1]]:
                seen[1] = child
        self.unparented = {}
        for many, root in rootless.values():
            pair = self.pair[root]
            if many > 1 and pair >= 0:
                element = self.pair_names[pair][0]
                self.unparented[element] = self.unparented.get(element, 0) + many - 1

    def _grouped(self):
        """`(first, filled, slots)`: children grouped by parent in array passes, a parent's run `slots[first:filled]`."""
        count = len(self.start)
        latest, previous = self._parents()
        parent_of = array.array("q", [-1]) * count
        first: dict[int, int] = {}
        orphans: list[int] = []
        for child in range(count):
            parent = self._parent(child, latest, previous)
            if parent >= 0 and self.end[parent] != self._NONE:
                parent_of[child] = parent
                first[parent] = first.get(parent, 0) + 1
            elif parent < 0:
                orphans.append(child)
        del latest, previous
        self._count_unparented(orphans)
        offset = 0
        for parent, many in first.items():
            first[parent] = offset
            offset += many
        filled = dict(first)
        slots = array.array("q", bytes(8 * offset))
        for child in range(count):
            parent = parent_of[child]
            if parent >= 0:
                slots[filled[parent]] = child
                filled[parent] += 1
        return first, filled, slots

    def _covered(self) -> dict[int, float]:
        """Per parent, seconds of its own span with at least one child live: the children's union, clipped."""
        first, filled, slots = self._grouped()
        covered: dict[int, float] = {}
        for parent, start in first.items():
            limit, reach, total = self.end[parent], 0.0, 0.0
            for child in sorted(slots[start : filled[parent]], key=self.start.__getitem__):
                end = self.end[child]
                high = limit if end == self._NONE else min(end, limit)
                low = max(self.start[child], reach)
                if high > low:
                    total += high - low
                    reach = high
            covered[parent] = total
        return covered

    def totals(self) -> "_BlockedTotals":
        """UX-1439: the finished sums, which a sandbox shard hands back - every ppid chain is inside it."""
        return _BlockedTotals(self.finish(), self.unparented)

    def finish(self) -> dict[str, dict[str, int]]:
        covered = self._covered()
        cpus = self.rows.cpu
        result: dict[str, dict[str, int]] = {}
        for index, pair in enumerate(self.pair):
            end, cpu = self.end[index], cpus[index]
            if pair < 0 or end == self._NONE or cpu == self.rows._NO_CPU:
                continue
            life_us = (end - self.start[index]) * 1_000_000
            blocked = max(0, round(life_us - cpu - covered.get(index, 0.0) * 1_000_000))
            element, binary = self.pair_names[pair]
            per = result.setdefault(element, {})
            per[binary] = per.get(binary, 0) + blocked
        return result


class _BlockedTotals:
    """`_BlockedTime` finished in its shard: `{element: {binary: us}}` and the unparented counts, which sum."""

    def __init__(self, blocked: dict[str, dict[str, int]], unparented: dict[str, int]):
        self.blocked = blocked
        self.unparented = unparented

    def absorb(self, other: "_BlockedTotals") -> None:
        for element, binaries in other.blocked.items():
            per = self.blocked.setdefault(element, {})
            for binary, blocked in binaries.items():
                per[binary] = per.get(binary, 0) + blocked
        for element, many in other.unparented.items():
            self.unparented[element] = self.unparented.get(element, 0) + many

    def finish(self) -> dict[str, dict[str, int]]:
        return self.blocked


def compute_peak_memory(records: list[dict]) -> dict:
    """UX-63: peak resident set size per element, from the same
    `getrusage` call `UX-45` already makes at exit.

    `UX-21` added a memory dimension to the oversubscription guard and
    had to run it entirely on two operator-*declared* numbers, because
    measurement "would need the same kind of intra-sandbox visibility"
    that was then hypothetical. It is not hypothetical now.

    Reported as a **maximum**, never a sum, and the distinction is the
    whole point. Each figure is one process's own peak, past 512 MiB
    since its last exec (UX-3043); two processes that each peaked at 500 MB at
    different moments never held 1 GB between them. Summing peaks would
    manufacture a concurrent total that nothing measured - the same
    class of error as reading occupancy as CPU (`UX-36`) or summing
    per-element redundancy savings (`UX-37`). What this *can* say is
    "no single process in this element exceeded X", which is exactly the
    input `UX-21`'s guard needs for its per-job estimate.

    Coverage is reported rather than assumed, matching `compute_cpu_time`:
    a process killed by a signal or replaced by `exec` runs no destructor
    and contributes nothing.
    """
    state = _PeakMemory()
    for record in records:
        state.add(record)
    return state.finish()


class _PeakMemory:
    """`compute_peak_memory`, one record at a time. `UX-297`."""

    def __init__(self):
        self.per_element: dict[str, dict] = {}

    def add(self, record):
        entry = self.per_element.setdefault(
            record["element"],
            {"peak_rss_kb": None, "measured": 0, "unmeasured": 0},
        )
        if "max_rss_kb" in record:
            entry["measured"] += 1
            current = entry["peak_rss_kb"]
            entry["peak_rss_kb"] = max(current or 0, record["max_rss_kb"])
        else:
            entry["unmeasured"] += 1

    def absorb(self, other: "_PeakMemory") -> None:
        for element, theirs in other.per_element.items():
            entry = self.per_element.setdefault(element, {"peak_rss_kb": None, "measured": 0, "unmeasured": 0})
            peaks = [peak for peak in (entry["peak_rss_kb"], theirs["peak_rss_kb"]) if peak is not None]
            entry["peak_rss_kb"] = max(peaks, default=None)
            entry["measured"] += theirs["measured"]
            entry["unmeasured"] += theirs["unmeasured"]

    def finish(self):
        per_element = self.per_element
        measured_total = sum(e["measured"] for e in per_element.values())
        if measured_total == 0:
            return {
                "available": False,
                "note": "no process reported a peak RSS - either the hook predates "
                "peak RSS or every traced process was killed before its "
                "destructor ran",
            }
        return {
            "available": True,
            "per_element": {k: per_element[k] for k in sorted(per_element)},
            "note": "Peak resident set size of the single largest process in each "
            "element (the kernel's peak RSS at exit, KiB). A per-process "
            "peak, deliberately NOT summed across processes: two "
            "processes peaking at different moments never held the sum "
            "between them. Use it as 'no single process here exceeded "
            "this', which is what a per-job memory estimate wants.",
        }


def compute_process_outcomes(records: list[dict]) -> dict:
    """How each element's processes ended (`UX-378`).

    The spine reads the wait status from the kernel's own exit-stop
    message, so a process the kernel killed is distinguishable from one
    that returned that number - and that distinction reached `bga
    timeline` and stopped there. `plane2/v2` had no key for it, so
    neither the terminal report nor `bga view` could say a process had
    been killed, which is the signature an OOM leaves.

    **Unavailable is not zero, and here the difference is the whole
    point.** Only the spine writes `exit_status`; under the default
    policy there are usually no spine records at all, and a hook record
    carries no status because its destructor runs before the process has
    one. So a capture with no spine reports `available: false` rather
    than "nothing was killed" - the second is a claim this capture
    cannot make, and it is exactly the claim a reader whose build was
    OOM-killed would be misled by.

    Killed processes are counted **by signal**, because 9 and 15 mean
    different things: `SIGKILL` with no `bst` cancellation around it is
    the shape an OOM kill has, and `SIGTERM` is usually the build being
    stopped on purpose.
    """
    state = _ProcessOutcomes()
    for record in records:
        state.add(record)
    return state.finish()


#: UX-4343: every element came from the cache, or nothing ran; the capture lacks no part.
_NO_PROCESS = "no process was recorded, so there is nothing to say of one."


class _ProcessOutcomes:
    """`compute_process_outcomes`, one record at a time."""

    def __init__(self, clock: Optional[list] = None):
        self.clock = clock or [0]
        self.exited_zero = 0
        self.exited_nonzero = 0
        self.by_signal: dict[str, int] = {}
        self.unknown = 0
        #: Only the elements with something to say appear, so this stays
        #: `O(elements that had a failure)` rather than `O(elements)`.
        self.per_element: dict[str, dict] = {}
        self.first: dict[tuple[str, str], int] = {}

    def add(self, record):
        status = record.get("exit_status")
        if status is None or record.get("end_source") in _CLOSER_SRCS:  # UX-1863, UX-1861: not the spine's read
            self.unknown += 1
            return
        if str(status).startswith("signal:"):
            signal = str(status).split(":", 1)[1]
            self.by_signal[signal] = self.by_signal.get(signal, 0) + 1
            self._note(record["element"], "killed", signal)
        elif str(status) == "0":
            self.exited_zero += 1
        else:
            self.exited_nonzero += 1
            self._note(record["element"], "exited_nonzero", str(status))

    def _note(self, element, kind, detail):
        entry = self.per_element.setdefault(element, {"killed": 0, "exited_nonzero": 0, "statuses": {}})
        entry[kind] += 1
        if detail not in entry["statuses"]:
            entry["statuses"][detail] = 0
            self.first[(element, detail)] = self.clock[0]
        entry["statuses"][detail] += 1

    def rekey(self, key_of) -> None:
        _rekey(self.first, key_of)

    def absorb(self, other: "_ProcessOutcomes") -> None:
        self.exited_zero += other.exited_zero
        self.exited_nonzero += other.exited_nonzero
        self.unknown += other.unknown
        for signal, count in other.by_signal.items():
            self.by_signal[signal] = self.by_signal.get(signal, 0) + count
        for element, theirs in other.per_element.items():
            entry = self.per_element.setdefault(element, {"killed": 0, "exited_nonzero": 0, "statuses": {}})
            entry["killed"] += theirs["killed"]
            entry["exited_nonzero"] += theirs["exited_nonzero"]
            for detail, count in theirs["statuses"].items():
                entry["statuses"][detail] = entry["statuses"].get(detail, 0) + count
        _absorb_first(self.first, other.first)

    def reorder(self) -> None:
        for element, entry in self.per_element.items():
            statuses = entry["statuses"]
            entry["statuses"] = {d: statuses[d] for d in sorted(statuses, key=lambda d: self.first[(element, d)])}

    def finish(self):
        measured = self.exited_zero + self.exited_nonzero + sum(self.by_signal.values())
        if measured == 0:
            return {
                "available": False,
                "unknown": self.unknown,
                "note": _NO_PROCESS
                if not self.unknown
                else "no process reported how it ended. Only the ptrace "
                "spine can - the hook's destructor runs before the "
                "process has a status, and not at all when one is "
                "killed - so this is a capture taken without it "
                "(`--trace-spine=on`). Reported as unavailable rather "
                "than as zero kills, which is a claim this capture "
                "cannot make.",
            }
        return {
            "available": True,
            "exited_zero": self.exited_zero,
            "exited_nonzero": self.exited_nonzero,
            "killed_by_signal": dict(sorted(self.by_signal.items())),
            "killed": sum(self.by_signal.values()),
            "unknown": self.unknown,
            "per_element": {k: self.per_element[k] for k in sorted(self.per_element)},
            "note": "How each traced process ended, from the spine's read of "
            "the kernel exit-stop. `unknown` is the processes no "
            "spine record covered - hook-only records carry no "
            "status, and one still running when the trace ended has "
            "none to carry. A `signal:9` with no cancellation around "
            "it is the shape an OOM kill leaves; `signal:15` is "
            "usually a build stopped on purpose.",
        }


def compute_resource_pressure(records: list[dict]) -> dict:
    """What each element's processes did to the disk, to memory and to
    the run queue (`UX-379`).

    The three axes bga otherwise only models. `cpu_time` says how long a
    process ran and `peak_memory` how large it got; neither can tell an
    element that was slow because it read a gigabyte from one that was
    slow because fifteen siblings preempted it, and both present as low
    CPU concurrency. These counters separate them, and they cost nothing
    - `hook.c` already reads the struct they live in.

    **Summed, unlike `peak_memory`.** A block read and a fault are
    events, not levels: two processes that each read 100 MB did read 200
    MB between them, whichever order they ran in. That is the opposite
    of `ru_maxrss`, and the reason the two aggregates look different.

    **Self only.** Every child is traced and reports its own counts, so
    folding a parent's `RUSAGE_CHILDREN` copy in would count each block
    twice - which is why `hook.c` does not write one.

    **Zero is a measurement here.** A read served from the page cache
    never reaches the block layer, so `read_bytes` of 0 means "nothing
    went to the device", not "unmeasured" - the unmeasured case is a
    process that ran no destructor, counted separately as it is
    everywhere else.
    """
    state = _ResourcePressure()
    for record in records:
        state.add(record)
    return state.finish()


class _ResourcePressure:
    """`compute_resource_pressure`, one record at a time."""

    #: The record fields this folds. All six are additive, which is what
    #: lets one loop do them; the list is `_PRESSURE_FIELDS` rather than
    #: a copy, so a seventh reaches the fold and the pairing pass at once.
    FIELDS = _PRESSURE_FIELDS

    def __init__(self):
        self.per_element: dict[str, dict] = {}

    def add(self, record):
        entry = self.per_element.get(record["element"])
        if entry is None:
            entry = dict.fromkeys(self.FIELDS, 0)
            entry["measured"] = 0
            entry["unmeasured"] = 0
            self.per_element[record["element"]] = entry
        # One field decides, rather than all six: a hook that wrote the
        # line writes every field, and a record carrying some but not
        # all came from a truncated line - which `hook.c`'s buffer is
        # sized against and which would otherwise read as a low count.
        if "read_bytes" in record:
            entry["measured"] += 1
            for name in self.FIELDS:
                entry[name] += record.get(name, 0)
        else:
            entry["unmeasured"] += 1

    def absorb(self, other: "_ResourcePressure") -> None:
        for element, theirs in other.per_element.items():
            entry = self.per_element.setdefault(element, dict.fromkeys(theirs, 0))
            for name, value in theirs.items():
                entry[name] += value

    def finish(self):
        per_element = self.per_element
        measured_total = sum(e["measured"] for e in per_element.values())
        if measured_total == 0:
            return {
                "available": False,
                "note": "no process reported these counters - either the hook "
                "predates these counters or every traced process was killed "
                "before its destructor ran. Reported as unavailable "
                "rather than as zero, which here would read as a build "
                "that touched no disk.",
            }
        for entry in per_element.values():
            total = entry["measured"] + entry["unmeasured"]
            entry["coverage"] = entry["measured"] / total if total else 0.0
        return {
            "available": True,
            "per_element": {k: per_element[k] for k in sorted(per_element)},
            "measured": measured_total,
            "unmeasured": sum(e["unmeasured"] for e in per_element.values()),
            "note": "Summed per element over the processes whose destructor "
            "ran (getrusage at exit). `read_bytes`/`written_bytes` are "
            "block-layer I/O - what reached the device - so a read "
            "served from the page cache is genuinely zero and a large "
            "figure is genuinely disk. `involuntary_switches` is the "
            "run queue preempting a process that still had work, which "
            "rises with oversubscription; `voluntary_switches` is a "
            "process choosing to wait. `major_faults` is the page "
            "pressure a memory-starved host produces.",
        }


def compute_cpu_time(records: list[dict]) -> dict:
    """Real CPU time per element, from each process's own `getrusage`
    at exit (UX-45).

    Before this, `bga` had no CPU-time measurement anywhere - which is
    why I9 reconciliation is disabled on every real run and why three
    separate report caveats have to say "this is occupancy, not CPU".
    This is the measurement; wiring it into Plane 1's utilisation
    buckets is deliberately *not* done here (Plane 2 traces one element
    under a wrapped build, Plane 1 covers the whole run, and I9 needs
    both for the same run).

    Coverage is reported, never assumed. A process killed by a signal,
    or one whose image was replaced by `exec`, runs no destructor and
    contributes no CPU time - so a per-element total is a sum over the
    processes we could see, and saying how many that was is the
    difference between a measurement and a guess.

    `children_cpu_us` is summed separately rather than added in: a
    parent's `RUSAGE_CHILDREN` already includes CPU that its reaped
    children also reported for themselves, so adding both would
    double-count. Self time is the additive quantity; children time is
    published for the wrappers (`make`, `sh`) whose own self time is
    near zero and whose subtree cost is the interesting figure.

    `kernel_cpu_us` (UX-4320) is the same two figures of each sandbox's
    first process alone, so all it waited for, recorded or not, and
    `missed_cpu_us` what `cpu_us` lacks of it: at least, for a process
    nobody waited for is in `cpu_us` only. Null where that first process
    has no figure.
    """
    state = _CpuTime()
    for record in records:
        state.add(record)
    return state.finish()


_RUNQ_UNMEASURED = (
    "the capture's hook predates the measurement, the kernel offers no /proc/self/schedstat, or every process ran "
    "a second thread or was seen by the spine alone"
)


def _runq_totals(per_element: dict) -> dict:
    """UX-2283: the run level of the elements' wait for a CPU; None, not 0, where no record measured it."""
    waited = [e for e in per_element.values() if e["runq_measured"]]
    return {
        "total_runq_us": sum(e["runq_us"] for e in waited) if waited else None,
        "total_runq_cpu_us": sum(e["runq_cpu_us"] for e in waited) if waited else None,
        "runq_measured_processes": sum(e["runq_measured"] for e in waited),
        "runq_unmeasured_processes": sum(e["runq_unmeasured"] for e in per_element.values()),
        "runq_note": (
            "Run-queue wait (/proc/self/schedstat) of processes that ran one thread only, each since its fork. It includes cgroup CPU throttling (v1 measured, v2 not). In a process record, off_cpu is time "
            "blocked, stopped or stolen by the host."
            if waited
            else _RUNQ_UNMEASURED
        ),
    }


class _CpuTime:
    """`compute_cpu_time`, one record at a time.

    `UX-297`: the per-element wall span used to be a second pass that
    re-scanned **every** record once per element - O(elements x
    processes), and 2.0 s of the 9.4 s an extraction spent on a
    200,000-process trace. The same span is a running min and max over
    the records that have an end, which is what it always meant.
    """

    def __init__(self, clock: Optional[list] = None):
        self.clock = clock or [0]
        self.per_element: dict[str, dict] = {}
        self.spans: dict[str, list] = {}
        self.spine_sourced = 0
        self.first: dict[str, int] = {}
        #: UX-2283: per element, [wait ns since the fork, CPU us of the same records, how many carried it].
        self.runq: dict[str, list] = {}
        #: UX-4320: per element, what the kernel charged its sandboxes' first processes and all they waited for, and
        #: how many of those first processes gave no figure; and each sandbox's first ppid, which only they have.
        self.trees: dict[str, list] = {}
        self.outside: dict[str, int] = {}
        #: UX-4321: per element, the part of `cpu_us` read as a process with threads left by `_exit`.
        self.left: dict[str, int] = {}
        self.first_left: set[str] = set()  # a sandbox's first process is such a one
        self.forks: dict[str, int] = {}  # UX-4463: per element, the part of `cpu_us` its programs' own forks used

    def _tree(self, record, element: str, sandbox: str, ppid: int) -> None:
        """Every sandbox is whole in one shard, its records by start, so the first one read is its first process.

        Its parent is pid 1 or outside; the spine's own is another. Any other says that the first was not seen."""
        tree = self.trees.setdefault(element, [0, 0])
        if sandbox not in self.outside:
            self.outside[sandbox] = ppid
            known = ppid < 2 or record.get("coverage") in (COVERAGE_BOTH, COVERAGE_SPINE_ONLY)
        elif ppid == 1 and self.outside[sandbox] == 0:  # the first one is pid 1 itself, and waits for these
            return
        else:
            # A pid namespace inside, whose CPU is in the first's too: 0 again, or pids that the spine knows by others.
            known = ppid > 0 and not (ppid < self.outside[sandbox] and record.get("coverage") == COVERAGE_HOOK_ONLY)
        if known and "cpu_us" in record and "children_cpu_us" in record:
            tree[0] += record["cpu_us"] + record["children_cpu_us"]
            if "cpu_left" in record:
                self.first_left.add(element)
        else:
            tree[1] += 1

    def add(self, record):
        element = record["element"]
        ppid, sandbox = record.get("ppid"), record.get("invocation")
        if sandbox is None:  # an older log: which of the element's sandboxes it was, and so whose first, is not said
            self.trees[element] = [0, 1]
        elif ppid is not None and (ppid < 2 or self.outside.get(sandbox, ppid) == ppid):
            self._tree(record, element, sandbox, ppid)
        entry = self.per_element.get(element)
        if entry is None:
            entry = self.per_element[element] = {
                "cpu_us": 0,
                "children_cpu_us": 0,
                "measured": 0,
                "unmeasured": 0,
                "wall_span_s": None,
            }
            self.first[element] = self.clock[0]
        if "cpu_us" in record:
            entry["cpu_us"] += record["cpu_us"]
            entry["children_cpu_us"] += record.get("children_cpu_us", 0)
            entry["measured"] += 1
            if "cpu_left" in record:
                self.left[element] = self.left.get(element, 0) + record["cpu_us"]
        else:
            entry["unmeasured"] += 1
        if "forks_cpu_us" in record:
            entry["cpu_us"] += record["forks_cpu_us"]
            self.forks[element] = self.forks.get(element, 0) + record["forks_cpu_us"]
        if record.get("cpu_source") == "spine":
            self.spine_sourced += 1
        if "life_runq_ns" in record and "cpu_us" in record:
            runq = self.runq.setdefault(element, [0, 0, 0])
            runq[0] += record["life_runq_ns"]
            runq[1] += record["cpu_us"]
            runq[2] += 1
        if record["end_ts"] is not None:
            span = self.spans.get(element)
            if span is None:
                self.spans[element] = [record["start_ts"], record["end_ts"]]
            else:
                span[0] = min(span[0], record["start_ts"])
                span[1] = max(span[1], record["end_ts"])

    def rekey(self, key_of) -> None:
        _rekey(self.first, key_of)

    def absorb(self, other: "_CpuTime") -> None:
        for element, theirs in other.per_element.items():
            entry = self.per_element.get(element)
            if entry is None:
                self.per_element[element] = theirs
                continue
            for name in ("cpu_us", "children_cpu_us", "measured", "unmeasured"):
                entry[name] += theirs[name]
        for element, (low, high) in other.spans.items():
            span = self.spans.setdefault(element, [low, high])
            span[0], span[1] = min(span[0], low), max(span[1], high)
        for element, theirs in other.runq.items():
            self.runq[element] = [a + b for a, b in zip(self.runq.get(element, (0, 0, 0)), theirs)]
        for element, theirs in other.trees.items():
            self.trees[element] = [a + b for a, b in zip(self.trees.get(element, (0, 0)), theirs)]
        for element, theirs in other.left.items():
            self.left[element] = self.left.get(element, 0) + theirs
        for element, theirs in other.forks.items():
            self.forks[element] = self.forks.get(element, 0) + theirs
        self.first_left |= other.first_left
        self.spine_sourced += other.spine_sourced
        _absorb_first(self.first, other.first)

    def reorder(self) -> None:
        self.per_element = _first_seen(self.per_element, self.first)

    def finish(self):
        per_element = self.per_element
        for element, entry in per_element.items():
            span = self.spans.get(element)
            if span is not None:
                entry["wall_span_s"] = span[1] - span[0]
            total = entry["measured"] + entry["unmeasured"]
            entry["coverage"] = entry["measured"] / total if total else 0.0
            # The question the micro-optimization half of the walkthrough
            # could not answer: was this element's build CPU-bound, or was
            # it waiting? Only meaningful where something was measured.
            if entry["wall_span_s"] and entry["measured"]:
                entry["cpu_per_wall_second"] = (entry["cpu_us"] / 1e6) / entry["wall_span_s"]
            else:
                entry["cpu_per_wall_second"] = None
            wait_ns, cpu_us, waited = self.runq.get(element, (0, 0, 0))
            entry["runq_us"] = wait_ns // 1000 if waited else None
            entry["runq_cpu_us"] = cpu_us if waited else None
            entry["runq_measured"], entry["runq_unmeasured"] = waited, total - waited
            charged, unread = self.trees.get(element, (0, 1))
            entry["kernel_cpu_us"] = None if unread else charged
            entry["missed_cpu_us"] = None if unread else max(0, charged - entry["cpu_us"])
            entry["left_cpu_us"] = (
                self.left.get(element, 0) if self.left else None
            )  # an older hook wrote no such reading
            entry["forks_cpu_us"] = self.forks.get(element, 0) if self.forks else None  # nor this one
            if element in self.first_left:  # and could not say what it missed here
                entry["kernel_by_reading"] = True

        measured_total = sum(e["measured"] for e in per_element.values())
        unmeasured_total = sum(e["unmeasured"] for e in per_element.values())
        # UX-108: which mechanism actually produced the seconds above. With
        # the spine on, a process the hook never entered carries
        # `/proc/<pid>/stat`'s tick-truncated figure instead, and a note
        # naming only `getrusage` would describe a measurement this report
        # did not make. Zero on every capture taken without the spine, which
        # is what keeps their reports word-for-word what they were.
        spine_sourced = self.spine_sourced
        return {
            "available": measured_total > 0,
            "measured_processes": measured_total,
            "unmeasured_processes": unmeasured_total,
            "total_cpu_us": sum(e["cpu_us"] for e in per_element.values()),
            "per_element": dict(sorted(per_element.items(), key=lambda kv: -kv[1]["cpu_us"])),
            # UX-108: which mechanism actually produced the seconds above.
            # With the spine on, a process the hook never entered carries
            # `/proc/<pid>/stat`'s tick-truncated figure instead, and a note
            # naming only `getrusage` would be describing a measurement this
            # report did not make.
            "spine_sourced_processes": spine_sourced,
            **_runq_totals(per_element),
            "note": (
                "Real CPU time (getrusage utime+stime) for processes that exited "
                "normally. "
                + (
                    "Where only the ptrace spine reached a process, the figure is "
                    "`/proc/<pid>/stat` read at its exit-stop instead, truncated to "
                    "whole 10ms ticks — so a short static process reads as zero. "
                    if spine_sourced
                    else ""
                )
                + "Processes killed by a signal or replaced by exec run no "
                "destructor and are counted as unmeasured, never as zero. This is "
                "Plane 2 only — it is not wired into Plane 1's utilisation buckets, "
                "which remain slot occupancy."
            )
            if measured_total
            else _NO_PROCESS
            if not unmeasured_total
            else (
                "No CPU time in this trace - captured with a hook that predates CPU accounting, "
                "or every process exited abnormally. Reported as unavailable rather "
                "than as zero."
            ),
        }


# UX-102: what a *configure* invocation looks like. Matched against the
# **executable**, never the whole command line - and that is a
# correction, not a precaution. Matching anywhere on the line classified
# `collect2 -plugin ... -L/buildstream-build/_build_dir/Bootstrap.cmk/cmake`
# and a `g++` compile as configure roots, because a *path argument*
# ended in `/cmake`. On the real freedesktop-sdk capture that inflated
# `cmake-stage1.bst` to 1329 CPU seconds of "configure", 34% of the
# element, by mis-filing whole subtrees under a linker.
_CONFIGURE_EXECUTABLES = (
    # autotools: `./configure`, `../configure`, `/src/foo/configure`,
    # and `config.status`, which re-runs it.
    'configure',
    'config.status',
    # autotools' own generators - they exist only to produce the
    # configure machinery, so their cost is configure cost.
    'autoconf',
    'autoreconf',
    'automake',
    'aclocal',
    'autoheader',
    'libtoolize',
    # meson's configure step.
    'meson',
)

# Wrappers whose *next* argument is the real program: `/bin/sh
# ./configure --prefix=/usr` is the ordinary autotools invocation, and
# `env FOO=1 cmake ...` is common in generated build systems.
_ARGV0_WRAPPERS = frozenset({'sh', 'bash', 'dash', 'env'})

# cmake is both phases in one binary, so it is decided by its arguments
# rather than by its name: `cmake -B... -H...` configures, `cmake
# --build` and `cmake --install` do not, and `cmake -E` is the utility
# mode the *build* uses for copies and directory creation.
_CMAKE_NON_CONFIGURE = re.compile(r'(?:^|\s)(?:--build|--install|-E)(?:\s|$)')


def _executable_candidates(cmd: str) -> list[str]:
    """The basenames that could name the program this command runs.

    Wrappers are walked through rather than stopped at:
    `/bin/sh ./configure --prefix=/usr` is the ordinary autotools
    invocation and its `argv[0]` says nothing, and `env CFLAGS=-O2
    /bin/sh ../configure` stacks two of them. Leading `VAR=value`
    assignments are skipped for the same reason, and a flag ends the
    walk - `sh -c '<script>'` runs a script, not a program named `-c`.
    """
    candidates = []
    for token in cmd.split():
        if '=' in token.split('/')[-1] and token[:1].isalpha():
            continue  # a leading `VAR=value` assignment, not the program
        if token.startswith('-'):
            # A flag: whatever the program was, it has already appeared.
            # `sh -c '<script>'` runs a script, not a program named `-c`.
            break
        base = token.rpartition("/")[2]
        candidates.append(base)
        if base not in _ARGV0_WRAPPERS:
            break  # this is the program itself
    return candidates


def is_configure_root(cmd: str) -> bool:
    """Whether this command line is a build system configuring itself.

    A *root*, not a member: the classification takes the process tree
    below it, so what this has to recognise is the entry point, and
    conftest compilers, `sed`, `grep` and the hundreds of little probes
    autotools runs come along as descendants without needing a pattern
    each.
    """
    candidates = _executable_candidates(cmd)
    if 'cmake' in candidates:
        return not _CMAKE_NON_CONFIGURE.search(cmd)
    return any(name in _CONFIGURE_EXECUTABLES for name in candidates)


def classify_configure_phase(records: list[dict]) -> dict:
    """UX-102: split each element's traced CPU into configuring and
    building, by process parentage.

    Every element that runs `cmake` or `configure` re-answers questions
    its siblings already answered - compiler identity, ABI probes,
    header checks. `UX-23` already reports those as *repeated*; this
    reports what they *cost*, which is the number a build owner acts on.

    **By parentage, not by binary name.** An autotools configure run is
    hundreds of processes - `sed`, `grep`, `cc` compiling `conftest.c` -
    and not one of them is distinguishable from build work by its own
    command line. What is distinguishable is that they descend from
    `./configure`. So one pattern per build system's entry point, and
    the tree does the rest.

    Three limits, all of which make this an **under**-count rather than
    an over-count, and all published in the payload:

    - `LD_PRELOAD` does not see statically-linked executables. If a
      configure root itself is static, its whole subtree is misfiled as
      build work.
    - A process whose parent was not traced starts a tree of its own and
      is treated as build work. Defaulting the other way would attribute
      unknown work to configure, which is the number being argued for.
    - CPU time comes from `getrusage` at exit, so a process killed by a
      signal or replaced by `exec` contributes none. Coverage is
      reported per element.

    Parentage is resolved within a sandbox (`invocation`, falling back
    to the element name), because pids are namespaced per sandbox and
    collide freely across them - the same defect `pair_events` documents.
    """
    state = _ConfigurePhase()
    for record in records:
        state.add(record)
    return state.finish()


class _ConfigurePhase:
    """`classify_configure_phase`, one record at a time.

    `UX-297`, and the only aggregate here that cannot be a per-element
    fold: a process is configure work because of *what started it*, so
    the classification needs the whole sandbox's parentage before any
    record can be classified. Two passes, then - but over the four
    things the walk reads rather than over the records.

    What is kept per process: its sandbox and pid (as one integer key),
    its parent's pid, whether its own command line is a configure root,
    which element it billed to, and its CPU time. The command line
    itself - the bulk of a record - is reduced to a boolean on arrival
    and dropped. The ancestor walk is unchanged, so the classification
    is the one this function has always made.
    """

    _NO_CPU = -1

    def __init__(self):
        # `(sandbox, pid) -> ppid`, keyed by one integer rather than by
        # a tuple: a tuple key costs its own object per process, which
        # on the traces this item is about is tens of megabytes of
        # nothing. Sandboxes are numbered as they are met and the pid
        # occupies the low bits. Last writer wins, exactly as the record
        # map this replaces did - a sandbox that recycles a pid leaves
        # the later process as that key's occupant, and changing that
        # here would change the classification.
        self.parent: dict[int, int] = {}
        # The subset of those keys whose own command line is a
        # configure entry point. A set, because on most builds it is
        # nearly empty.
        self.roots = set()
        self.sandbox_ids: dict[str, int] = {}
        # Both of the above are built in `finish`, from the rows, not as
        # the stream arrives. Measured: the parent map is ~100 bytes a
        # process, and building it during the fold puts it beside the
        # records that have not been released yet. The rows cost a
        # quarter of that, and by the time they are turned into a map
        # the records are gone.
        # One compact row per record, in arrival order.
        self.rows_sandbox = array.array("i")
        self.rows_pid = array.array("q")
        self.rows_ppid = array.array("q")
        self.rows_root = bytearray()
        self.elements: list[str] = []
        self.cpu = array.array("q")
        self.forks: dict[int, int] = {}  # UX-4463: a row's own forks' CPU, where it had any
        self.links: list[tuple[int, int, tuple]] = []  # UX-4540: sandbox, pid, forks

    _NO_PARENT = -1
    _PID_BITS = 32

    def _key(self, sandbox_id: int, pid: int) -> int:
        return (sandbox_id << self._PID_BITS) | (pid & 0xFFFFFFFF)

    def add(self, record):
        sandbox = record.get("invocation") or record.get("element")
        sandbox_id = self.sandbox_ids.get(sandbox)
        if sandbox_id is None:
            sandbox_id = self.sandbox_ids[sandbox] = len(self.sandbox_ids)
        pid = record["pid"]
        ppid = record.get("ppid")
        root = is_configure_root(record["cmd"])
        self.rows_sandbox.append(sandbox_id)
        self.rows_pid.append(pid)
        self.rows_ppid.append(self._NO_PARENT if ppid is None else ppid)
        self.rows_root.append(1 if root else 0)
        if "forks_cpu_us" in record:
            self.forks[len(self.elements)] = record["forks_cpu_us"]
            if "fork_pids" in record:
                self.links.append((sandbox_id, pid, record["fork_pids"]))
        self.elements.append(record["element"])
        self.cpu.append(record.get("cpu_us", self._NO_CPU))

    def _is_configure(self, sandbox_id, pid, ppid, own_root) -> bool:
        """The walk `classify_configure_phase` has always made, over the
        parent map rather than over the records."""
        if own_root:
            return True
        seen = {self._key(sandbox_id, pid)}
        current = None if ppid == self._NO_PARENT else ppid
        while current is not None:
            key = self._key(sandbox_id, current)
            if key in seen:  # defensive: a pid cycle is not possible,
                return False  # but cheap to refuse
            seen.add(key)
            if key not in self.parent:
                return False
            if key in self.roots:
                return True
            parent_pid = self.parent[key]
            current = None if parent_pid == self._NO_PARENT else parent_pid
        return False

    def finish(self):
        return self.totals().finish()

    def totals(self) -> "_ConfigureTotals":
        """Per element, the classified counts and CPU; UX-1439: a sandbox shard's partial, every chain inside it."""
        # The parent map, last-writer-wins in arrival order - the same
        # rule the record map this replaces followed, and the reason a
        # sandbox that recycles a pid classifies the way it always did.
        for index in range(len(self.rows_pid)):
            key = self._key(self.rows_sandbox[index], self.rows_pid[index])
            self.parent[key] = self.rows_ppid[index]
            if self.rows_root[index]:
                self.roots.add(key)
            else:
                self.roots.discard(key)
        for sandbox, pid, forked in self.links:
            for child in forked:
                self.parent.setdefault(self._key(sandbox, child), pid)

        per_element: dict[str, dict] = {}
        first: dict[str, int] = {}
        for index, element in enumerate(self.elements):
            entry = per_element.get(element)
            if entry is None:
                first[element] = index
                entry = per_element[element] = {
                    "configure_cpu_us": 0,
                    "build_cpu_us": 0,
                    "configure_processes": 0,
                    "build_processes": 0,
                    "measured": 0,
                    "unmeasured": 0,
                }
            configure = self._is_configure(
                self.rows_sandbox[index], self.rows_pid[index], self.rows_ppid[index], self.rows_root[index]
            )
            entry["configure_processes" if configure else "build_processes"] += 1
            cpu = self.cpu[index]
            if cpu != self._NO_CPU:
                entry["measured"] += 1
                entry["configure_cpu_us" if configure else "build_cpu_us"] += cpu
            else:
                entry["unmeasured"] += 1
            if index in self.forks:
                entry["configure_cpu_us" if configure else "build_cpu_us"] += self.forks[index]
        return _ConfigureTotals(per_element, first)


class _ConfigureTotals:
    """`_ConfigurePhase` classified: per-element integer counts, which sum across shards, and each one's first record."""

    def __init__(self, per_element: dict[str, dict], first: dict[str, int]):
        self.per_element = per_element
        self.first = first

    def rekey(self, key_of) -> None:
        _rekey(self.first, key_of)

    def absorb(self, other: "_ConfigureTotals") -> None:
        for element, theirs in other.per_element.items():
            entry = self.per_element.setdefault(element, dict.fromkeys(theirs, 0))
            for name, value in theirs.items():
                entry[name] += value
        _absorb_first(self.first, other.first)

    def reorder(self) -> None:
        self.per_element = _first_seen(self.per_element, self.first)

    def finish(self):
        per_element = self.per_element
        for entry in per_element.values():
            total_cpu = entry["configure_cpu_us"] + entry["build_cpu_us"]
            entry["configure_share"] = entry["configure_cpu_us"] / total_cpu if total_cpu else None
            total_processes = entry["configure_processes"] + entry["build_processes"]
            entry["coverage"] = entry["measured"] / total_processes if total_processes else 0.0

        configure_total = sum(e["configure_cpu_us"] for e in per_element.values())
        cpu_total = configure_total + sum(e["build_cpu_us"] for e in per_element.values())
        return {
            "available": bool(per_element),
            "configure_cpu_us": configure_total,
            "total_cpu_us": cpu_total,
            "configure_share": configure_total / cpu_total if cpu_total else None,
            "per_element": dict(
                sorted(
                    per_element.items(),
                    key=lambda kv: -kv[1]["configure_cpu_us"],
                )
            ),
            "note": (
                "Configure-phase CPU is every traced process descending from a build "
                "system's configure entry point (./configure, config.status, cmake "
                "without --build/--install/-E, meson setup, the autotools generators). "
                "Classified by parentage, so a process is configure work because of "
                "what started it, not what it is called. Statically-linked processes "
                "are invisible to LD_PRELOAD and a process with no traced parent is "
                "counted as build work — both make this a floor."
            ),
        }


# UX-107: how far the two mechanisms' CPU figures may differ before the
# disagreement is worth reporting.
#
# They measure the same quantity by different means - `getrusage` at
# exit against `/proc/<pid>/stat` read at the exit-stop - and are
# expected to agree to the clock tick. `/proc` reports in `USER_HZ`
# (10ms on every Linux this runs on), so a difference of one tick is
# quantization rather than disagreement; anything past a handful of them
# is a fact about the capture.
CPU_RECONCILIATION_TOLERANCE_US = 50_000


def compute_stream_coverage(records: list[dict], fork_only_exits: int = 0, unmatched_ends: int = 0) -> dict:
    """UX-107: coverage as a measured number rather than a footnote.

    Before the spine there was one sentence, printed identically whether
    the trace had missed nothing or everything. With two streams there
    are three real classes and the report can count them:

    - `spine+hook` - seen by both, and so complete: lifecycle, CPU,
      memory *and* opened paths.
    - `spine-only` - a statically-linked process. Fully measured except
      for opens, which need in-process interposition the spine
      deliberately does not do.
    - `hook-only` - either the spine was off (every capture before
      `UX-106`) or it missed something, which is itself worth knowing.

    Also reconciles the CPU figures the two mechanisms measured
    independently, in the `UX-53` spirit: a quantity computed twice is a
    free test. Disagreements are counted and the worst is named; nothing
    is averaged, because averaging two measurements hides the fact that
    they differed.
    """
    state = _StreamCoverage()
    for record in records:
        state.add(record)
    return state.finish(fork_only_exits=fork_only_exits, unmatched_ends=unmatched_ends)


class _StreamCoverage:
    """`compute_stream_coverage`, one record at a time.

    `UX-297`: every figure here is a counter except the CPU
    disagreements, and those are the records where the two mechanisms
    differ by more than a few clock ticks - a handful on a real capture,
    and the only place a command line is kept.
    """

    def __init__(self, clock: Optional[list] = None):
        self.clock = clock or [0]
        self.records = 0
        self.counts: dict[str, int] = {}
        self.disagreements: list[dict] = []
        self.disagreement_at: list[int] = []  # UX-1439: each one's record, the tie-break on an equal delta
        self.reconciled = 0
        self.spine_total = 0
        self.hook_total = 0
        self.cpu_from_spine_only = 0
        self.exec_chains_collapsed = 0

    def add(self, record):
        self.records += 1
        coverage = record.get("coverage", COVERAGE_HOOK_ONLY)
        self.counts[coverage] = self.counts.get(coverage, 0) + 1
        if record.get("cpu_source") == "spine":
            self.cpu_from_spine_only += 1
        if record.get("exec_chain", 1) > 1:
            self.exec_chains_collapsed += 1
        if "hook_cpu_us" not in record or "spine_cpu_us" not in record:
            return
        self.reconciled += 1
        self.spine_total += record["spine_cpu_us"]
        self.hook_total += record["hook_cpu_us"]
        delta = abs(record["hook_cpu_us"] - record["spine_cpu_us"])
        if delta > CPU_RECONCILIATION_TOLERANCE_US:
            self.disagreements.append(
                {
                    "pid": record["pid"],
                    "element": record["element"],
                    "spine_cpu_us": record["spine_cpu_us"],
                    "hook_cpu_us": record["hook_cpu_us"],
                    "delta_us": delta,
                    "cmd": record["cmd"][:120],
                }
            )
            self.disagreement_at.append(self.clock[0])

    def rekey(self, key_of) -> None:
        self.disagreement_at = [key_of(at) for at in self.disagreement_at]

    def absorb(self, other: "_StreamCoverage") -> None:
        for name in (
            "records",
            "reconciled",
            "spine_total",
            "hook_total",
            "cpu_from_spine_only",
            "exec_chains_collapsed",
        ):
            setattr(self, name, getattr(self, name) + getattr(other, name))
        for coverage, count in other.counts.items():
            self.counts[coverage] = self.counts.get(coverage, 0) + count
        self.disagreements += other.disagreements
        self.disagreement_at += other.disagreement_at

    def finish(self, fork_only_exits: int = 0, unmatched_ends: int = 0):
        if not self.records:
            return {}
        counts = self.counts
        opens_covered = counts.get(COVERAGE_BOTH, 0) + counts.get(COVERAGE_HOOK_ONLY, 0)
        at = self.disagreement_at
        order = sorted(range(len(self.disagreements)), key=lambda i: (-self.disagreements[i]["delta_us"], at[i]))
        disagreements = [self.disagreements[i] for i in order]
        # The per-process check above cannot see a *systematic* difference:
        # 663 pairs each within one clock tick still summed to 58.47s against
        # 54.14s on a real examples/06 capture - a 7.4% aggregate gap, and
        # every pair individually "agreeing". Measured on the same
        # population the per-process check ran on, because a total over one
        # set compared with a total over another measures the sets.
        aggregate = None
        if self.reconciled:
            spine_total = self.spine_total
            hook_total = self.hook_total
            aggregate = {
                "processes": self.reconciled,
                "spine_cpu_us": spine_total,
                "hook_cpu_us": hook_total,
                "delta_us": spine_total - hook_total,
                # Against the hook's total, because that is the figure the
                # merged model uses - a percentage of the number nobody
                # consumes measures nothing a reader can act on.
                "delta_pct": ((spine_total - hook_total) / hook_total * 100 if hook_total else 0.0),
            }
        return {
            "processes": self.records,
            "by_coverage": dict(sorted(counts.items())),
            # Opened paths need the hook. This is the share of processes any
            # opens-based finding (`UX-46`'s declared-vs-used) can speak
            # about at all - published because the alternative is a finding
            # that reads as "no unused dependencies" when it means "nobody
            # could look".
            "opens_covered_processes": opens_covered,
            "opens_coverage": opens_covered / self.records,
            "cpu_reconciled_processes": self.reconciled,
            # UX-107: how many processes' CPU time is a tick-truncated
            # figure because no finer one exists for them. Published because
            # a static-heavy build's CPU total is materially low and the
            # report must say so rather than let the number pass as exact.
            "cpu_from_spine_only": self.cpu_from_spine_only,
            # UX-123: pids that ran more than one image. Collapsed into one
            # record each, because the kernel's CPU and RSS figures are
            # per-pid and cumulative across execs - published so a reader can
            # see the collapse rather than wonder where the records went.
            "exec_chains_collapsed": self.exec_chains_collapsed,
            # UX-123: exits recorded for pids that never exec'd - a
            # fork-without-exec child is the same program as its parent and
            # wears its cmdline, so it is not a process to list. Dropped, and
            # said so.
            "fork_only_exits": fork_only_exits,
            # UX-133: an END with no START that the *hook* produced. Only the
            # spine can see a fork-without-exec exit, so a hook orphan is a
            # truncated log or a lost START - a different fact, and one the
            # old single count asserted was something it is not.
            "unmatched_ends": unmatched_ends,
            "cpu_disagreements": disagreements[:8],
            "cpu_disagreement_count": len(disagreements),
            "cpu_aggregate": aggregate,
            "note": (
                "Process coverage is the union of both mechanisms; opens coverage is the "
                "hook's alone, since opened paths need in-process interposition. A "
                "`spine-only` process is fully measured except for its opens. CPU time "
                "reported for a process seen by both is the spine's per-process figure, "
                "never the sum of the two — and it is the later of the two "
                "measurements, since the hook's destructor runs before the process is "
                "finished while the spine reads /proc at the kernel's exit-stop."
            ),
        }


class Plane2Fold:
    """Every Plane 2 aggregate, folded from a record stream.

    `UX-297`, Direction 15's rules 2 and 5. `summarize` used to take the
    whole record list and hand it to ten functions that each walked it
    again; the list itself was then embedded in the report. Measured on
    a 200,000-process trace, holding it cost 204 MB of a 267 MB
    extraction, and at the field's 2.7 M processes the same list is
    ~2.9 GB - allocated on the machine that has just finished the build.

    Each aggregate is the same computation, split into `add` and
    `finish`. `summarize(records)` folds a list and is byte-identical by
    construction, so every existing caller and every existing guard is
    the migration's equality check; `load_and_summarize` folds the
    stream and never builds the list at all.

    What is still O(processes) is named rather than hidden: the
    concurrency sweeps keep two `array('d')` of timestamps (16 bytes a
    process against ~1.2 kB for the record), and the configure
    classifier keeps a parent map, because a process is configure work
    because of what started it and that cannot be known until the
    sandbox is complete.
    """

    def __init__(self, resolved: Optional[dict[str, str]] = None, cpu_windows: Optional[dict] = None):
        # `UX-56`'s correction, applied as each record arrives rather
        # than by a second pass that rewrites the list in place - there
        # is no list to rewrite. Every aggregate is keyed on the element
        # name, so the correction has to happen before the fold, not
        # after it.
        self.resolved = resolved or {}
        self.relabelled = 0
        self.count = 0
        self.matched = 0
        self.open_records = 0
        self.by_binary: dict[str, int] = {}
        self.by_element: dict[str, int] = {}
        self.wall_start = None
        self.wall_end = None
        # UX-1439: the record's index in this fold, which each accumulator notes beside a key it meets first.
        self.clock = clock = [0]
        self.first_binary: dict[str, int] = {}
        self.first_element: dict[str, int] = {}
        self.concurrency = _MaxConcurrency()
        self.cpu_time = _CpuTime(clock)
        self.configure: Any = _ConfigurePhase()  # a `_ConfigureTotals` once `partial` ran
        self.peak_memory = _PeakMemory()
        self.slot_memory = slot_memory.SlotMemory()
        self.pressure = _ResourcePressure()
        self.outcomes = _ProcessOutcomes(clock)
        self.binary_cost = _BinaryCost(clock)
        self.subtrees = source_subtree.SubtreeCost()
        self.recc = recc_cost.ReccCost(start_order=True)
        self.bazel = bazel_clients.BazelClients()
        self.blocked: Any = _BlockedTime(self.configure)  # a `_BlockedTotals` once `partial` ran
        self.parallelism = _PerElementParallelism(cpu_windows, clock, self.configure)
        self.redundancy = _RedundantOperations(clock)
        self.coverage = _StreamCoverage(clock)
        self.opens_coverage = _ElementOpensCoverage(clock)
        self.sandboxes = _SandboxDurations()

    def add(self, record: dict) -> None:
        element = self.resolved.get(str(record.get("invocation")))
        if element and record.get("element") != element:
            record["element"] = element
            self.relabelled += 1
        at = self.clock[0] = self.count
        self.count = at + 1
        if record["open"]:
            self.open_records += 1
        else:
            self.matched += 1
        facts = _CommandFacts(record["cmd"])
        name = facts.binary
        if name not in self.by_binary:
            self.by_binary[name] = 0
            self.first_binary[name] = at
        self.by_binary[name] += 1
        element = record["element"]
        if element not in self.by_element:
            self.by_element[element] = 0
            self.first_element[element] = at
        self.by_element[element] += 1
        start = record["start_ts"]
        end = record["end_ts"] if record["end_ts"] is not None else start
        self.wall_start = start if self.wall_start is None else min(self.wall_start, start)
        self.wall_end = end if self.wall_end is None else max(self.wall_end, end)
        self.concurrency.add(record)
        self.cpu_time.add(record)
        self.configure.add(record)
        self.peak_memory.add(record)
        self.slot_memory.add(record, facts.cost_binary)
        self.pressure.add(record)
        self.outcomes.add(record)
        self.binary_cost.add(record, facts)
        self.subtrees.add(record, facts.cost_binary)
        self.recc.add(record)
        self.bazel.add(record, name, record.get("coverage", COVERAGE_HOOK_ONLY) == COVERAGE_HOOK_ONLY)
        self.blocked.add(record, facts)
        self.parallelism.add(record, facts)
        self.redundancy.add(record, facts)
        self.coverage.add(record)
        self.opens_coverage.add(record)
        self.sandboxes.add(record)

    #: UX-1439: the accumulators that note a record index beside each key they meet first; all but `coverage`
    #: publish in that order, and it breaks a tie with it. The rest merge by sums and extremes alone.
    _KEYED = ("cpu_time", "configure", "outcomes", "binary_cost", "parallelism", "redundancy", "opens_coverage")
    _SUMMED = (
        *("coverage", "concurrency", "peak_memory", "slot_memory", "pressure"),
        *("blocked", "subtrees", "recc", "bazel"),
    )

    def partial(self, key_of: Optional[Callable[[int], int]] = None, aside: Optional[str] = None) -> "Plane2Fold":
        """UX-1439: this fold as a sandbox shard hands it back.

        The configure walk and the blocked-time chains finish here - a ppid chain never leaves its sandbox, so
        never its shard - and `key_of` turns each first-seen record index into the global order key, which
        `merge` compares across shards. None keeps the indices: one shard, nothing to compare against.
        `aside` (UX-3782): the scratch path a worker leaves the texts at that `merge` may not need."""
        self.parallelism.resolve(aside and aside + ".texts")
        self.concurrency.settle()
        self.slot_memory.settle()
        self.recc.settle()
        self.blocked = self.blocked.totals()
        self.configure = self.configure.totals()
        self.resolved = {}
        if key_of is not None:
            _rekey(self.first_binary, key_of)
            _rekey(self.first_element, key_of)
            for name in (*self._KEYED, "coverage"):
                getattr(self, name).rekey(key_of)
        if aside is not None:
            self.redundancy.put_aside(aside + ".once")
        return self

    @classmethod
    def merge(cls, partials: Iterable["Plane2Fold"], cpu_windows: Optional[dict] = None) -> "Plane2Fold":
        """UX-1439: the shards' partials as one fold over every record: integer sums, min and max, and each
        first-seen order by the least key any shard noted. `report` runs the cross-element finishes on it."""
        partials = iter(partials)
        fold = next(partials)
        while (other := next(partials, None)) is not None:
            fold.relabelled += other.relabelled
            fold.count += other.count
            fold.matched += other.matched
            fold.open_records += other.open_records
            for mine, theirs in ((fold.by_binary, other.by_binary), (fold.by_element, other.by_element)):
                for key, count in theirs.items():
                    mine[key] = mine.get(key, 0) + count
            _absorb_first(fold.first_binary, other.first_binary)
            _absorb_first(fold.first_element, other.first_element)
            if fold.wall_start is None:
                fold.wall_start, fold.wall_end = other.wall_start, other.wall_end
            elif other.wall_start is not None and fold.wall_end is not None and other.wall_end is not None:
                fold.wall_start, fold.wall_end = (
                    min(fold.wall_start, other.wall_start),
                    max(fold.wall_end, other.wall_end),
                )
            for name in (*cls._KEYED, *cls._SUMMED):
                getattr(fold, name).absorb(getattr(other, name))
            fold.sandboxes.merge(other.sandboxes)
            del other
        fold.by_binary = _first_seen(fold.by_binary, fold.first_binary)
        fold.by_element = _first_seen(fold.by_element, fold.first_element)
        for name in cls._KEYED:
            getattr(fold, name).reorder()
        fold.parallelism.cpu_windows = cpu_windows or {}
        return fold

    def observed_binaries(self) -> dict[str, set[str]]:
        """`UX-385`: every binary each element's records named.

        Delegated rather than recomputed - the binary counter has
        already visited every record, and a second walk would be the
        thing `UX-297` removed.
        """
        return self.binary_cost.observed()

    def report(self, correlation: Optional[dict] = None, fork_only_exits: int = 0, unmatched_ends: int = 0) -> dict:
        return _summarize_folded(
            self, correlation=correlation, fork_only_exits=fork_only_exits, unmatched_ends=unmatched_ends
        )


def summarize(
    records: list[dict], correlation: Optional[dict] = None, fork_only_exits: int = 0, unmatched_ends: int = 0
) -> dict:
    """The report over a record list. `UX-297`: a fold with the list
    poured into it, so the list-based and streaming paths cannot
    disagree - they are one code path with two callers."""
    fold = Plane2Fold()
    for record in records:
        fold.add(record)
    return fold.report(correlation=correlation, fork_only_exits=fork_only_exits, unmatched_ends=unmatched_ends)


def _summarize_folded(
    fold: "Plane2Fold", correlation: Optional[dict] = None, fork_only_exits: int = 0, unmatched_ends: int = 0
) -> dict:
    by_binary = fold.by_binary
    by_element = fold.by_element
    wall_start, wall_end = fold.wall_start, fold.wall_end
    open_records = fold.open_records
    redundant_operations, redundant_coverage = fold.redundancy.finish()
    return {
        # `UX-297`: the shape this document is. Every report written
        # before this item carried the whole per-process record list
        # under `"processes"` and no stamp; every report written after
        # carries the aggregates alone and this one. A reader that has
        # to tell them apart has a field to read rather than a key to
        # guess from.
        "schema": PLANE2_SCHEMA,
        "process_count": fold.count,
        "matched_count": fold.matched,
        "open_count": open_records,
        "open_records_note": (
            "Processes with no observed exit are excluded from the peak, not "
            "assumed to run indefinitely. Real cause, confirmed against this tool's own "
            "prototype run: a `sh -c '<command>'` wrapper that forks a child for the "
            "real command and then exits via `_exit()` once it completes — `_exit()` "
            "bypasses the normal exit path, so this hook's destructor never fires for "
            "the wrapper itself, even though it exited quickly and normally."
        )
        if open_records
        else None,
        "by_binary": dict(sorted(by_binary.items(), key=lambda kv: -kv[1])),
        "by_element": dict(sorted(by_element.items(), key=lambda kv: -kv[1])),
        # UX-56: whether those element names are element names at all.
        "element_attribution": assess_element_attribution(by_element),
        # UX-56: how the names above were arrived at, when a
        # correlation ran. Absent when it did not.
        "invocation_correlation": correlation,
        "max_concurrency": fold.concurrency.finish(),
        # UX-45: real, kernel-measured CPU time per element.
        "cpu_time": fold.cpu_time.finish(),
        # UX-102: of that CPU, how much was the build system working out
        # how to build rather than building.
        "configure_phase": fold.configure.finish(),
        "peak_memory": fold.peak_memory.finish() | fold.slot_memory.report_keys(),  # UX-3041
        # `UX-379`: disk, page pressure and preemption, from the struct
        # `peak_memory` above already reads one field of.
        "resource_pressure": fold.pressure.finish(),
        # `UX-378`: the evidence an OOM leaves, which the spine already
        # wrote and no report had a key for.
        "process_outcomes": fold.outcomes.finish(),
        # UX-69: where the time went inside each element, not how many
        # times something ran.
        "binary_cost": fold.binary_cost.finish(blocked=fold.blocked.finish(), unparented=fold.blocked.unparented),
        # UX-1573: each element's compiler-proper CPU by source subtree, beside the binaries it sums.
        "compile_cost_by_subtree": fold.subtrees.finish(),
        # UX-1808: what recc did per element, from the tree and from its own statsd file.
        **fold.recc.report_keys(),
        **fold.bazel.report_keys(),  # UX-3063
        # UX-32: per-element achieved parallelism - the question this
        # plane exists to answer. See compute_per_element_parallelism.
        "per_element_parallelism": fold.parallelism.finish(),
        "wall_span_s": (wall_end - wall_start) if wall_start is not None and wall_end is not None else None,
        "redundant_operations": redundant_operations,
        # UX-73: additive sibling key - what the list above excluded and
        # why, and the note that its figures do not add. Kept beside the
        # findings rather than folded into them, the same shape UX-04's
        # `attribution_hints` uses, so an existing consumer of
        # `redundant_operations` sees no change.
        "redundant_operations_coverage": redundant_coverage,
        "static_binary_disclaimer": STATIC_BINARY_DISCLAIMER,
        # UX-107: which mechanism saw each process, as counts rather
        # than as a footnote.
        "stream_coverage": fold.coverage.finish(fork_only_exits=fork_only_exits, unmatched_ends=unmatched_ends),
    }


# UX-38: the keys `summarize` always emits. Used to recognize a
# previously-saved JSON *report* being handed to `report`, which
# otherwise parses as zero trace lines and prints a confident, wrong
# "Processes traced: 0" with exit 0.
#
# `UX-297` took `processes` out of that set along with the list itself.
# The remaining four are still emitted by every report this tool has
# ever written, so a legacy monolith is recognized by exactly the same
# rule as a new aggregates-only report - which is what keeps an old
# store readable.
_REPORT_MARKER_KEYS = frozenset({"process_count", "matched_count", "by_binary", "by_element"})


class EmptyTraceError(TraceError):
    """A trace log that yielded no parseable events at all.

    Distinct from a genuinely empty trace: an empty *log* (nothing ran,
    or the hook never loaded) is a legitimate zero-process result, but a
    file whose every line failed to parse is a wrong-input error, and the
    two used to render identically.
    """


def load_saved_report(path: str) -> Optional[dict]:
    """UX-38: return a previously-saved JSON report if `path` is one,
    else None. `run` writes its report to a JSON file, so that file - not
    the raw log, which `run` discards unless --raw-log is passed - is the
    artifact most sessions actually keep, and re-rendering it was
    impossible.
    """
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, UnicodeDecodeError, OSError):
        return None
    if isinstance(data, dict) and _REPORT_MARKER_KEYS.issubset(data.keys()):
        return data
    return None


def named_events(events, names: Optional[dict]):
    """The events, each under the element its sandbox was resolved to (UX-4461); its own tag where none was."""
    for event in events:
        if names:
            event["element"] = names.get(str(event.get("invocation"))) or event["element"]
        yield event


def load_records(
    raw_log_path: str, merge: bool = True, firsts: Optional[FirstStarts] = None, names: Optional[dict] = None
) -> list[dict]:
    """Every process record a raw trace log holds.

    `UX-297` took the record list out of the report, so the log it came
    from is where it lives - which is what a snapshot keeps anyway
    (`plane2.log.gz`) and what the timeline is already rendered from.
    This is the one call that rebuilds it, for the consumers that
    genuinely need per-process rows: the trace converter, and a
    ground-truth test checking records against arithmetic.

    Deliberately **not** on any `bga view` or `bga analyze` path. Every
    published number is a per-element reduction, and reading the rows
    to reach one is the defect this item is about.

    `merge=False` returns the paired rows without `UX-107`'s two-stream
    join, which is what the trace converter has always drawn: one bar
    per *record*, so a dynamically-linked process seen by both the hook
    and the spine gets two. Whether the timeline should draw the merged
    process instead is a real question and `UX-298`'s, not this item's -
    changing it here would have been a silent edit to what the timeline
    shows, under a change about memory.

    `UX-297`: streamed, so the events never exist as a list beside the
    records they became. The rows come back sorted by start, which is
    what `pair_events` always returned and what every caller reads. `firsts` watches the events (UX-3770).
    """
    with _open_maybe_gzipped(raw_log_path) as handle:
        events = named_events(stream_trace_events(handle), names)
        records = sorted(
            stream_records(events if firsts is None else firsts.watch(events)), key=lambda record: record["start_ts"]
        )
    return merge_record_streams(records) if merge else records


def _gzipped(path: str) -> bool:
    with open(path, "rb") as probe:
        return probe.read(2) == b"\x1f\x8b"


def _open_maybe_gzipped(path: str, errors: str = "ignore"):
    """The raw log, compressed or not (`UX-330`).

    Every snapshot stores its Plane 2 log as `plane2.log.gz` - the
    capture writes it compressed and `bga timeline` and `bga correlate`
    both read it that way. `bga capture report` opened it as plain text,
    found no parseable event in the deflate stream, and said *"this
    error means the file is neither"* a raw trace nor a JSON report.
    It is a raw trace; it is gzipped. The refusal named the one thing
    that was not wrong with the file.

    Detected by magic number rather than by extension: a log named
    `.log` that happens to be compressed is the same file, and a
    reader who renamed it should not get a different answer.
    """
    if _gzipped(path):
        return gzip.open(path, "rt", encoding="utf-8", errors=errors)
    return open(path, encoding="utf-8", errors=errors)


def load_and_summarize(
    raw_log_path: str,
    project_dir: Optional[str] = None,
    invocation_log_path: Optional[str] = None,
    plane1_log_path: Optional[str] = None,
    cpu_samples_path: Optional[str] = None,
    element_projects: Optional[dict[str, str]] = None,
    element_logs_dir: Optional[str] = None,
    jobserver_reads: Optional[JobserverReads] = None,
    trace_short: bool = False,
) -> dict:
    """Parse a raw trace log into a report.

    `project_dir` (UX-46) enables the declared-vs-used dependency
    analysis, which needs to ask BuildStream what each element's artifact
    staged. Omitted - the default, and what `report` does without a
    project - the rest of the report is exactly as before.
    `element_projects` (UX-1320, `read_element_projects`) keys a junctioned
    sandbox by its full Plane 1 name. `jobserver_reads` (UX-1440), when given, is
    filled by the shards' own pairing, so the jobserver's two readers need no pass.
    `trace_short` (UX-2682): the log's disk was full, so whole lines may be gone unseen.
    """
    # UX-168: stream it. `stream_trace_events` takes the handle directly,
    # so the file is never held as one string beside the events it
    # produced.
    # UX-297: and the events are never held either. This used to build
    # the whole event list, count over it, and pair it - 212.6 MB of a
    # 340.8 MB peak on a 200,000-process trace, for a list nothing kept.
    # Parsing and pairing are now one pass, and the counts the report
    # needs are filled by the pass that already visits every event.
    # UX-1432, UX-1439: parsed, paired and folded in sandbox shards, a process each on a large log, the opens beside.
    workers = parallel_workers(raw_log_path)
    # UX-3200: read before the trace, whose records take their own sandbox where a shim pid was used again.
    sandboxes, unread_rows, windows = [], 0, {}
    if invocation_log_path and os.path.exists(invocation_log_path):
        sandboxes, unread_rows = read_sandbox_rows(invocation_log_path)
        sandboxes, windows = split_shared_pids(sandboxes)
    asked = _asked(windows, jobserver_reads.asks if jobserver_reads is not None else None)
    pool = _Workers(raw_log_path, **asked) if workers > 1 else None
    try:
        # A list the fold empties, so the packed store dies at its `del`, not with this frame.
        with progress.part("records"):
            path = pool.inflate() if pool and _gzipped(raw_log_path) else None  # UX-1439: inflated once, then sampled
            workers = parallel_workers(path) if path else workers
            path = path or raw_log_path
            opens_job = pool.start("opens") if pool and workers > 1 else None
            progress.part_note(workers=workers)
            parsed_records = list(
                parse_records(
                    path,
                    workers,
                    pool,
                    _correlates(invocation_log_path, plane1_log_path),
                    jobserver_reads is not None,
                    **asked,
                )
            )
            if jobserver_reads is not None:
                jobserver_reads.merge(parsed_records[0].reads)
                jobserver_reads.sandboxes_of = {pid: len(began) for pid, began in windows.items()}
        return _summarize_records(
            path,
            parsed_records,
            pool,
            opens_job,
            sandboxes=(sandboxes, unread_rows, windows),
            named=raw_log_path,
            project_dir=project_dir,
            invocation_log_path=invocation_log_path,
            plane1_log_path=plane1_log_path,
            cpu_samples_path=cpu_samples_path,
            element_projects=element_projects,
            element_logs_dir=element_logs_dir,
            trace_short=trace_short,
            named_sandboxes=jobserver_reads.named if jobserver_reads is not None else {},
        )
    finally:
        if pool:
            pool.close()


def _say_none_met(report: dict, rows: list) -> None:
    """A hook that reads threaded leavers (UX-4321) or forks (UX-4463) and met none says 0; null is an older one's."""
    for word, key in (("leavers_read", "left_cpu_us"), ("forks_read", "forks_cpu_us")):
        if rows and all(row.get(word) is True for row in rows):
            for entry in report["cpu_time"]["per_element"].values():
                entry[key] = entry[key] or 0


def _summarize_records(
    raw_log_path: str,
    parsed_records: list,
    pool: Optional[_Workers],
    opens_job,
    *,
    sandboxes: tuple[list, int, dict],
    named: Optional[str] = None,
    project_dir: Optional[str],
    invocation_log_path: Optional[str],
    plane1_log_path: Optional[str],
    cpu_samples_path: Optional[str],
    element_projects: Optional[dict[str, str]],
    element_logs_dir: Optional[str],
    trace_short: bool = False,
    named_sandboxes: dict,
) -> dict:
    """`load_and_summarize` from its records on: the fold, the opens and the project's reads.

    `parsed_records` is `parse_records`'s result as a list, emptied here: this frame owns the store. `sandboxes` is
    the invocation log's rows, how many could not be read, and `split_shared_pids`' windows. `named_sandboxes`
    takes each sandbox's element.
    """
    records, unmatched, parsed = parsed_records
    parsed_records.clear()
    if not parsed and not unmatched.get("unreadable") and os.path.getsize(raw_log_path) > 0:
        # UX-38: non-empty file, nothing parseable in it. Almost
        # always the wrong file (this tool's own JSON report is the
        # usual culprit); never something to report as "0 processes
        # traced".
        raise EmptyTraceError(
            f"{named or raw_log_path}: no trace events could be parsed from this file. "
            "`report` expects a raw trace log (as written by `run --raw-log`). "
            "If this is a JSON report written by `run`, it is now rendered "
            "directly - this error means the file is neither."
        )
    # UX-107: one process, one entry. With the spine running every
    # dynamically-linked process appears in both streams, and
    # summing them would double-count exactly the CPU and
    # concurrency this plane exists to measure. A capture with no
    # spine records passes through unchanged, which is what keeps
    # every pre-spine capture parsing byte-identically.
    # UX-123: counted from the events, since pairing drops them.
    # UX-169: counted *before* pairing, so the event list could be
    # dropped the moment the records existed - a quarter of a
    # gigabyte on a 400k-process trace, alive for no reason at the
    # exact moment the report's own aggregates were being built.
    # UX-297: there is no second walk now, and no list to drop. The
    # pairing pass fills `unmatched` as it runs, because after it
    # the events are gone - and the open-set that count needs is the
    # one that loop already keeps. The records are still sorted by
    # start, which is the order every downstream reader has always
    # seen; that list is the remaining floor, and it is O(processes)
    # rather than O(events).
    # UX-1242: packed, a record a fifth of its dict; `merged()` is the join.
    fork_only_exits = unmatched["fork_only"]
    unmatched_ends = unmatched["unmatched"]

    # UX-56: correct collapsed element names before anything is computed
    # from them - every downstream signal (declared-vs-used, per-element
    # parallelism, CPU time, peak memory) is keyed on this name, so a
    # correction applied later would leave them all disagreeing.
    correlation, spans, logs = None, [], None
    # UX-113: the spine policy's own decisions, which only the shim knows
    # and only the invocation log carries. Read whenever that log exists,
    # not only when a correlation is being computed: "the policy skipped
    # this element" and "this element ran no processes" are different
    # facts, and the trace alone cannot tell them apart.
    spine_policy = None
    rows, unread_rows, windows = sandboxes
    unreadable = {
        **_NOTHING_UNREAD,
        "trace_lines": unmatched.get("unreadable", 0),
        "invocation_rows": unread_rows,
    }
    if any("spine_traced" in entry for entry in rows):
        traced = sum(1 for entry in rows if entry.get("spine_traced"))
        spine_policy = {
            "sandboxes": len(rows),
            "spine_traced": traced,
            "policy": ("on" if traced == len(rows) else "off" if traced == 0 else "auto"),
        }
    # `os.path.exists` and not just a truthy path: a build in which no
    # sandbox ran at all - every element a cache hit, which is the
    # *ordinary* second run of UX-126's loop - never creates the file,
    # and this used to raise FileNotFoundError from inside the capture,
    # after the build, discarding a report that was otherwise complete.
    with progress.part("correlation"):
        # `_correlates`, spelled out so the type checker narrows both paths.
        if invocation_log_path and os.path.exists(invocation_log_path) and plane1_log_path:
            spans = build_spans_from_wrapped_log(plane1_log_path)
            # UX-64: give the correlation real intervals rather than start
            # instants. Under `--builders 4` an instant sits inside four
            # overlapping spans and resolves almost nothing.
            logs = element_command_digests(plane1_log_path, element_logs_dir).with_open(spans)
            correlation = correlate_invocations(
                _never_by_timing(rows, windows, logs.digests),
                spans,
                durations=records.durations.finish(),
                command_digests=logs.digests,
                settled=logs.settled,
            )
            correlation["element_logs_missing"] = len(logs.missing)
            correlation["element_logs_without_commands"] = len(logs.without)
            correlation["element_logs_unended"] = len(logs.unended)
            correlation["element_logs_no_sandbox"] = len(logs.no_sandbox)
            correlation["elements_in_plane1"] = len(spans)
    # UX-1320: a junctioned sandbox's recorded project names its full Plane 1 name.
    resolved, junction_names = resolve_junction_names(rows, element_projects, (correlation or {}).get("resolved"))

    elements = frozenset({span["element"] for span in spans} | set(element_projects or ()))
    shared = _reused_shim_pids(rows, spans, logs, element_projects)
    resolved = _without_the_shared(resolved, shared)
    tags = Counter(element.rsplit(":", 1)[-1] for element in elements)
    sole = {element for element in elements if tags[element] == 1}  # a tag a junction's element shares is neither's
    by_tag = functools.partial(_tag_is_a_name, elements=elements, sole=sole) if elements else lambda _row: True
    resolved, reused = _name_the_split(rows, windows, resolved, by_tag)
    reused_pids = set(shared) | set(windows)
    nameless = _nameless_sandboxes(rows, resolved, elements, sole, reused_pids)
    resolved = {**(resolved or {}), **unsaid} if (unsaid := _not_a_name(nameless, elements, rows)) else resolved

    named_sandboxes.update(resolved or {})

    # UX-297: fold the records into the aggregates and drop each one as
    # it is folded, rather than holding the whole list through ten
    # functions that each walked it again - and through the `by_key`
    # and `by_signature` maps those functions built beside it.
    # `UX-56`'s relabelling happens on the way in for the same reason:
    # there is no list left to rewrite afterwards.
    # UX-1358: the sampled CPU windows, keyed by the same correction, before the fold drops the records.
    samples = _own_samples(read_element_cpu_samples(cpu_samples_path or ""), windows)
    cpu_windows = element_cpu_windows(samples, resolved)
    with progress.part("fold"):
        # UX-1439: each sandbox shard folds its own records, in a worker when it has one; the parent merges.
        fold = Plane2Fold.merge(records.fold(resolved), cpu_windows)
        del records
        ids = Counter(str(row.get("invocation_id")) for row in rows)
        named_pids = {
            pid: el for pid, el in (resolved or {}).items() if el != "unknown" or (ids[pid] == 1 and pid not in reused)
        }
        fold.recc.attach(rows, recc_cost.read_sidecar(invocation_log_path), named_pids, reused, elements)  # UX-1808
        if correlation is not None:
            correlation["relabelled_processes"] = fold.relabelled
        report = fold.report(correlation=correlation, fork_only_exits=fork_only_exits, unmatched_ends=unmatched_ends)
        element_coverage = fold.opens_coverage.finish()
        observed = fold.observed_binaries()
        del fold  # UX-3782: gone before the opens arrive
    if spine_policy:
        report["spine_policy"] = spine_policy
    _say_none_met(report, rows)
    report["junction_names"] = junction_names

    # UX-46: only attempted when a project directory is available, since
    # it needs `bst artifact list-contents` and the project's own
    # declared dependency edges.
    with progress.part("opens wait"):
        reader = pool.result(opens_job) if pool else None
        if reader is None:
            with _open_maybe_gzipped(raw_log_path) as handle:
                reader = read_opens(handle, windows)
        unreadable["opens_blocks" if reader.opens_said else "trace_lines"] += reader.cut_blocks
        # UX-2803: a build that was all cached ran no sandbox, so none lost its row
        ran = report.get("process_count") or reader.cut_blocks or reader._keys
        if unreadable["invocation_rows"] or (ran and invocation_log_path and not os.path.exists(invocation_log_path)):
            reader.unnamed_cuts += 1  # UX-2632: a sandbox with no row keeps its opens under the wrong element's name
        # UX-3001: a refused line of a sandbox with no row may be any element's
        with_row = {str(row.get("invocation_id")).partition(".")[0] for row in rows}
        reader.unnamed_cuts += trace_short + len(reader.refused - with_row)
        left = reader.sandboxes
        lost = (
            _nameless_sandboxes(_rows_of_the_rowless(rows, left), resolved, elements, sole, reused_pids)
            if rows or os.path.exists(invocation_log_path or "")
            else []
        )
        opens_by_element = reader.finish(resolved)
    if any(unreadable.values()):
        report["unreadable"] = unreadable
    # UX-107: the elements this analysis must speak about are not only the
    # ones with opens. An element built entirely by static processes has
    # none at all, and dropping it here is what made the analysis silent
    # in exactly the case it most needs to say "unmeasured" - the
    # difference between "no unused dependencies" and "nobody could look".
    #
    # Only elements the hook provably never entered are added, never
    # every element with coverage data: a capture taken without
    # open-tracking has no opens *and* full hook coverage, and pulling
    # those in would report nine fully-traced elements as "may be built
    # entirely by statically-linked processes" - a wrong reason where
    # there had been no claim at all. Measured on `examples/06`.
    unmeasured = {
        element for element, entry in element_coverage.items() if element != "unknown" and not entry["opens_covered"]
    }
    analysed = sorted(set(opens_by_element) | unmeasured)
    with progress.part("declared-vs-used"):
        if project_dir and analysed and (opens_by_element or unmeasured):
            declared = read_declared_build_deps(project_dir, analysed)
            # UX-1320: a junctioned element's file is not under this project's element path.
            build_deps = getattr(element_projects, "build_deps", {})
            declared.update({e: build_deps[e] for e in analysed if e not in declared and e in build_deps})
            needed = {dep for deps in declared.values() for dep in deps}
            contents = read_artifact_contents(project_dir, sorted(needed))
            known = elements if spans else elements | set(opens_by_element)
            owners = functools.partial(_owners_of, spans=spans, logs=logs, elements=known)
            names = resolved or {}
            unnamed = {str(row.get("invocation_id")) for row in nameless}
            silent = [
                (row, None if key in unnamed else names.get(key) or row.get("dir_tag"))
                for row in rows
                if (key := str(row.get("invocation_id"))) not in left
            ]
            _doubt_the_opens(opens_by_element, nameless + lost, owners, reused_pids, element_coverage)
            _doubt_the_silent(opens_by_element, silent, owners)
            _doubt_the_unseen(
                opens_by_element, (report.get("cpu_time") or {}).get("per_element") or {}, element_coverage
            )
            report["declared_vs_used"] = compute_declared_vs_used(
                opens_by_element,
                declared,
                contents,
                element_kinds=read_element_kinds(project_dir),
                # UX-107: computed over the hook-covered processes, and told
                # to say so - the alternative is a finding that reads "no
                # unused dependencies" when it means "nobody could look".
                opens_coverage=element_coverage,
            )
            built = {span["element"] for span in spans} - (logs.no_sandbox if logs else set())
            left_out = _left_out_for_a_nameless(built - set(analysed), nameless, reused_pids)
            report["declared_vs_used"]["uncovered_elements"] += left_out

    # UX-105: what the hook *could not* have seen, measured from the
    # staged roots rather than left to a footnote that fires identically
    # whether it missed nothing or everything.
    if project_dir:
        elements = discover_element_names(project_dir)
        if elements:
            report["static_census"] = census_project(project_dir, elements)
            # `UX-385`: the other half of `UX-105`'s blind spot. The
            # census bounds what the hook *could* miss from the project
            # on disk; this names what an element's own commands said it
            # would run and no record for that element shows - which is
            # the only thing a capture with the spine off can say about
            # a statically linked process.
            report["commands_not_observed"] = detect_named_but_unobserved(
                project_dir, elements, observed, _all_reused(plane1_log_path, element_logs_dir)
            )
    elif opens_by_element:
        report["declared_vs_used"] = {
            "available": False,
            "note": "opened-path data was captured, but the declared-vs-used "
            "analysis needs the BuildStream project directory to read "
            "each dependency's artifact contents - pass --project-dir.",
        }
    attach_element_cpu_series(report, samples, resolved)
    sandbox_daemons.attach(report, cpu_samples_path, rows, resolved)
    report["opens_captured"] = {
        element: {
            "paths": len(entry["paths"]),
            "dropped": entry["dropped"],
            "processes": entry["processes"],
            # UX-57: how many times a process filled its window and
            # flushed rather than dropping. Zero on any build small
            # enough never to fill one, which is most of them.
            "windows": entry["windows"],
            # UX-1611: blocks short of their paths; absent when none was.
            **({"cut": entry["cut"]} if entry["cut"] else {}),
            # UX-865, UX-3291: relative opens joined against a cwd or a
            # directory fd's name, and those whose fd had no name.
            "relative": entry["relative"],
            "dirfd": entry["dirfd"],
        }
        for element, entry in sorted(opens_by_element.items())
    }
    return report


def _format_runq(cpu_time: dict) -> list[str]:
    """UX-2283: the run's wait for a CPU, or one line saying nobody measured it - never 0."""
    waited = cpu_time.get("runq_measured_processes") or 0
    if not waited:
        return [f"Wait for a CPU: unmeasured - {cpu_time.get('runq_note') or _RUNQ_UNMEASURED}"]
    return [
        f"Wait for a CPU: {cpu_time['total_runq_us'] / 1e6:.2f}s beside {cpu_time['total_runq_cpu_us'] / 1e6:.2f}s "
        f"CPU of the same {waited} of {waited + cpu_time['runq_unmeasured_processes']} processes",
        f"  ({cpu_time['runq_note']})",
    ]


def _format_element_runq(entry: dict, cpu_time: dict) -> list[str]:
    """One element's wait; nothing when no element's was measured, which `_format_runq` says once."""
    waited = entry.get("runq_measured")
    if not waited:
        return [f"  {'':30s} wait for a CPU unmeasured"] if cpu_time.get("runq_measured_processes") else []
    return [
        f"  {'':30s} {entry['runq_us'] / 1e6:7.2f}s waiting for a CPU beside {entry['runq_cpu_us'] / 1e6:.2f}s "
        f"CPU, {waited} of {waited + entry['runq_unmeasured']} processes"
    ]


#: UX-4320: the missed share from which the text report says it: four real builds missed 1.5% to 2.1%.
MISSED_CPU_SAID = 0.10


def _format_cpu_time(cpu_time: dict) -> list[str]:
    """Render UX-45's per-element CPU block, or say plainly that no CPU
    time was captured. Never renders a zero as if it were a measurement."""
    if not cpu_time:
        return []
    if not cpu_time.get("available"):
        return [f"CPU time: unavailable - {cpu_time.get('note', '')}", sandbox_daemons.text_line(cpu_time)]

    measured = cpu_time["measured_processes"]
    unmeasured = cpu_time["unmeasured_processes"]
    # UX-108: name the mechanism only when it is the one that measured.
    spine_sourced = cpu_time.get("spine_sourced_processes") or 0
    source = "getrusage" if not spine_sourced else (f"getrusage, {spine_sourced} from /proc at the ptrace exit-stop")
    lines = [
        f"Real CPU time ({source}): {cpu_time['total_cpu_us'] / 1e6:.2f}s across "
        f"{measured} of {measured + unmeasured} traced processes"
        + (f" ({unmeasured} exited abnormally and are unmeasured)" if unmeasured else ""),
    ]
    for element, entry in cpu_time["per_element"].items():
        if not entry["measured"]:
            lines.append(f"  {element:30s} unmeasured ({entry['unmeasured']} processes)")
            continue
        detail = f"  {element:30s} {entry['cpu_us'] / 1e6:7.2f}s CPU"
        if entry["wall_span_s"]:
            detail += f" over {entry['wall_span_s']:6.2f}s wall"
        if entry["cpu_per_wall_second"] is not None:
            # The micro-optimization question: is this element CPU-bound
            # or waiting? Above ~1.0 means it really used more than one
            # core; well below means it spent its time blocked.
            detail += f" = {entry['cpu_per_wall_second']:5.2f} cores busy"
        if entry["coverage"] < 1.0:
            detail += f"  [{entry['coverage'] * 100:.0f}% of processes measured]"
        lines.append(detail)
        if (forked := entry.get("forks_cpu_us") or 0) >= MISSED_CPU_SAID * entry["cpu_us"] > 0:
            lines.append(
                f"  {'':30s} {forked / 1e6:7.2f}s of it ({forked / entry['cpu_us']:.0%}) in forks that ran no program of their "
                "own, as a shell's `$( )` does"
            )
        missed, whole = entry.get("missed_cpu_us") or 0, entry.get("kernel_cpu_us") or 0
        if missed >= MISSED_CPU_SAID * whole > 0:
            lines.append(
                f"  {'':30s} {missed / 1e6:7.2f}s more by the kernel's count ({missed / whole:.0%} of the whole): spent "
                "where the hook writes no figure, as in a static program"
            )
        lines.extend(_format_element_runq(entry, cpu_time))
    lines.append(f"  ({cpu_time['note']})")
    lines.extend(_format_runq(cpu_time))
    lines.append(sandbox_daemons.text_line(cpu_time))
    return lines


def _format_configure_phase(configure: dict) -> list[str]:
    """UX-102: the configure tax, with the elements that pay it."""
    if not configure.get("available") or not configure.get("total_cpu_us"):
        return []
    share = configure["configure_share"] or 0.0
    lines = [
        "",
        f"Configure tax (Plane 2): {configure['configure_cpu_us'] / 1e6:.1f} of "
        f"{configure['total_cpu_us'] / 1e6:.1f} measured CPU seconds ({share * 100:.1f}%) "
        f"went to configuring rather than building",
    ]
    payers = [(element, entry) for element, entry in configure["per_element"].items() if entry["configure_cpu_us"]][
        :_CONFIGURE_PAYERS_SHOWN
    ]
    if not payers:
        lines.append("  No traced process descended from a configure entry point.")
    for element, entry in payers:
        lines.append(
            f"  {element:<32s} {entry['configure_cpu_us'] / 1e6:7.2f} CPU s "
            f"({(entry['configure_share'] or 0) * 100:3.0f}% of its measured CPU, "
            f"{entry['configure_processes']} process(es))"
        )
    remaining = sum(1 for entry in configure["per_element"].values() if entry["configure_cpu_us"]) - len(payers)
    if remaining > 0:
        lines.append(f"  (+{remaining} more element(s), see --format json)")
    lines.append(f"  ({configure['note']})")
    return lines


_CONFIGURE_PAYERS_SHOWN = 8


def _format_binary_cost(binary_cost: dict, elements: list[str]) -> list[str]:
    """UX-69's per-element block, for the elements worth reading about.

    Ranked by CPU time with the count shown beside it, because the two
    answer different questions and the report used to publish only the
    one that hides the answer.
    """
    if not binary_cost:
        return []
    lines = ["Where the time went inside each element (by CPU time, not count):"]
    for element in elements:
        entry = binary_cost.get(element)
        if not entry:
            continue
        if not entry.get("available"):
            lines.append(f"  {element}: {entry.get('note', 'unavailable')}")
            continue
        lines.append(f"  {element}")
        for b in entry["by_cpu"]:
            lines.append(
                f"    {b['binary']:<14s} {b['cpu_us'] / 1e6:9.1f} CPU s "
                f"({b['cpu_share']:5.1%})  {b['count']:6d} process(es), "
                f"{b['wall_s']:.1f}s wall"
            )
        for serial in entry.get("single_process_costs") or []:
            lines.append(
                f"    NOTE: {serial['binary']} is a SINGLE process holding "
                f"{serial['wall_s']:.1f}s of wall time - a serialization point "
                f"that more parallelism cannot help"
            )
    lines.append("")
    return lines


def _format_peak_memory(peak_memory: dict) -> list[str]:
    """UX-63's per-element block. States that the figure is a per-process
    peak and not a total, because a bare "Peak memory" heading beside a
    per-element list reads as exactly the concurrent total it is not."""
    if not peak_memory:
        return []
    if not peak_memory.get("available"):
        return ["Peak memory: unavailable - " + peak_memory.get("note", ""), ""]
    lines = ["Peak Memory (largest single process per element):"]
    for element, entry in peak_memory["per_element"].items():
        peak_kb = entry["peak_rss_kb"]
        if peak_kb is None:
            lines.append(f"  {element:40s} not measured")
            continue
        coverage = ""
        if entry["unmeasured"]:
            coverage = f"  ({entry['measured']} of {entry['measured'] + entry['unmeasured']} processes measured)"
        lines.append(f"  {element:40s} {peak_kb / 1024:8.1f} MB{coverage}")
    lines.append("  NOTE: a per-process peak, not a concurrent total - these are maxima and must not be summed.")
    lines.append("")
    return lines


def _format_resource_pressure(pressure: dict) -> list[str]:
    """`UX-379`'s per-element block, beside `peak_memory` because it is
    the rest of the same `getrusage` call.

    Sums, and says so: unlike the peak above these are events, and a
    reader who has just been told not to sum one column must be told
    that this one may be."""
    if not pressure:
        return []
    if not pressure.get("available"):
        return ["I/O and contention: unavailable - " + pressure.get("note", ""), ""]
    lines = [
        "I/O, Faults and Contention (summed per element):",
        f"  {'element':40s} {'read':>10s} {'written':>10s} {'majflt':>8s} {'preempted':>10s}",
    ]
    for element, entry in pressure["per_element"].items():
        coverage = ""
        if entry["unmeasured"]:
            coverage = f"  ({entry['measured']} of {entry['measured'] + entry['unmeasured']} measured)"
        lines.append(
            f"  {element:40s} {_human_bytes(entry['read_bytes']):>10s} "
            f"{_human_bytes(entry['written_bytes']):>10s} "
            f"{entry['major_faults']:>8d} "
            f"{entry['involuntary_switches']:>10d}{coverage}"
        )
    lines.append(
        "  NOTE: read/written are block-layer I/O - what reached the "
        "device - so a cache-served read is genuinely 0. `preempted` "
        "is involuntary context switches, which rise with "
        "oversubscription rather than with work."
    )
    lines.append("")
    return lines


def _human_bytes(value: int) -> str:
    """Bytes at the width this block's column has. Local to the text
    renderer: `bga.units` is the payload's boundary and this is not the
    payload."""
    size = float(value)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def _format_process_outcomes(outcomes: dict) -> list[str]:
    """`UX-378`'s block. Silent on a clean, fully-covered capture and
    loud on a killed one - a heading that always fires teaches a reader
    to skip it, and this is the line they must not skip."""
    if not outcomes:
        return []
    if not outcomes.get("available"):
        return ["How processes ended: unavailable - " + outcomes.get("note", ""), ""]
    killed = outcomes.get("killed", 0)
    nonzero = outcomes.get("exited_nonzero", 0)
    if not killed and not nonzero:
        return [
            f"How processes ended: {outcomes['exited_zero']} exited 0, "
            f"none killed, {outcomes['unknown']} not covered by a spine "
            f"record.",
            "",
        ]
    lines = ["How Processes Ended:"]
    lines.append(f"  exited 0        {outcomes['exited_zero']:>6d}")
    if nonzero:
        lines.append(f"  exited non-zero {nonzero:>6d}")
    for signal, count in (outcomes.get("killed_by_signal") or {}).items():
        lines.append(f"  killed signal:{signal:<3s} {count:>5d}")
    lines.append(f"  not covered     {outcomes['unknown']:>6d}")
    for element, entry in (outcomes.get("per_element") or {}).items():
        detail = ", ".join(f"{k} x{v}" for k, v in entry["statuses"].items())
        lines.append(f"    {element:38s} {detail}")
    if (outcomes.get("killed_by_signal") or {}).get("9"):  # UX-3083: bga stops a build with others
        lines.append(
            "  NOTE: a process the kernel killed with signal:9, with "
            "no cancellation around it, is the shape an OOM kill "
            "leaves. The host memory series beside this run "
            "(host-samples.jsonl) says whether memory was the "
            "reason."
        )
    lines.append("")
    return lines


def _format_census_text(census: dict) -> str:
    """UX-105's standalone view: which elements have a static executable
    in their sandbox, and where it came from."""
    at_risk = census.get("elements_at_risk") or []
    names = census.get("static_executables") or []
    lines = [
        "=" * 60,
        "Static Executable Census (Plane 2 blind spot)",
        "=" * 60,
        f"{len(names)} static executable(s) staged, reaching {len(at_risk)} "
        f"element(s) of {len(census.get('per_element') or {})}",
    ]
    if not names:
        lines.append(
            "  Nothing this project stages is statically linked, so LD_PRELOAD has nothing to miss among them."
        )
    for name in names[:_CENSUS_BINARIES_SHOWN]:
        lines.append(f"    {name}")
    if len(names) > _CENSUS_BINARIES_SHOWN:
        lines.append(f"    (+{len(names) - _CENSUS_BINARIES_SHOWN} more)")
    for element in at_risk[:_CENSUS_ELEMENTS_SHOWN]:
        entry = census["per_element"][element]
        sources = entry.get("staged_by_dependencies") or {}
        origin = f" via {', '.join(sorted(sources)[:2])}" if sources else " from its own sources"
        lines.append(f"  {element}: {entry['static_count']} static{origin}")
    if len(at_risk) > _CENSUS_ELEMENTS_SHOWN:
        lines.append(f"  (+{len(at_risk) - _CENSUS_ELEMENTS_SHOWN} more element(s))")
    lines.append("")
    lines.append(f"({census['note']})")
    lines.append("=" * 60)
    return "\n".join(lines)


_CENSUS_BINARIES_SHOWN = 8
_CENSUS_ELEMENTS_SHOWN = 8


def _format_stream_coverage(report: dict) -> list[str]:
    """UX-107: coverage, counted. Silent on a capture with one stream and
    nothing to say about the other - which is every capture taken before
    the spine existed, and which must read exactly as it always did."""
    coverage = report.get("stream_coverage") or {}
    counts = coverage.get("by_coverage") or {}
    if not counts or set(counts) == {COVERAGE_HOOK_ONLY}:
        return []
    lines = [""]
    parts = ", ".join(f"{count} {name}" for name, count in counts.items())
    lines.append(f"Process coverage: {coverage['processes']} process(es) - {parts}")
    if counts.get(COVERAGE_SPINE_ONLY):
        lines.append(
            f"  {counts[COVERAGE_SPINE_ONLY]} were seen only by the ptrace spine - "
            f"statically-linked, or started without LD_PRELOAD as bazel starts its actions - "
            f"so fully measured except for opened paths, which "
            f"need the in-process hook. Opens coverage: "
            f"{coverage['opens_coverage'] * 100:.0f}% of processes."
        )
    reconciled = coverage.get("cpu_reconciled_processes") or 0
    if reconciled:
        disagreements = coverage.get("cpu_disagreement_count") or 0
        if disagreements:
            worst = coverage["cpu_disagreements"][0]
            lines.append(
                f"  CPU measured twice for {reconciled} process(es), and "
                f"{disagreements} disagree by more than a clock tick - worst "
                f"{worst['delta_us'] / 1e6:.2f}s on {worst['element']} "
                f"(`{worst['cmd'][:60]}`). Reported, not averaged."
            )
        else:
            lines.append(
                f"  CPU measured twice for {reconciled} process(es) - `getrusage` at "
                f"exit against `/proc/<pid>/stat` at the exit-stop - and every pair "
                f"agrees to within a clock tick."
            )
        aggregate = coverage.get("cpu_aggregate")
        if aggregate and abs(aggregate["delta_pct"]) >= 1.0:
            lines.append(
                f"  Over those {aggregate['processes']} process(es) the two "
                f"mechanisms still total "
                f"{aggregate['spine_cpu_us'] / 1e6:.2f}s (spine) against "
                f"{aggregate['hook_cpu_us'] / 1e6:.2f}s (hook), "
                f"{aggregate['delta_pct']:+.1f}% - a systematic offset no "
                f"per-process tolerance can see, and a resolution difference "
                f"rather than a disagreement: /proc reports whole 10ms ticks and "
                f"truncates, so every process shorter than a tick reads as zero. "
                f"The hook's microsecond figure is the one used."
            )
    policy = report.get("spine_policy")
    if policy and policy["spine_traced"] < policy["sandboxes"]:
        lines.append(
            f"  The ptrace spine ran for {policy['spine_traced']} of "
            f"{policy['sandboxes']} sandbox(es) - the ones the pre-build census "
            f"says the LD_PRELOAD hook is blind for, those whose command runs bazel, "
            f"plus any it could not assess. "
            f"The rest ran hook-only, at hook-only cost."
        )
    collapsed = coverage.get("exec_chains_collapsed") or 0
    fork_only = coverage.get("fork_only_exits") or 0
    unmatched = coverage.get("unmatched_ends") or 0
    if collapsed or fork_only or unmatched:
        parts = []
        if collapsed:
            parts.append(
                f"{collapsed} pid(s) ran more than one image and are reported as one "
                f"process each, named for the last - CPU and peak RSS are per-pid and "
                f"cumulative across execs, so they describe the process rather than "
                f"any one of its images"
            )
        if fork_only:
            parts.append(
                f"{fork_only} exit(s) the spine recorded for pids that never exec'd "
                f"(fork-without-exec children, wearing their parent's command line) "
                f"and are not listed as processes"
            )
        if unmatched:
            # UX-133: said separately, because only the spine can see a
            # fork-only exit. A hook END with no START is a truncated log
            # or a lost START, and calling it a fork-only child asserts
            # something the record cannot support.
            parts.append(
                f"{unmatched} exit(s) have no matching start in the same stream - "
                f"a truncated log or a start lost to a full buffer, not a "
                f"fork-without-exec child"
            )
        lines.append("  " + "; ".join(parts) + ".")
    spine_cpu = coverage.get("cpu_from_spine_only") or 0
    if spine_cpu:
        lines.append(
            f"  {spine_cpu} process(es) carry only the spine's tick-truncated "
            f"CPU time - statically linked, or gone before the hook's destructor "
            f"could run - so their share of the CPU total is a lower bound, and a "
            f"short-lived one among them reads as zero."
        )
    return lines


def _format_static_census(report: dict) -> list[str]:
    """UX-105: the blind spot, named where it is measured and silent
    where it is not there.

    The generic footnote fired on every report, which made it furniture:
    identical on a capture that missed nothing and one whose entire
    process list is empty because every command was static busybox. With
    a census in hand there are three different things to say, and only
    one of them is the old sentence.
    """
    census = report.get("static_census")
    coverage = report.get("stream_coverage") or {}
    counts = coverage.get("by_coverage") or {}
    # UX-107: whether a mechanism that sees a process regardless of its
    # linkage was running at all. The old footnote's central claim -
    # "this tool cannot detect its own absence" - stops being true the
    # moment it was.
    spine_ran = bool(counts.get(COVERAGE_BOTH, 0) or counts.get(COVERAGE_SPINE_ONLY, 0))
    spine_seen = counts.get(COVERAGE_SPINE_ONLY, 0)
    # UX-3063: the Bazel block names what LD_PRELOAD did miss, so no line here may say that nothing was.
    bazel_hid = any(client["hook_only"] for client in (report.get("bazel") or {}).values())
    if census is None:
        if not spine_ran:
            # No project directory and one mechanism, so nothing was
            # measured. The old footnote is exactly right here and stays
            # word for word.
            return ["", f"NOTE: {report['static_binary_disclaimer']}"]
        if bazel_hid:
            return []
        return [
            "",
            f"NOTE: the ptrace spine recorded every process regardless of its "
            f"linkage, so the LD_PRELOAD blind spot does not apply to this process "
            f"list: {spine_seen} of {coverage['processes']} process(es) were seen "
            f"by the spine alone. What remains partial is opened paths, which need "
            f"the in-process hook - "
            f"{coverage['opens_coverage'] * 100:.0f}% of processes.",
        ]
    at_risk = census.get("elements_at_risk") or []
    if not at_risk:
        if bazel_hid:
            return []
        if spine_ran:
            # UX-108: the census's own stated blind spot - binaries it
            # cannot see because they arrive from a cache or are produced
            # by the build - is exactly what the spine *can* see. With
            # both, this stops being a caveat and becomes a result.
            # Measured on freedesktop-sdk: 0 of 127,632.
            return [
                "",
                f"NOTE: no statically-linked executable is staged by this project's "
                f"own sources, and the ptrace spine - which records a process "
                f"whatever its linkage - found none among the "
                f"{coverage['processes']} process(es) this build actually ran "
                f"either. The census's own blind spot (binaries from a remote "
                f"artifact cache, or produced by the build) is measured here "
                f"rather than left as a caveat.",
            ]
        return [
            "",
            "NOTE: no statically-linked executable is staged by this project's own "
            "sources, so LD_PRELOAD had nothing to miss among them. Binaries "
            "arriving from a remote artifact cache or produced by the build are "
            "outside what this census can see.",
        ]
    names = census.get("static_executables") or []
    shown = ", ".join(os.path.basename(name) for name in names[:4])
    more = f" (+{len(names) - 4} more)" if len(names) > 4 else ""
    # UX-107: the census bounds what the hook can miss; the spine
    # measures what was actually seen. With both in hand the footnote
    # stops being a warning and becomes a statement about this capture.
    if spine_ran and not spine_seen:
        # The bound held and nothing hit it: the binaries are staged but
        # no process was exec'd from one. That is the census's own stated
        # limit - staged is not exec'd - closed by measurement rather
        # than left as a standing warning.
        return [
            "",
            f"NOTE: {len(names)} static executable(s) are staged ({shown}{more}), "
            f"and the ptrace spine - which sees a process whatever its linkage - "
            f"recorded none exec'd from them across "
            f"{coverage['processes']} process(es). The census bounds the risk; this "
            f"run did not hit it.",
        ]
    if spine_seen:
        return [
            "",
            f"NOTE: {len(names)} static executable(s) are staged ({shown}{more}) and "
            f"the ptrace spine recorded {spine_seen} process(es) the LD_PRELOAD hook "
            f"could not have seen. The blind spot the census bounds is measured here, "
            f"not merely disclaimed.",
        ]
    return [
        "",
        f"NOTE: {len(names)} static executable(s) staged for {len(at_risk)} "
        f"element(s) - {shown}{more}. Processes exec'd from these produce no trace "
        f"record at all: LD_PRELOAD only reaches a binary that invokes the dynamic "
        f"linker. Affected: {', '.join(at_risk[:4])}"
        + (f" (+{len(at_risk) - 4} more)" if len(at_risk) > 4 else "")
        + ". This bounds what the trace can be missing; it does not measure what it "
        "did miss. "
        # UX-108: the budget decided the default, and a default-off
        # mechanism that nothing points at is one nobody finds. Said
        # here, where the reader is already looking at the gap, and with
        # the price attached so it is a choice rather than an
        # advertisement.
        "Re-run with `bga capture run --trace-spine` to record them anyway: a "
        "ptrace process-event tracer sees a process whatever its linkage, at a "
        "measured +2.7% wall on a compile-bound build and +13.5% on a "
        "process-dense one, which is why it is not the default.",
    ]


def _format_declared_vs_used(analysis: dict) -> list[str]:
    """Render UX-46's declared-vs-used block as *candidates with
    evidence*, never as a verdict - a confident false "unused" is the
    dangerous failure here, since acting on it deletes a real edge."""
    if not analysis:
        return []
    if not analysis.get("available"):
        return [f"Declared-vs-used: not available - {analysis.get('note', '')}"]

    unused = analysis.get("unused_candidates") or []
    used = analysis.get("used") or []
    lines = [
        f"Declared build dependencies never read: {len(unused)} candidate(s) "
        f"across {len({u['element'] for u in unused})} element(s); "
        f"{len(used)} dependency edge(s) confirmed used"
    ]
    if interface := [entry for entry in used if entry.get("interface_only")]:
        lines.append(
            f"  {len(interface)} of them read nothing but headers and .pc files (`interface_only` in the JSON report): "
            f"such a consumer could depend on an interface element instead"
        )
    by_element: dict[str, list[dict]] = {}
    for entry in unused:
        by_element.setdefault(entry["element"], []).append(entry)
    for element, entries in sorted(by_element.items()):
        names = ", ".join(e["dependency"] for e in entries)
        staged = sum(e["staged_files"] for e in entries)
        lines.append(f"  {element:26s} never read: {names}  ({staged} staged file(s))")
    for entry in analysis.get("uncovered_elements") or []:
        lines.append(f"  {entry['element']:26s} UNCOVERED - {entry['reason']}")
    for entry in analysis.get("skipped") or []:
        lines.append(f"  {entry['element']:26s} skipped {entry['dependency']} - {entry['reason']}")
    # UX-75: `UX-68` filtered these out of the candidate list and gave
    # them their own key, and until now nothing rendered that key at all
    # - so the filtered population was visible only to someone reading
    # the raw JSON, which is indistinguishable from it not existing.
    aggregating = analysis.get("aggregating_dependencies") or []
    if aggregating:
        lines.append(
            f"  {len(aggregating)} further pair(s) set aside as aggregating - the "
            f"dependency stages almost nothing of its own (a `stack` stages one "
            f"marker file), so 'nobody opened it' is not evidence about it; see "
            f"`declared_vs_used.aggregating_dependencies` in the JSON report"
        )
    # UX-107: what share of the processes this verdict is computed over.
    # Silent when the spine was off, since then there is no measurement
    # to report and the report must read as it always did.
    share = analysis.get("opens_coverage")
    if share:
        lines.append(
            f"  Computed over the hook-covered processes: "
            f"{share['hook_covered_processes']} of {share['processes']} "
            f"({share['hook_covered_processes'] / share['processes'] * 100:.0f}%), "
            f"and {share['elements_fully_covered']} of "
            f"{share['elements_considered']} element(s) had every process covered. "
            f"The rest are listed UNCOVERED above rather than as having no unused "
            f"dependencies."
        )
    lines.append(f"  ({analysis['note']})")
    return lines


def _format_sandbox_attribution(correlation: dict) -> list[str]:
    """UX-1399: how many sandboxes each mechanism resolved; a count a saved report did not record is omitted."""
    if "by_commands" not in correlation:
        return []
    total = len(correlation["resolved"]) + len(correlation["ambiguous"]) + len(correlation["unmatched"])
    log_counts = (
        ("element_logs_missing", "element build log(s) missing or unreadable"),
        ("element_logs_without_commands", "without a complete Running commands block"),
        ("element_logs_unended", "ending before their Build line"),
        ("element_logs_no_sandbox", "complete with no sandbox"),
    )
    notes = [f"{correlation[key]} {text}" for key, text in log_counts if key in correlation]
    if "ruled_out_by_logs" in correlation:
        notes.append(f"{correlation['ruled_out_by_logs']} sandboxes ruled out of timing by their element logs")
    return [
        f"Sandboxes attributed: {len(correlation['resolved'])} of {total} - {correlation['by_commands']} by their "
        f"commands, {correlation['by_commands_and_timing']} by commands then timing, {correlation['by_timing']} by "
        f"timing alone; {len(correlation['ambiguous'])} ambiguous, {len(correlation['unmatched'])} unmatched"
        + (f"; {', '.join(notes)}" if notes else "")
    ]


def _format_text(report: dict) -> str:
    # Every other report this tool prints opens with a banner naming
    # what it is; this one opened straight into a process count, so a
    # Plane 2 report pasted anywhere was unidentifiable as one. No run id
    # is claimed: that hash is Plane 1's, computed from the declared
    # graph, and a native report has no access to it - `bga correlate`
    # is where the two identities meet.
    lines = [
        "=" * 60,
        "Native Build Trace (Plane 2)",
        "=" * 60,
    ]
    lines += [
        f"Processes traced: {report['process_count']} "
        f"({report['matched_count']} matched, {report['open_count']} no observed exit)",
        # UX-32: this counts every traced process, including `make`/`sh`
        # wrappers that spend their lives waiting on children, so it
        # routinely exceeds the host's real core count and must not be
        # read as host load. The per-element block below is the
        # interpretable number.
        f"Max observed concurrency (all traced processes, incl. idle wrappers): "
        f"{report['max_concurrency']} live processes (matched only - see "
        # The task citation belongs at the end, where every other note
        # in this tool puts it - mid-sentence it interrupts the one line
        # a reader has to understand before any number below means
        # anything.
        f"open_records_note). A count of processes alive at once, NOT of "
        f"cores in use - most are blocked wrappers (sh, make, the gcc "
        f"driver), so a figure above the host's core count is expected and "
        f"is not oversubscription evidence on its own.",
    ]
    if report.get("open_records_note"):
        lines.append(f"  ({report['open_records_note']})")
    lines.extend(shortfall(report))
    if report["wall_span_s"] is not None:
        lines.append(f"Wall span: {report['wall_span_s']:.3f}s")
    lines.append("By binary:")
    for name, count in report["by_binary"].items():
        lines.append(f"  {name:20s} {count}")
    by_element = report.get("by_element", {})
    if len(by_element) > 1 or (len(by_element) == 1 and "unknown" not in by_element):
        lines.append("By element:")
        for name, count in by_element.items():
            lines.append(f"  {name:30s} {count}")
    # UX-56: said immediately after the split it invalidates, and before
    # every section derived from it.
    attribution = report.get("element_attribution") or {}
    if attribution.get("note"):
        lines.append("")
        lines.append(f"ELEMENT ATTRIBUTION UNRELIABLE: {attribution['note']}")
    lines.extend(_format_sandbox_attribution(report.get("invocation_correlation") or {}))
    lines.extend(_format_cpu_time(report.get("cpu_time") or {}))
    lines.extend(_format_configure_phase(report.get("configure_phase") or {}))
    # UX-69: shown for the elements that actually carry time - the
    # heaviest by measured CPU, which is where a reader is heading.
    _bc = report.get("binary_cost") or {}
    _heaviest = sorted(
        (e for e, v in _bc.items() if v.get("available")),
        key=lambda e: -_bc[e]["measured_cpu_us"],
    )[:3]
    lines.extend(_format_binary_cost(_bc, _heaviest))
    # UX-75: a text-side cap must say what it capped. The JSON carries
    # every element; a block that silently shows three reads as a build
    # with three elements worth measuring.
    _available = [e for e, v in _bc.items() if v.get("available")]
    if len(_available) > len(_heaviest):
        lines.append(
            f"  (+{len(_available) - len(_heaviest)} further element(s) measured, "
            f"shown in the JSON report under `binary_cost`)"
        )
    lines.extend(_format_peak_memory(report.get("peak_memory") or {}))
    lines.extend(_format_resource_pressure(report.get("resource_pressure") or {}))
    lines.extend(_format_process_outcomes(report.get("process_outcomes") or {}))
    lines.extend(_format_declared_vs_used(report.get("declared_vs_used") or {}))
    # UX-32: per-element achieved parallelism.
    per_element = report.get("per_element_parallelism") or []
    if per_element:
        lines.append("")
        lines.append("Per-element native parallelism (real compiler/assembler/linker processes only):")
        lines.append(f"  {'element':<24} {'peak':>4} {'req':>4} {'achieved':>9} {'span':>8} {'work':>4}")
        for profile in per_element:
            requested = profile["requested_jobs"]
            achieved = profile["achieved_vs_requested"]
            requested_text = str(requested) if requested is not None else "?"
            achieved_text = f"{achieved * 100:6.0f}%" if achieved is not None else "     ?"
            findings = profile.get("findings") or []
            if "pinned_to_one_job" in findings:
                flag = "  <- pinned to -j1 while the rest of this build ran higher"
            elif "underachieved_requested_jobs" in findings:
                flag = "  <- asked for real parallelism and did not get it"
            else:
                flag = ""
            lines.append(
                f"  {profile['element']:<24} {profile['peak_work_concurrency']:>4} "
                f"{requested_text:>4} {achieved_text:>9} "
                f"{profile['work_span_s']:>7.2f}s {profile['work_process_count']:>4}{flag}"
            )
        unclassified = {}
        for profile in per_element:
            for name, count in profile["unclassified_binaries"].items():
                unclassified[name] = unclassified.get(name, 0) + count
        if unclassified:
            # No silent bucketing: a binary this tool doesn't recognize is
            # neither counted as work nor quietly dropped.
            lines.append(
                "  (unclassified binaries, counted as neither work nor orchestration: "
                + ", ".join(f"{n} x{c}" for n, c in sorted(unclassified.items(), key=lambda kv: -kv[1])[:6])
                + ")"
            )
    redundant = report.get("redundant_operations") or []
    _coverage = report.get("redundant_operations_coverage") or {}
    if redundant:
        lines.append("")
        # UX-37: rank and filter on the wall-clock-relevant figure. A
        # finding worth a millisecond is noise however it is measured,
        # and the previous unfiltered list ran 37 entries deep down to
        # `uname -r` at 0.001s.
        # `UX-375`: both of those now happen where the list is *built*,
        # so the terminal and the contract agree about what a finding
        # is. This reads the counts rather than re-deriving them - the
        # filter lived here alone, and the stored list carried every
        # finding while the terminal showed a shorter one.
        shown = [
            f for f in redundant if f.get("max_element_duration_s", f["total_duration_s"]) >= _REDUNDANCY_MIN_SECONDS
        ]
        below_floor = len(redundant) - len(shown)
        beyond_cap = _coverage.get("omitted_beyond_cap", 0)
        total = _coverage.get("total_findings", len(redundant))
        lines.append(
            f"Redundant cross-element operations ({total} found, {len(shown)} above {_REDUNDANCY_MIN_SECONDS:.2f}s):"
        )
        for finding in shown:
            worst = finding.get("worst_element")
            worst_s = finding.get("max_element_duration_s")
            wall_text = (
                f"up to {worst_s:.3f}s recoverable wall-clock (worst element: {worst})"
                if worst_s is not None
                else "wall-clock impact unknown"
            )
            # `UX-384` removed the `elements` list: with the row cap in
            # place it was the one term still O(elements), and nothing
            # read it but a `len()` here and one in `correlate`. The
            # count it published beside itself is what both wanted, and
            # an older report that carries the list and no count still
            # renders.
            spanned = finding.get("element_count")
            if not isinstance(spanned, int):
                spanned = len(finding.get("elements") or ())
            lines.append(
                f"  {finding['occurrence_count']}x across {spanned} elements "
                f"(worst: {worst}) - {wall_text}; "
                f"{finding['total_duration_s']:.3f}s total machine time"
            )
            lines.append(f"    {_elide_cmd(finding['example_cmd'])}")
        # No silent truncation (UX-26's own pattern), and `UX-375` gave
        # it a second reason: a finding can be missing from this list
        # for being below the display floor - in which case it *is* in
        # the JSON - or for falling outside the cap, in which case it is
        # not. Two different facts, so two different sentences.
        if below_floor:
            lines.append(
                f"  ({below_floor} further finding(s) below "
                f"{_REDUNDANCY_MIN_SECONDS:.2f}s recoverable wall-clock, "
                f"omitted here - see --json for all of them)"
            )
        if beyond_cap:
            lines.append(
                f"  ({beyond_cap} further finding(s) fall outside the "
                f"{_coverage.get('findings_cap')}-finding cap and are in no "
                f"output; the list is the most costly first, so these are the "
                f"cheapest of what was found)"
            )
        # UX-73: said under the list, because a reader scanning it
        # top-down will otherwise add the figures - and on the real
        # capture their sum (4129s) exceeds the build's own duration
        # (3614s), which is impossible.
        lines.append(
            "  (each figure is an upper bound for one signature on its own "
            "worst-affected element; they are maxima over concurrent elements "
            "and must not be summed)"
        )
    coverage = _coverage
    if coverage.get("excluded_unresolved_only") or coverage.get("excluded_element_command_blocks"):
        # UX-73: a shorter list reads as a cleaner build unless the
        # exclusions are stated. The unresolved-only count is also a
        # coverage signal in its own right: it rises when element
        # attribution gets worse.
        lines.append(
            f"  ({coverage.get('excluded_unresolved_only', 0)} candidate(s) excluded "
            f"as seen under the unresolved attribution bucket rather than 2+ real "
            f"elements, and {coverage.get('excluded_element_command_blocks', 0)} "
            f"process(es) excluded as each element's own top-level command block)"
        )
    lines.append("")
    lines.extend(_format_stream_coverage(report))
    lines.extend(bazel_clients.format_text(report.get("bazel") or {}))
    lines.extend(_format_static_census(report))
    # Closed the way every other report in this tool closes, so a reader
    # can tell a truncated paste from a complete one.
    lines.append("=" * 60)
    return "\n".join(lines)


def resolve_invocation_log_path(args) -> Optional[str]:
    """Where the per-sandbox invocation record goes (`UX-80`).

    The correlation that recovers real element names (`UX-56`/`UX-64`)
    needs two artifacts: the invocation record, and the Plane 1 wrapped
    log whose wall-clock timestamps the invocations are matched against.
    It used to run only when *both* flags were passed explicitly — and
    `--invocation-log` appeared **zero times** in `README.md`,
    `docs/guides/cli.md` and `docs/guides/real-project.md`, while the CI workflow
    that produced every number those documents quote did pass it.

    So the documented capture command could not produce the documented
    join on any project that overrides `build-root` — which includes
    `freedesktop-sdk`, the project the guide is written from. It was
    invisible on every example in this repository because they all use
    the default layout, where the path-convention fallback happens to be
    right.

    There is no scenario in which a user asks for the Plane 1 log and
    does *not* want the join, so `--wrapped-log` now implies the record;
    it goes to a temporary path unless one is named, because its value is
    the correlation rather than the file. `--no-invocation-log` restores
    the old behaviour for anyone who needs to reproduce it.
    """
    if getattr(args, "invocation_log", None):
        return args.invocation_log
    if getattr(args, "no_invocation_log", False) or not getattr(args, "wrapped_log", None):
        return None
    # `getattr`: this is reached from callers that build an args object by
    # hand, and a missing project directory is a reason to fall back to
    # the system temp directory, not to fail resolving a log path.
    return os.path.join(
        scratch_mkdtemp(getattr(args, "project_dir", None), "invocations-"),
        "invocations.jsonl",
    )


def _cpu_samples_path(args) -> str:
    """`UX-893`: where the per-element CPU sampler writes.

    A scratch path, **not** beside the raw log: `bga snapshot` points
    `--raw-log` into the snapshot directory, whose file list is a
    contract (`capture-layout/v1`), and these samples are an
    intermediate the report reduces and no reader opens.
    """
    if getattr(args, "cpu_samples", None):
        return args.cpu_samples  # UX-1681: kept where asked, so `report` can re-derive the CPU windows
    return os.path.join(
        scratch_mkdtemp(getattr(args, "project_dir", None) or "", "cpu-samples-"),
        "element-cpu-samples.jsonl",
    )


def _spine_policy(flag: str):
    """`--trace-spine`'s three values, as `run_traced_build` wants them.

    `False`/`True` rather than `"off"`/`"on"` so every existing caller
    and test that passes a bool keeps working unchanged - the flag grew a
    third value, which is not a reason to churn the two already there.
    """
    return {"off": False, "on": True, "auto": "auto"}[flag]


def _jobserver_block(report: dict) -> dict:
    """UX-851: the `run-context.json` fact this capture recorded, from
    this same report and `BGA_JOBSERVER_MODE` - `bga capture` sets the
    latter beside the `--jobserver N` it already resolves, so this needs
    no CLI parsing of its own to know which mode ran. `off` when the
    variable is absent, which is also the direct-tracer-invocation case
    (`python3 -m tools.bst_native_build_tracer run ...`, never through
    `bga capture`).

    `auth`/`project_max_jobs` read `report.get(...)` rather than a named
    argument: `jobserver_auth` (`UX-841`) and `project_max_jobs`
    (`UX-842`) are not both landed yet, and this reads whichever of them
    the report in hand actually carries, `None` otherwise. `seed`
    (`UX-858`): what the FIFO opened holding, beside the ceiling it can
    grow toward; `seed_bound` (`UX-1283`): what bounded it.
    `bst_patch`/`bst_patch_version` (`UX-2223`): present on a patched capture only, absent on a stock one.
    """
    return {
        "mode": os.environ.get("BGA_JOBSERVER_MODE") or "off",
        "ceiling": report.get("jobserver"),
        "seed": report.get("jobserver_seed"),
        "seed_bound": report.get("jobserver_seed_bound"),
        "auth": report.get("jobserver_auth"),
        "project_max_jobs": report.get("project_max_jobs"),
        **{key: report[key] for key in ("bst_patch", "bst_patch_version") if key in report},
    }


def read_capture_fingerprint(path: str) -> Optional[dict]:
    """The `UX-151` header line, if the record has one."""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if not line.strip():
                    continue
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if entry.get("record") == "fingerprint":
                    return entry
    except OSError:
        pass
    return None


def read_capture_diagnostics(path: str) -> list[dict]:
    """The shim's own records, or an empty list.

    The fingerprint line (`UX-151`) is not one of them: it describes the
    capture, not a sandbox, and counting it as an invocation would make
    "the shim ran 0 times" impossible to say.
    """
    records = []
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if line.strip():
                    try:
                        entry = json.loads(line)
                    except ValueError:
                        continue
                    if entry.get("record") == "fingerprint":
                        continue
                    records.append(entry)
    except OSError:
        pass
    return records


def _looks_mis_split(record: dict) -> bool:
    """Whether this invocation's parsed command looks like a command.

    Three shapes say it does not, and only the first was checked before
    `UX-151`: a leading flag, a leading bare number (a file descriptor, a
    size or an octal mode - the operand of a newer bwrap option the arity
    table does not know), and a `--` surviving inside the command, which
    means the split fell on the wrong side of bwrap's own separator.
    """
    command = record.get("command") or []
    if not command:
        return False
    first = command[0]
    if first.startswith("-"):
        return True
    if first.isdigit():
        return True
    return "--" in command[1:]


def format_untraced_build_warning(
    process_count: int, sandbox_tasks: Optional[int], report: Optional[dict] = None
) -> Optional[str]:
    """A Plane 2 capture that saw nothing while sandboxes ran, said loudly.

    `UX-405`: the shape this exists for traced **0 of 87** processes and
    exited 0, with an empty `plane2.log.gz` beside a green snapshot. The
    capture half-knew - it printed "ELEMENT ATTRIBUTION UNRELIABLE" -
    and completed as though nothing were wrong, so a stranger's first
    capture silently has no second plane at all.

    The three-state rule (`UX-376`'s vocabulary, `UX-107`'s law): zero
    traced processes is a *result* when nothing launched a sandbox, and
    a *failure to look* when something did. `None` sandbox tasks is
    "cannot say" - there is no Plane 1 log to ask - and gets no verdict
    either way, which is the state this function must not turn into a
    false alarm.
    """
    if process_count or not sandbox_tasks:
        return None
    from .bst_untraced_cause import untraced_cause

    cause = untraced_cause(report or {})
    return (
        f"\nPLANE 2 CAPTURED NOTHING: the build ran {sandbox_tasks} sandbox "
        f"task(s) and the hook recorded 0 processes, so this snapshot has no "
        f"second plane - every per-element CPU, memory and binary figure "
        f"below is absent rather than zero.\n" + cause
    )


def count_build_tasks(plane1_log_path: Optional[str]) -> Optional[int]:
    """How many element build tasks this run started, or `None`.

    `None` and `0` are different answers and the summary treats them as
    such: no log means "cannot say", and zero means "nothing was ever
    going to launch a sandbox" (`UX-147`).
    """
    if not plane1_log_path or not os.path.exists(plane1_log_path):
        return None
    # `Running commands` is the phase that launches a sandbox, and it is
    # the one whose count matches the shim's: measured on `examples/06`,
    # 9 phases against 9 shim invocations. Staging and caching phases run
    # inside BuildStream and launch nothing.
    started = 0
    try:
        with open(plane1_log_path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if "START" in line and "Running commands" in line:
                    started += 1
    except OSError:
        return None
    return started


def resolve_buildbox_run() -> Optional[str]:
    """Where `buildbox-run` actually is.

    `UX-162` item 1. This field was `shutil.which("buildbox-run")`, which
    is null on every standard install: bst 2.x vendors the binary at
    `site-packages/buildstream/subprojects/buildbox/buildbox-run` and
    never puts it on `PATH`. Verified null live on this container while
    the binary was sitting there - and `UX-151`'s motivation had named
    this exact field as the one a maintainer needs.

    Asking BuildStream where its own subprojects live is the reliable
    answer; `PATH` stays as the fallback for a distro that does install
    it normally.
    """
    try:
        from buildstream import _site

        candidate = os.path.join(_site.subprojects, "buildbox", "buildbox-run")
        if os.access(candidate, os.X_OK):
            return candidate
    except (ImportError, AttributeError, OSError):
        pass
    return shutil.which("buildbox-run")


def _record_line(path: str) -> str:
    """`Record: <path>`, saying "empty" only when the file is.

    `UX-162` item 2. This printed `(empty)` on every zero-invocation
    capture, including one whose record holds `UX-151`'s fingerprint
    line - so a maintainer told to look at an "empty" file found the
    version data they needed sitting in it. "Empty" is a claim about
    the file.
    """
    try:
        empty = os.path.getsize(path) == 0
    except OSError:
        empty = True
    return f"  Record: {path}" + (" (empty)" if empty else "")


def capture_fingerprint() -> dict:
    """What the argv above should be *parsed against* (`UX-151`).

    `UX-146`'s record blames an arity table validated on one bubblewrap
    version and then recorded no version of anything, so a maintainer
    reading a user's JSONL could not tell which table applied. Collected
    once per capture rather than per sandbox.
    """

    def _version(argv):
        try:
            result = subprocess.run(argv, capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            return None
        return (result.stdout or result.stderr or "").strip().splitlines()[:1] or None

    bwrap = shutil.which("bwrap")
    return {
        "record": "fingerprint",
        "bwrap_path": bwrap,
        "bwrap_version": _version([bwrap, "--version"]) if bwrap else None,
        "bst_version": _version(["bst", "--version"]) if shutil.which("bst") else None,
        "buildbox_run_path": resolve_buildbox_run(),
        "arity_table_validated_against": "bubblewrap 0.9.0",
        "platform": platform.platform(),
    }


def read_invocations(path: str) -> list[dict]:
    """Every invocation record in a diagnostics file, fingerprint aside."""
    rows = []
    try:
        with open(path, encoding="utf-8", errors="replace", opener=regular_file) as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict) and "pid" in row:
                    rows.append(row)
    except OSError:
        pass
    return rows


def sandbox_stderr_path(diagnostics: str, row: dict) -> Optional[str]:
    """This invocation's stderr file, as it exists *now*.

    `UX-148`. The path recorded in the row is where the shim wrote it -
    inside the capture's scratch, which no longer exists by the time
    anyone reads the summary. The file is copied out beside the
    diagnostics record under the same name, so the live location is
    derivable; the recorded path stays in the row as provenance and is
    the fallback for a record moved by hand.
    """
    beside = os.path.join(diagnostics + ".stderr", f"{row.get('pid')}.stderr")
    if os.path.exists(beside):
        return beside
    if os.path.exists(beside := beside.removesuffix(".stderr") + ".modelled.stderr"):  # UX-2273's name
        return beside
    recorded = row.get("stderr_path")
    return recorded if recorded and os.path.exists(recorded) else None


def format_sandbox_stderr(path: str, tail_lines: int = 12) -> Optional[str]:
    """What the failing sandbox said, if `--diagnose` kept it.

    `UX-148` item 2. `buildbox-run` reports only a return code on at
    least one real stack, so `buildbox-run failed with returncode 1` was
    the whole of what a user could see - the record proved the rewrite
    happened and could not say what `bwrap` objected to.

    The *last* invocation with non-empty stderr is the one quoted: the
    build stops at its first failing element, so the sandbox that spoke
    last is the sandbox that died.
    """
    rows = read_invocations(path)
    speaking = [
        (position, row) for position, row in enumerate(rows, 1) if _stderr_size(sandbox_stderr_path(path, row) or "")
    ]
    if not speaking:
        return None
    position, row = speaking[-1]
    live = sandbox_stderr_path(path, row)
    try:
        with open(live, encoding="utf-8", errors="replace") as handle:
            lines = handle.read().splitlines()
    except OSError:
        return None
    if not lines:
        return None
    shown = lines[-tail_lines:]
    elided = len(lines) - len(shown)
    out = [
        "",
        f"  The sandbox for {row.get('element') or 'an unnamed element'} "
        f"(pid {row.get('pid')}) wrote this before it ended:",
        "",
    ]
    if elided:
        # UX-168 item 2: `.get`, not `[...]`. A record written before
        # UX-148 has no `stderr_path`, and this branch would have raised
        # while rendering a *failure* report - the worst place to.
        out.append(f"    ... {elided} earlier line(s) in {row.get('stderr_path') or live}")
    out.extend(f"    {line}" for line in shown)
    out += [
        "",
        f"  Full output: {live}",
        "  Re-run that sandbox directly, without buildbox-run in the way:",
        f"    bga capture replay-sandbox {path} -n {position}",
    ]
    return "\n".join(out)


def _stderr_size(path: str) -> int:
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def replay_sandbox(diagnostics: str, index: Optional[int] = None, listing: bool = False, dry_run: bool = False) -> int:
    """Re-exec one recorded rewritten argv, with nothing in the way.

    `UX-148` item 3. Some sandboxes fail only under BuildStream's exact
    argv, and `bga doctor`'s probe structurally cannot see that class: it
    builds a sandbox out of bga's *own* arguments. This runs the argv
    that actually ran.

    Refuses politely when the recorded binds are gone rather than
    letting `bwrap` fail obscurely: sandbox roots are ephemeral, so a
    partially-expired recording is the common case, and a confusing
    error here would recreate the problem this exists to fix.
    """
    rows = read_invocations(diagnostics)
    if not rows:
        print(
            f"No invocations recorded in {diagnostics}. A capture with zero "
            f"shim invocations records none - see the capture's own summary "
            f"for why.",
            file=sys.stderr,
        )
        return 2

    if listing:
        for position, row in enumerate(rows, 1):
            spoke = _stderr_size(sandbox_stderr_path(diagnostics, row) or "")
            print(
                f"{position:>3}  {row.get('element') or '(unnamed)':<28} "
                f"pid {row.get('pid')}" + (f"  [{spoke} bytes of stderr]" if spoke else "")
            )
        return 0

    if index is None:
        speaking = [r for r in rows if _stderr_size(sandbox_stderr_path(diagnostics, r) or "")]
        row = speaking[-1] if speaking else rows[-1]
    elif 1 <= index <= len(rows):
        row = rows[index - 1]
    else:
        print(
            f"There are {len(rows)} recorded invocation(s); -n must be between 1 and {len(rows)}. `--list` shows them.",
            file=sys.stderr,
        )
        return 2

    argv = row.get("exec_argv") or []
    if not argv:
        print("That record has no exec argv - an older bga wrote it.", file=sys.stderr)
        return 2

    missing = missing_bind_paths(argv)
    if missing:
        print(
            f"Cannot replay: {len(missing)} path(s) this sandbox bound no "
            f"longer exist. Sandbox roots are ephemeral, so a recording "
            f"outlives them:",
            file=sys.stderr,
        )
        for path in missing[:5]:
            print(f"  {path}", file=sys.stderr)
        if len(missing) > 5:
            print(f"  ... and {len(missing) - 5} more", file=sys.stderr)
        print("Re-run the capture with --diagnose to record a fresh one.", file=sys.stderr)
        return 2

    print(
        f"Replaying {row.get('element') or '(unnamed element)'} (pid {row.get('pid')} at capture time)", file=sys.stderr
    )
    if dry_run:
        print(" ".join(argv))
        return 0
    try:
        return subprocess.run(argv).returncode
    except OSError as error:
        print(f"Could not run {argv[0]}: {error}", file=sys.stderr)
        return 2


# bwrap's own bind options, whose *source* argument is a host path that a
# recording can outlive.
_BIND_FLAGS = frozenset(
    {
        "--bind",
        "--bind-try",
        "--ro-bind",
        "--ro-bind-try",
        "--dev-bind",
        "--dev-bind-try",
    }
)


def missing_bind_paths(argv: list[str]) -> list[str]:
    """Host paths this argv binds that are no longer there (`UX-148`)."""
    missing = []
    for i, token in enumerate(argv):
        if token in _BIND_FLAGS and i + 1 < len(argv):
            source = argv[i + 1]
            if source.startswith("/") and not os.path.exists(source):
                missing.append(source)
    return missing


def format_post_build_interrupt(
    report_path: Optional[str],
    wrapped_log_path: Optional[str],
    run_dir: Optional[str],
    project_dir: Optional[str],
    build_interrupted: bool = False,
) -> str:
    """What is on disk after an interrupt *between* phases, and how to finish.

    `UX-163` item 2. The build is over by this point: `build.log` is
    complete and `plane2.json` may be too, so nothing needs re-building -
    only the extraction, which is a pure function of the log. Round 17
    got a traceback and a snapshot with no `run/` here, and no
    indication that one command would finish the job.

    `build_interrupted` (`UX-175`) distinguishes the two ways of arriving
    here. A second Ctrl-C during the salvage of a *mid-build* interrupt
    reached the same text, which told the user "the build itself
    completed" about a build that had not - and printed a recovery
    command that would produce a run directory claiming the same thing.
    """
    if build_interrupted:
        lines = [
            "",
            "Interrupted again, during the salvage of an interrupted "
            "build. The build did not finish either; what was "
            "interrupted this time is bga's own post-processing.",
        ]
    else:
        lines = [
            "",
            "Interrupted after the build. The build itself completed; "
            "what was interrupted is bga's own post-processing.",
        ]
    kept = [
        (name, path)
        for name, path in (
            ("Plane 1 log", wrapped_log_path),
            ("Plane 2 report", report_path),
        )
        if path and os.path.exists(path)
    ]
    if kept:
        lines.append("")
        lines.append("  Already on disk:")
        lines.extend(f"    {name}: {path}" for name, path in kept)
    if report_path and not os.path.exists(report_path) and (aside := capture_folder.aside_of(report_path)):
        lines += ["", f"  An earlier capture's report was set aside, and is not this build's: {aside}"]
    whole = all(os.path.isfile(path) and os.path.getsize(path) for path in _run_files(run_dir))
    if run_dir and not whole and wrapped_log_path and os.path.exists(wrapped_log_path) and project_dir:
        lines += [
            "",
            "  The run directory was not extracted. Nothing needs rebuilding -",
            "  extraction reads the log above, so this finishes the job:",
            "",
            f"    bga extract --format wrapped{' --interrupted' if build_interrupted else ''} "
            f"{project_dir} {wrapped_log_path} {run_dir}",
        ]
        if build_interrupted:
            lines += [
                "",
                "  `--interrupted` is not optional here: without it the recovered run",
                "  reads as a complete build, and every figure in it would be presented",
                "  as a measurement of one.",
            ]
    elif run_dir and whole:
        lines += ["", f"  The run directory is complete: {run_dir}"]
    return "\n".join(lines)


def format_capture_diagnostics(
    path: str, no_inject: bool = False, sandbox_tasks: Optional[int] = None, lost: bool = False
) -> str:
    """UX-146: the count first, because zero is the answer that matters.

    `sandbox_tasks` is how many element tasks the build actually ran, from
    Plane 1. It is what separates UX-147's three causes of a zero: no
    tasks means nothing was ever going to call the shim, and tasks with no
    shim lines means it was never resolved.

    A capture that produced nothing has two completely different causes -
    the `$PATH` shadow never reaching `buildbox-run`, so the build ran
    entirely unmodified, or the shadow working and the rewrite breaking
    the sandbox - and from outside they are the same silence. The
    invocation count tells them apart in one line, so it leads.
    """
    records = read_capture_diagnostics(path)
    lines = ["", "=" * 60, "Capture diagnostics", "=" * 60]
    if lost:  # UX-1827: an empty reading of a lost record is no count
        return "\n".join([*lines, f"  The copy of {path} failed, so how often the bwrap shim ran is not known."])
    if not records:
        # UX-147: zero has three causes and this asserted the benign one.
        # The probe at capture start (`probe_bwrap_shim`) has already
        # excluded the third - the capture would have failed outright -
        # so what is left is told apart by whether any sandbox was
        # supposed to run at all.
        lines += ["  The bwrap shim ran 0 times.", ""]
        if sandbox_tasks is None:
            lines += [
                "  Three things produce that, and this record cannot tell them",
                "  apart on its own:",
            ]
        elif sandbox_tasks == 0:
            lines += [
                "  This build launched no sandbox at all - every element was a",
                "  cache hit - so there was nothing for the shim to be called by.",
                "  That is the benign reading, and here it is the confirmed one.",
            ]
            lines.append(_record_line(path))
            return "\n".join(lines)
        else:
            lines += [
                f"  This build ran {sandbox_tasks} element task(s), so sandboxes were",
                "  launched and the shim was not called by any of them. The shim",
                "  itself is executable - the capture probes that before starting -",
                "  so it was never *resolved*:",
            ]
        # UX-161: when the pre-build check fired, the middle possibility
        # below stops being a guess. The record carries the pid, so this
        # is a reading of evidence rather than a hunch about it.
        stale = (read_capture_fingerprint(path) or {}).get("stale_casd") or []
        if stale:
            pids = ", ".join(str(entry.get("pid")) for entry in stale)
            lines += [
                "",
                f"    A `buildbox-casd` (pid {pids}) was ALREADY RUNNING when this",
                "    capture started - it was warned about then, and it is by far the",
                "    likeliest explanation for this zero. Its environment predates the",
                "    shim directory, so a build that reused it never had the shim on",
                "    $PATH. Stop it (`bst shutdown`, or kill it), re-run, and this",
                "    count should be non-zero.",
                "",
                "  Less likely, if that is not it:",
                "",
                "    - `buildbox-run` found `bwrap` by an absolute path rather than",
                "      through $PATH;",
                "    - or something in the chain sanitises $PATH.",
                "",
            ]
        else:
            lines += [
                "",
                "    - `buildbox-run` found `bwrap` by an absolute path rather than",
                "      through $PATH;",
                "    - or `bst` reused a `buildbox-casd` that was already running",
                "      before this capture, whose environment predates the shim",
                "      directory. No such daemon was running when this capture",
                "      started (bga checks), so this one is unlikely here;",
                "    - or something in the chain sanitises $PATH.",
                "",
            ]
        lines += [
            "  A fully cached build also launches no sandbox, which is benign -",
            "  but this build did run tasks, so that is not what happened here."
            if sandbox_tasks
            else "  A fully cached build launches no sandbox, which is benign.",
            _record_line(path),
        ]
        return "\n".join(lines)

    injected = sum(1 for r in records if r.get("injected"))
    elements = sorted({r.get("element") for r in records if r.get("element")})
    unexecutable = [r for r in records if not r.get("real_bwrap_executable")]
    # UX-151: what a mis-split actually looks like. This checked only
    # `command[0].startswith("-")` - and the mis-splits a post-0.9.0
    # bwrap produces put the flag's *operand* first: a file descriptor, a
    # size, an octal mode. All of those start with a digit, so the one
    # automated detector for the rewrite breaking missed the shapes most
    # likely to occur.
    suspicious = [r for r in records if _looks_mis_split(r)]
    unknown = {}
    for record in records:
        for flag in record.get("unknown_flags") or []:
            unknown[flag] = unknown.get(flag, 0) + 1

    fingerprint = read_capture_fingerprint(path) or {}
    lines += [
        f"  The bwrap shim ran {len(records)} time(s); {injected} rewritten, {len(records) - injected} passed through.",
        f"  Real bwrap: {records[-1].get('real_bwrap')}"
        + (f" ({' '.join(fingerprint['bwrap_version'])})" if fingerprint.get("bwrap_version") else ""),
    ]
    if fingerprint.get("bst_version"):
        lines.append(
            f"  {' '.join(fingerprint['bst_version'])}"
            f"; arity table validated against "
            f"{fingerprint.get('arity_table_validated_against')}"
        )
    if elements:
        shown = ", ".join(elements[:6])
        more = f" (+{len(elements) - 6} more)" if len(elements) > 6 else ""
        lines.append(f"  Elements seen: {shown}{more}")
    else:
        lines.append("  Elements seen: none recoverable from the argv")
    if unexecutable:
        lines.append(
            f"  {len(unexecutable)} invocation(s) found no executable bwrap at that path - that alone fails the build."
        )
    if unknown:
        named = ", ".join(f"{flag} (x{count})" for flag, count in sorted(unknown.items(), key=lambda kv: -kv[1])[:6])
        lines += [
            f"  {len(unknown)} bwrap option(s) this build used are not in the",
            "  shim's arity table, so how many arguments each takes was guessed:",
            f"    {named}",
            "  That guess is zero, and if any of them actually takes an operand the",
            "  rewritten argv is malformed - which bwrap reports as a non-zero exit",
            "  and BuildStream as `buildbox-run failed with returncode 1`.",
        ]
    if suspicious:
        first = suspicious[0]
        lines += [
            f"  {len(suspicious)} invocation(s) parsed a sandboxed command that does not look like one:",
            f"    {' '.join((first.get('command') or [])[:4])}",
            "  That is what a mis-split looks like - the first token should be a",
            "  program, not a flag, a number or a separator. Send this file.",
        ]
    if no_inject:
        lines += [
            "",
            "  --no-inject was set, so nothing was captured and no process record",
            "  exists. If this build SUCCEEDED and the same build fails without",
            "  the flag, the argv rewrite is at fault. If it failed here too, the",
            "  shim's presence is - the PATH shadow or the exec, not the rewrite.",
        ]
    lines.append(f"  Record: {path}")
    return "\n".join(lines)


def _CompactRawHelp(prog):
    """UX-158: one shared compact help layout, imported lazily so
    this module stays runnable on its own."""
    from bga.help_format import CompactRawHelp

    return CompactRawHelp(prog)


def _jobserver_width(text: str) -> int:
    """UX-1465: `--jobserver`'s argparse `type` - a pool of no tokens, or a negative one, is a usage error."""
    try:
        width = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid int value: {text!r}") from None
    if width < 1:
        raise argparse.ArgumentTypeError(f"{text!r} is not a width the pool can honour (a positive integer)")
    return width


@capture_owner.owned
@capture_folder.releasing
def main(argv: Optional[list[str]] = None) -> int:
    """`argv` defaults to `sys.argv[1:]`, as argparse does.

    Named so this is callable in-process (`UX-126`'s `bga snapshot`
    composes `capture run` rather than reimplementing it); every existing
    caller passes nothing and is unaffected.
    """
    parser = argparse.ArgumentParser(description=HELP, formatter_class=_CompactRawHelp)
    subparsers = parser.add_subparsers(dest="command", required=True)

    # UX-2211: `bga.cli` reads `--bst-patch` as a token, so an abbreviation must be refused, not half-read.
    run_parser = subparsers.add_parser(
        "run", help="Run a real bst command under the tracer and report on it", allow_abbrev=False
    )
    run_parser.add_argument("project_dir", help="cwd for the wrapped command (the BuildStream project directory)")
    run_parser.add_argument("output", help="Path to write the JSON report to")
    run_parser.add_argument("--raw-log", help="Keep the raw trace log at PATH.")
    # UX-1681: the capture workflow's flag; `cli.md` names it, the nested help's 72-line budget does not.
    run_parser.add_argument("--cpu-samples", metavar="PATH", help=argparse.SUPPRESS)
    run_parser.add_argument(
        "--host-samples",
        metavar="PATH",
        # `UX-158`: the help is a line per flag. The measured cost, the
        # OOM argument and why the series sits beside the report rather
        # than inside it are in the task file and in `run_store`'s note
        # on `HOST_SAMPLES_NAME` - not here, which is the budget this
        # flag spent 5 of 45 lines of on its first day.
        help="Where to write the host's memory series while the build "
        f"runs (JSON Lines, one sample every "
        f"{HOST_SAMPLE_INTERVAL_S:g}s).",
    )
    run_parser.add_argument(
        "--invocation-log", metavar="PATH", help='Where to write the per-sandbox invocation record.'
    )
    run_parser.add_argument(
        "--no-invocation-log", action="store_true", help='Opt out of the automatic invocation record.'
    )
    run_parser.add_argument(
        "--argv-log", metavar="PATH", help='Record the bwrap argv BuildStream generated, as JSON lines.'
    )
    run_parser.add_argument(
        "--trace-opens", action="store_true", help='Also record opened files, and unread declared dependencies.'
    )
    run_parser.add_argument(
        "--trace-spine",
        nargs="?",
        const="on",
        default="off",
        choices=("off", "on", "auto"),
        help='Also run a ptrace process-event spine inside the sandbox, which sees statically-linked processes the LD_PRELOAD hook structurally cannot.',
    )
    run_parser.add_argument(
        "--wrapped-log",
        # `UX-158`, again: this entry was five of the forty-five lines
        # this help gets, and four of them were design history from
        # `UX-24`. What a reader needs is what the flag writes; why one
        # build can feed both planes is `docs/design/architecture.md`'s
        # two-plane chapter.
        help='Also capture a wrapped-format Plane 1 log of this same bst invocation.',
    )
    run_parser.add_argument(
        "--run-dir",
        metavar="PATH",
        help='Also extract a bga run directory (`bga analyze`\'s input) into PATH, from the Plane 1 log this same invocation captures.',
    )
    run_parser.add_argument(
        "--diagnose",
        action="store_true",
        help='Record what the bwrap shim received and what it exec\'d, one JSON line per sandbox, and print a summary of it.',
    )
    run_parser.add_argument(
        "--no-inject",
        action="store_true",
        help='Install the shim but pass BuildStream\'s bwrap argv through untouched.',
    )
    run_parser.add_argument(
        "--recc-metrics",
        choices=("off", "redirect"),
        default="off",
        help="Read recc's metrics (moves its file).",
    )
    run_parser.add_argument(
        "--inhibit",
        action="store_true",
        help="Stop the machine sleeping while the build runs, via "
        "systemd-inhibit (and gnome-session-inhibit when present).",
    )
    run_parser.add_argument(
        "--jobserver",
        type=_jobserver_width,
        default=None,
        metavar="N",
        help="Bind an N-token jobserver into every sandbox; `bga` also takes auto|N|off.",
    )
    run_parser.add_argument(
        "--jobserver-auth",
        choices=("fd", "fifo", "auto"),
        default="auto",
        help="Make's --jobserver-auth style; auto resolves to fd (fifo for make >= 4.4); fifo is opt-in.",
    )
    run_parser.add_argument(
        "--jobserver-pool",
        choices=("fixed", "dynamic"),
        default="dynamic",
        help=f"Dynamic follows busy cores and PSI every {JOBSERVER_POOL_INTERVAL_S:g}s; fixed keeps the static seed.",
    )
    run_parser.add_argument(
        "--jobserver-subpool",
        choices=("off", "ceiling", "widen", "adaptive"),
        default="adaptive",
        help=argparse.SUPPRESS,  # UX-1543: `capture run --help` is at its 72-line cap; docs/guides/cli.md has it
    )
    run_parser.add_argument(
        "--jobserver-lto",
        choices=("pin", "dtlto"),
        default="pin",
        help=argparse.SUPPRESS,  # UX-1652: help is at its cap; docs/guides/cli.md has it
    )
    run_parser.add_argument(
        "--jobserver-slot-memory",
        type=_slot_bytes,
        default=None,
        metavar="GIB",
        help=argparse.SUPPRESS,  # UX-2667: help is at its cap; docs/guides/cli.md has it
    )
    run_parser.add_argument("--model-manifest", metavar="PATH", default=None, help=argparse.SUPPRESS)  # UX-2273
    run_parser.add_argument("--model-no-hook", action="store_true", help=argparse.SUPPRESS)  # UX-2273
    run_parser.add_argument(
        "--jobserver-capacity",
        type=int,
        default=None,
        metavar="N",
        help="Override the host core count the dynamic pool compares busy cores against (default: usable CPUs).",
    )
    run_parser.add_argument(
        "--jobserver-seed",
        type=int,
        default=None,
        metavar="N",
        help="Tokens the FIFO opens holding (default: --jobserver's N minus one).",
    )
    run_parser.add_argument(
        "--plan",
        metavar="PATH",
        default=None,
        help="An analyze.json naming this project's own slack - "
        "a per-element proxy replaces the shared FIFO, granted by "
        "least slack first. Off (no proxies) without it.",
    )
    run_parser.add_argument(
        "--bst-patch",
        choices=("jobserver",),
        default=None,
        help=argparse.SUPPRESS,  # UX-2212: help is at its cap; docs/guides/jobserver.md has it
    )
    run_parser.add_argument("--jobserver-farm", type=_farm_width, metavar="N", default=None, help=argparse.SUPPRESS)
    # UX-2223: the version `bga capture`'s own preflight read; this run's check must name the same one
    run_parser.add_argument("--bst-patch-version", default=None, help=argparse.SUPPRESS)
    run_parser.add_argument("--json", action="store_true", help="Print the report as JSON to stdout too")
    run_parser.add_argument("cmd", nargs=argparse.REMAINDER, help="The bst command to run, e.g. -- bst build core.bst")

    report_parser = subparsers.add_parser(
        "report",
        help="Summarize a previously captured raw trace log, or re-render a JSON report written by `run`",
    )
    report_parser.add_argument(
        "path",
        help='A raw trace log (as written by `run --raw-log`) or a JSON report (as written by `run`) - the kind is detected, not declared',
    )
    report_parser.add_argument("--json", action="store_true", help="Emit JSON instead of a human-readable summary")
    report_parser.add_argument("--project-dir", help='The BuildStream project this trace came from.')
    report_parser.add_argument("--invocations", metavar="PATH", help="The shim's invocations.jsonl")
    report_parser.add_argument("--plane1-log", metavar="PATH", help="The wrapped Plane 1 build.log")
    report_parser.add_argument(
        "--element-logs", metavar="DIR", help="BuildStream's log directory, for the commands key"
    )
    report_parser.add_argument("--cpu-samples", metavar="PATH", help="The samples `run --cpu-samples` kept")
    price_help = "Price recc's hits from the compiles this earlier report measured"
    report_parser.add_argument("--recc-price-from", metavar="JSON", type=recc_worth.earlier_blocks, help=price_help)

    # UX-105 item 3: the census, standalone. It reads files on disk and
    # runs nothing, so it answers "what can Plane 2 not see here?"
    # against an already-staged project without a build - which is when
    # a reader most wants to know.
    census_parser = subparsers.add_parser(
        "census",
        help="Classify a project's staged executables as static or dynamic",
    )
    census_parser.add_argument("project_dir", help='A BuildStream project directory.')
    census_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON instead of a summary",
    )

    # UX-148 item 3: the ten-second local reproduction for the class of
    # failure where the sandbox only breaks under BuildStream's exact
    # argv - which doctor's own-args probe can never see, because it
    # builds a sandbox with bga's arguments rather than BuildStream's.
    replay_parser = subparsers.add_parser(
        "replay-sandbox",
        help="Re-run a recorded sandbox argv directly, without buildbox-run",
    )
    replay_parser.add_argument("diagnostics", help="A capture's .diagnostics.jsonl file.")
    replay_parser.add_argument(
        "-n",
        type=int,
        default=None,
        metavar="N",
        help="Which recorded invocation to replay (1-based). Default: the last "
        "one that wrote to stderr, or the last recorded.",
    )
    replay_parser.add_argument("--list", action="store_true", help="List the recorded invocations and exit.")
    replay_parser.add_argument("--dry-run", action="store_true", help="Print the argv that would run, and exit.")

    args = parser.parse_args(argv)

    if args.command == "replay-sandbox":
        return replay_sandbox(args.diagnostics, index=args.n, listing=args.list, dry_run=args.dry_run)

    if args.command == "census":
        elements_dir = elements_dir_for(args.project_dir)
        if not os.path.isfile(os.path.join(args.project_dir, "project.conf")):
            print(f"Error: no project.conf under {args.project_dir}", file=sys.stderr)
            return 1
        if not os.path.isdir(elements_dir):
            print(
                f"Error: no {element_path(args.project_dir)}/ directory "
                f"under {args.project_dir} (the project's declared "
                f"element-path)",
                file=sys.stderr,
            )
            return 1
        elements = discover_element_names(args.project_dir)
        census = census_project(args.project_dir, elements)
        if args.json:
            print(json.dumps(census, indent=2))
            return 0
        print(_format_census_text(census))
        return 0

    if args.command == "run":
        global last_interrupt_status, last_short_build_exit, last_build_stopped
        last_short_build_exit, last_build_stopped = None, False
        last_interrupt_status = None
        cmd = args.cmd
        if cmd and cmd[0] == "--":
            cmd = cmd[1:]
        if not cmd:
            parser.error("no command given (pass it after --, e.g. -- bst build core.bst)")
        # UX-38: `cmd` is argparse.REMAINDER, so any option written after
        # the positionals is silently swallowed into the wrapped command
        # and surfaces as a bare FileNotFoundError from subprocess.run
        # ("No such file or directory: '--wrapped-log'"). Say what
        # actually happened.
        if cmd[0].startswith("-"):
            parser.error(
                f"'{cmd[0]}' was taken as the start of the wrapped command, not as an option - "
                "options must come before the positional arguments, e.g. "
                "`run --wrapped-log PATH PROJECT_DIR OUTPUT -- bst build target.bst`"
            )
        missing = missing_positionals(args.project_dir, args.output, cmd)
        if missing:
            parser.error(missing)
        removed = admission_refusal(args.jobserver)
        if removed:
            print(removed, file=sys.stderr)
            return 2
        model, model_refusal = _model_begin(args)
        if model_refusal:
            print(f"Error: {model_refusal}", file=sys.stderr)
            return 2
        bst_patch_version = None
        patch_refusal = _patch_flags(args, cmd)
        if args.bst_patch:
            patch_refusal = bst_patch_refusal(args.jobserver, args.jobserver_pool, args.plan, cmd, args.project_dir)
            if patch_refusal is None:
                try:
                    launch_argv, bst_patch_version = _patch_preflight(args, cmd)
                    cmd = Launched(cmd, launch_argv)
                    carried = args.bst_patch_version
                    if carried is not None and carried != bst_patch_version:
                        patch_refusal = BST_PATCH_CHANGED.format(carried, bst_patch_version)
                except BstPatchRefused as refused:
                    patch_refusal = str(refused)
        if patch_refusal:
            print(patch_refusal, file=sys.stderr)
            return NO_BST_BUILD_EXIT
        if args.jobserver and not is_bst_command(cmd):
            # UX-1322: the jobserver reads the target before the build, and a wrapper's is not known yet.
            print(WRAPPER_JOBSERVER_REFUSAL, file=sys.stderr)
            return NO_BST_BUILD_EXIT
        cache_servers.say(args.project_dir, cmd)  # UX-3271
        raw_log_path = args.raw_log or os.path.join(scratch_mkdtemp(args.project_dir, "trace-log-"), "trace.log")
        # UX-146: `--no-inject` without the record would answer "did it
        # work?" and nothing else, and the record is the artifact the
        # user sends on.
        diagnostics_path = f"{args.output}.diagnostics.jsonl" if (args.diagnose or args.no_inject) else None
        # UX-845: beside the report, only when the dynamic pool ran.
        # UX-2273: under the model the bind's ledger is kept in every pool mode (`fixed` writes one too).
        jobserver_ledger_path = (
            f"{args.output}.jobserver_ledger.jsonl"
            if (args.jobserver and (args.jobserver_pool == "dynamic" or model))
            else None
        )
        jobserver_status_path = (
            f"{args.output}.jobserver_status.json" if (args.jobserver and args.jobserver_pool == "dynamic") else None
        )
        # UX-126: a run directory is extracted *from* the Plane 1 log, so
        # asking for one asks for the log. Same shape as UX-80's implied
        # invocation record: named, it is kept; unnamed, it goes to a
        # temporary path, because what was asked for is the artifact it
        # feeds and not the file itself.
        wrapped_log_path = args.wrapped_log
        if args.run_dir and not wrapped_log_path:
            wrapped_log_path = os.path.join(scratch_mkdtemp(args.project_dir, "plane1-"), "build.log")
        args.wrapped_log = wrapped_log_path
        invocation_log_path = resolve_invocation_log_path(args)
        # `UX-893`: an intermediate in scratch, never in the snapshot.
        cpu_samples_path = _cpu_samples_path(args)
        try:
            capture_folder.lock(*_locked_names(args, is_bst_command(cmd), invocation_log_path, cpu_samples_path))
        except capture_folder.AnotherCapture as other:
            print(f"Error: {other}", file=sys.stderr)
            return 1
        interrupted = short_book = stopped = False
        lost_books: list = []
        pool_refused: list = []
        # UX-841: resolved once, here - `run_traced_build` and the report
        # both need the same answer, and `auto` shells out only once.
        jobserver_auth = jobserver_auth_style(args.jobserver_auth) if args.jobserver else None
        os.environ["BST_TRACE_JOBSERVER_SUBPOOL"] = getattr(args, "jobserver_subpool", "adaptive")  # UX-1543
        os.environ["BST_TRACE_JOBSERVER_LTO"] = getattr(args, "jobserver_lto", "pin")  # UX-1652
        os.environ["BST_TRACE_JOBSERVER_AUTH_REQUESTED"] = args.jobserver_auth  # UX-1862: the shim's `auto` gate
        # UX-858: resolved once, here too - the FIFO's seed, the report,
        # and the fixed-mode fallback pool bounds all read this one value.
        jobserver_seed = (
            args.jobserver_seed if args.jobserver_seed is not None else (args.jobserver - 1 if args.jobserver else None)
        )
        beside = show_beside_for(os.path.abspath(args.project_dir), cmd, args.jobserver, args.plan)
        # UX-842/UX-843/UX-882/UX-1011: one `bst show` call, before the
        # build, for the project's own `max-jobs` (`-j1` vs. an
        # element-level cap), the per-kind table and the `%{public}`
        # auth map - folded into `read_jobserver_bst_show` so the
        # `--jobserver` path pays BuildStream's startup once, not three
        # times. UX-870: the diagnostic (argv, reason) is printed and
        # written to `kinds_read.json` once `bind_dir` exists, inside
        # `run_traced_build`, not here. `element_auth_map` is `{}`
        # (never `None`) on any failure - an annotation read gone wrong
        # must not change what the build does.
        (
            project_max_jobs,
            element_kinds,
            kinds_read_diagnostic,
            element_auth_map,
            element_deps,
        ) = (
            read_jobserver_metadata_for_build(args.project_dir, cmd, args.jobserver)
            if beside is None
            else (beside.predicted, None, None, {}, {})  # UX-2354: the rest lands beside bst
        )
        # UX-1283: under `auto` with no plan, open at bst's own max-jobs, not the cores-sized seed.
        cli_seed = jobserver_seed
        jobserver_mode = os.environ.get("BGA_JOBSERVER_MODE") or "off"
        seed_typed = os.environ.get("BGA_JOBSERVER_SEED_TYPED") == "1"
        seed_args = (jobserver_mode, bool(args.plan), seed_typed)
        # UX-2211: the patched pool is the builders' too, so it opens by the ceiling, not one element's max-jobs.
        seed_width = args.jobserver if args.bst_patch else project_max_jobs
        uncapped_seed = opening_seed(jobserver_seed, seed_width, *seed_args)
        capped_jobs = capped_width(seed_width, _opening_share(model))
        jobserver_seed = opening_seed(jobserver_seed, capped_jobs, *seed_args)
        jobserver_seed_bound = None
        if jobserver_mode == "auto" and args.jobserver:
            if seed_typed:
                jobserver_seed_bound = "typed"
            elif jobserver_seed != uncapped_seed:
                jobserver_seed_bound = "cgroup"
            else:
                jobserver_seed_bound = "max_jobs" if jobserver_seed != cli_seed else "cores"
        jobserver_decisions_path = (
            os.path.join(scratch_mkdtemp(args.project_dir, "jobserver-"), "jobserver_decisions.jsonl")
            if args.jobserver
            else None
        )
        # UX-1859: the shim's one-line gate state, copied out beside the decisions
        jsgate_state_path = (
            os.path.join(os.path.dirname(jobserver_decisions_path), "jsgate_state")
            if jobserver_decisions_path
            else None
        )
        # UX-849: the broker's own grants/drains counts, read back after
        # `run_traced_build` returns - it never leaves the function any
        # other way, the same shape `jobserver_status_path` already uses
        # for `PoolController.stopped`.
        broker_status_path = f"{args.output}.jobserver_broker_status.json" if (args.jobserver and args.plan) else None
        # UX-1082: no separate pre-build `bst show` - the key set is
        # read after the build, from its own Plane 1 log's `Pipeline`
        # block, so it reflects the options this build ran with.
        cache_key_set = None
        try:
            returncode = run_traced_build(
                args.project_dir,
                cmd,
                raw_log_path,
                wrapped_log_path=wrapped_log_path,
                trace_opens=args.trace_opens,
                argv_log_path=args.argv_log,
                invocation_log_path=invocation_log_path,
                trace_spine=_spine_policy(args.trace_spine),
                diagnostics_path=diagnostics_path,
                no_inject=args.no_inject,
                recc_metrics=args.recc_metrics,
                inhibit=args.inhibit,
                host_samples_path=getattr(args, "host_samples", None),
                cpu_samples_path=cpu_samples_path,
                jobserver=args.jobserver,
                jobserver_seed=jobserver_seed,
                jobserver_auth=jobserver_auth,
                jobserver_pool=args.jobserver_pool,
                jobserver_capacity=args.jobserver_capacity,
                jobserver_slot_bytes=args.jobserver_slot_memory,
                jobserver_farm=args.jobserver_farm,
                jobserver_ledger_path=jobserver_ledger_path,
                jobserver_status_path=jobserver_status_path,
                jsgate_state_path=jsgate_state_path,
                project_max_jobs=project_max_jobs,
                jobserver_decisions_path=jobserver_decisions_path,
                element_kinds=element_kinds,
                kinds_read_diagnostic=kinds_read_diagnostic,
                element_auth_map=element_auth_map,
                plan_path=args.plan,
                element_deps=element_deps,
                broker_status_path=broker_status_path,
                model=model,
                show_beside=beside,
                lost_books=lost_books,
                pool_refused=pool_refused,
                report_path=args.output,
                run_dir=args.run_dir,
            )
        except CaptureInterrupted as stop:
            if stop.kept is not None:
                raw_log_path = stop.kept
            elif stop.raw_log_refused:
                print(
                    f"\nInterrupted ({_interrupt_name()}), and no Plane 2 trace can be analyzed: {stop.raw_log_refused}",
                    file=sys.stderr,
                )
                print(_books_note(stop, args.output), file=sys.stderr)
                return _interrupt_status()
            # UX-157: everything below this point is salvage, and it is
            # the same salvage a failed build already got. The trace was
            # copied out of the scratch before the exception reached
            # here; what is left is to analyze what there is and say so.
            interrupted = True
            returncode = _interrupt_status()
            if stop.raw_log_refused:
                print(f"\nError: {stop.raw_log_refused}", file=sys.stderr)
            # UX-168 item 4: this used to say "analyzed above" while half
            # the report was still below it. It prints before any of the
            # analysis, so "below" is the whole of it.
            print(
                f"\nInterrupted ({_interrupt_name()}). Analyzing what was captured before the "
                "interrupt - this is a partial build, and every figure "
                "that follows describes only the elements that finished.",
                file=sys.stderr,
            )
            print(_books_note(stop, args.output), file=sys.stderr)
        except (BookRefused, RawLogRefused) as short:  # UX-1827: the trace is whole, so the build's report is written
            if isinstance(short, RawLogRefused):
                print(f"Error: {short}", file=sys.stderr)
                if short.kept is None or short.returncode is None:
                    return 1
                raw_log_path = short.kept  # UX-2682: a full disk holds one copy
            returncode, short_book = short.returncode, True
            last_short_build_exit = returncode
            stopped = last_build_stopped = any(getattr(error, "stopped", False) for _target, error in lost_books)
            if stopped:
                said = f"The build was stopped ({returncode}) when its log was refused; the report covers what had run"
            else:
                said = f"The build finished ({returncode}); its report follows"
            print(f"\n{said}{', without the record(s) named above' if lost_books else ''}.", file=sys.stderr)
        except KeyboardInterrupt:
            capture_owner.current().mode = capture_owner.HELD
            # UX-163: the *pre*-build window - compiling the hook, and the
            # census walk, which on a big project is minutes of silence
            # with only UX-159's one line to show for it. Nothing was
            # built, so there is nothing to salvage and nothing to resume.
            # a script may run a `bst` by its path, which no shim sees
            direct = is_bst_command(cmd)
            if direct:
                said = f"Interrupted before the build started ({_interrupt_name()})."
                said += " Nothing was captured and nothing was left behind."
            else:
                said = f"Interrupted before bga saw the script build ({_interrupt_name()}). No report was written."
            print(f"\n{said}", file=sys.stderr)
            return _interrupt_status()
        except ModelRefusal as e:
            print(f"Error: {e}", file=sys.stderr)
            return 2
        except TraceError as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1
        except NoBstBuild as refusal:
            print(refusal, file=sys.stderr)
            return NO_BST_BUILD_EXIT
        if pool_refused:  # UX-3779: the capture of a build with no pool, whatever was asked for
            args.jobserver = args.plan = args.bst_patch = jobserver_seed = jobserver_seed_bound = jobserver_auth = None
            jobserver_ledger_path = jobserver_status_path = broker_status_path = beside = None
            jobserver_decisions_path = jsgate_state_path = project_max_jobs = element_kinds = None
            os.environ["BGA_JOBSERVER_MODE"], cmd = "off", list(cmd)
        trace_short = _trace_disk_filled(lost_books, args.project_dir)
        rows_lost = invocation_log_path in {target for target, _error in lost_books}
        cpu_samples_path, invocation_log_path = _ours(lost_books, cpu_samples_path, invocation_log_path)
        wrapped_log_path = _readable_log(wrapped_log_path)
        if not is_bst_command(cmd):
            # UX-1322: every read below wants the `bst` argv, not the wrapper's.
            cmd = (recorded_bst_argv(wrapped_log_path) if wrapped_log_path else None) or cmd

        # UX-1082: the build's own `Pipeline` block, not a second
        # `bst show` - reflects the options this run actually used.
        if wrapped_log_path not in {target for target, _error in lost_books}:  # a cut `Pipeline` block has fewer keys
            cache_key_set = read_cache_key_set_from_plane1_log(wrapped_log_path)
        element_kinds = beside.read[1] if beside is not None and beside.read else element_kinds  # UX-2354

        if diagnostics_path:
            # UX-147: how many element tasks actually ran, so a zero can
            # be told apart from a cache-hit build. Read from the Plane 1
            # log this same capture wrote.
            print(
                format_capture_diagnostics(
                    diagnostics_path,
                    no_inject=args.no_inject,
                    sandbox_tasks=count_build_tasks(wrapped_log_path),
                    lost=diagnostics_path in {target for target, _error in lost_books},
                ),
                file=sys.stderr,
            )
            # UX-148 item 2: on a failed build, the generic return code
            # becomes "and here is what bwrap said".
            if returncode != 0:
                spoke = format_sandbox_stderr(diagnostics_path)
                if spoke:
                    print(spoke, file=sys.stderr)

        # UX-163: everything after the build is unprotected without this.
        # Round 17 SIGINTed a capture during `Extracting run data...` and
        # got a raw traceback and a snapshot with no `run/` - even though
        # `build.log` was complete on disk and extraction is re-runnable
        # from it, which nothing said. On a big project these are the
        # long phases: they are the ones UX-159 gave announcement lines
        # *because* they take minutes, so they are exactly where a user
        # who has already waited three hours presses Ctrl-C.
        try:
            capture_owner.current().mode = capture_owner.CUTTABLE  # a hangup waits for the report, Ctrl-C cuts it
            with progress.timed("Plane 2 report", say="Analyzing the captured trace..."):
                element_projects = (
                    read_element_projects(args.project_dir, cmd)
                    if needs_element_projects(invocation_log_path, args.project_dir)
                    else None
                )
                lost = {target for target, _error in lost_books} | ({raw_log_path} if trace_short else set())
                read_ledger = args.jobserver if jobserver_ledger_path not in lost else None
                jobserver_reads = None
                if args.jobserver:
                    jobserver_reads = JobserverReads((jobserver_ledger_path, read_ledger) if read_ledger else None)
                report = load_and_summarize(
                    raw_log_path,
                    project_dir=args.project_dir,
                    invocation_log_path=invocation_log_path,
                    plane1_log_path=wrapped_log_path,
                    cpu_samples_path=cpu_samples_path,
                    element_projects=element_projects,
                    element_logs_dir=_default_element_logs_dir(),
                    jobserver_reads=jobserver_reads,
                    trace_short=trace_short or rows_lost,
                )
                ambiguous = (report.get("junction_names") or {}).get("ambiguous_projects")
                if ambiguous:
                    print(
                        f"Warning: {len(ambiguous)} project(s) reached through two or more junctions "
                        f"({', '.join(ambiguous)}) - their elements keep a `<project>/<element>` key, not one "
                        "junction's full name",
                        file=sys.stderr,
                    )
                report["wrapped_command_exit_code"] = returncode
                if pool_refused:
                    report["jobserver_refused"] = f"{type(pool_refused[0]).__name__}: {pool_refused[0]}"
                if lost:  # UX-1827: no figure below may be read from one of these as if it had been empty
                    report["lost_records"] = sorted(os.path.basename(target) for target in lost)
                # UX-1082: `{"sha256": ..., "elements": N}` from the build's
                # own `Pipeline` block, or `None` ("unread") - comparable
                # against another capture's own field. Not a `jobserver*`
                # key - stays here rather than in `report_block`.
                report["cache_key_set"] = cache_key_set
                # UX-901: everything else the mode publishes, behind the
                # import boundary - `report_block` reads none of these
                # itself, since it never reaches the tracer or `bga`.
                pid_to_element = tool_pids = element_ends = None
                held = {}
                if jobserver_reads is not None and jobserver_ledger_path:
                    # UX-847/UX-892: the raw ledger's own pid map and each
                    # element's wrapped-tool pids/end times, from the shards' pass (UX-1440).
                    with progress.part("jobserver readers"):
                        tool_pids, element_ends, pid_to_element = jobserver_reads.finish()
                        held = jobserver_reads.held()
                report.update(
                    report_block(
                        {
                            "jobserver": args.jobserver,
                            "jobserver_seed": jobserver_seed,
                            "jobserver_auth": jobserver_auth,
                            "jobserver_pool_mode": args.jobserver_pool,
                            "capacity": pool_capacity(args.jobserver_capacity),
                            "jobserver_ledger_path": jobserver_ledger_path,
                            "jobserver_status_path": jobserver_status_path,
                            "plan_path": args.plan,
                            "broker_status_path": broker_status_path,
                            "element_kinds_present": element_kinds is not None,
                            "jobserver_decisions_path": jobserver_decisions_path,
                            # UX-846: the pass-through table, probed once - `None`
                            # when the mode itself is off, since nothing was wrapped.
                            # `probe_jobserver_wrapper_policy` reaches `bga.progress`,
                            # so it is called here, not inside `report_block`.
                            "jobserver_wrappers": (probe_jobserver_wrapper_policy() if args.jobserver else None),
                            "pid_to_element": pid_to_element,
                            "tool_pids": tool_pids,
                            "element_ends": element_ends,
                            **held,
                            "name_decisions": jobserver_reads.name_decisions if jobserver_reads is not None else None,
                            "psi_withdraw_counter": count_memory_psi_withdraws,
                            "lost": lost,
                        }
                    )
                )
                say_pool(report["jobserver_pool"])  # UX-3182, UX-3040
                if odd := read_decision_rows(jobserver_decisions_path)[1]:  # UX-3087
                    report["unreadable"] = {**_NOTHING_UNREAD, **report.get("unreadable", {}), "decision_rows": odd}
                # UX-842: the project's own `max-jobs`, and each sandbox's
                # pinned/joined/capped_pending decision against it - both
                # `None`/`[]` when the jobserver itself is off.
                report["project_max_jobs"] = project_max_jobs
                if beside is not None:  # UX-2354: what the pool opened at, and every value bst composed
                    report["jobserver_pool"]["max_jobs"] = {"predicted": beside.predicted, "bst": beside.composed()}
                report["jobserver_seed_bound"] = jobserver_seed_bound
                if isinstance(cmd, Launched):
                    report["bst_patch"], report["bst_patch_version"] = args.bst_patch, bst_patch_version
                with progress.part("pool escapes") if read_ledger else contextlib.nullcontext():
                    read = jobserver_reads.escapes if jobserver_reads is not None else None
                    report_escapes(report, read_ledger, raw_log_path, jobserver_ledger_path, jsgate_state_path, read)
                if not _report_kept(args.output, report, model):
                    last_short_build_exit, short_book = returncode, True
                # UX-296: and the two capacity scalars the store's aggregate
                # needs, beside it. Written here because here is the one
                # moment the report is already in memory - every reader that
                # wanted them used to parse the whole document again, once
                # per snapshot, on every page load.
                _dump_resource(args.output, report, model)
            if args.run_dir and wrapped_log_path is not None:
                # Best-effort, and after the report is on disk: a build that
                # failed early produces a log with no `Targets:` line, and
                # losing the Plane 2 capture over that would throw away the
                # expensive half of what just ran.
                from .bst_extract_run import extract_run

                with progress.timed("run directory", say="Extracting run data (bst show)..."):
                    try:
                        # UX-1083: `BGA_BASELINE_RUN_DIR`, the same shape
                        # `BGA_JOBSERVER_MODE` (UX-856) already uses - `bga
                        # snapshot` sets it beside the mode it resolves, so
                        # this needs no CLI flag of its own to know which
                        # baseline to compare this build's own fingerprint
                        # against. Absent for a direct-tracer invocation,
                        # same as the jobserver mode above.
                        with _whole_run_or_none(args.run_dir) as new_run:
                            extract_run(
                                args.project_dir,
                                wrapped_log_path,
                                new_run,
                                log_format="wrapped",
                                interrupted=interrupted or stopped,
                                jobserver=_jobserver_block(report),
                                cache_key_set=cache_key_set,
                                bst_global_options=_bst_global_options(cmd)[0],
                                command_targets=_cmd_targets(cmd),
                                baseline_run_dir=os.environ.get("BGA_BASELINE_RUN_DIR"),
                            )
                    except Exception as exc:
                        print(f"Warning: could not extract a run directory into {args.run_dir}: {exc}", file=sys.stderr)
                        if getattr(exc, "errno", None) in (errno.ENOSPC, errno.EDQUOT):
                            last_short_build_exit, short_book = returncode, True
                    else:
                        print(f"Run directory: {args.run_dir}", file=sys.stderr)
                        # `UX-894`: `graph.json` exists only now, and it
                        # carries the width every element actually resolved
                        # to. Rewritten rather than left for a reader: the
                        # capture is the one moment both documents are in
                        # hand on the machine that produced them.
                        from bga.plane2 import apply_resolved_widths, resolved_widths

                        widths = resolved_widths(os.path.join(args.run_dir, "graph.json"))
                        rewrite = apply_resolved_widths(report, widths)
                        if rewrite and not _report_kept(args.output, report, model, again=True):
                            last_short_build_exit, short_book = returncode, True
            if args.json:
                print(json.dumps(report, indent=2))
            else:
                if model is not None:
                    from .vcpu import wrap

                    print(wrap.banner(model.stamp))
                print(_format_text(report))
                print(f"\nWrapped command exit code: {returncode}")
            # `UX-405`: after the report, on stderr, so it survives a
            # `> report.txt` and is the last thing a terminal shows.
            untraced = format_untraced_build_warning(
                report.get("process_count") or 0, count_build_tasks(wrapped_log_path), report
            )
            if untraced:
                print(untraced, file=sys.stderr)
            # UX-147 item 5: the failing user is told what would answer the
            # question. Only when it was not already asked for, and only on a
            # failure - a working capture does not need advice.
            if returncode != 0 and not diagnostics_path and not interrupted and not stopped:
                print(
                    "\nThe wrapped build failed. If it succeeds under plain `bst` and "
                    "only fails here, re-run with --diagnose: it records what the "
                    "bwrap shim received and exec'd, and the invocation count alone "
                    "separates the three things that produce this.",
                    file=sys.stderr,
                )
            return returncode or int(short_book)
        except EmptyTraceError as empty:
            if model is None:
                raise
            print(
                f"Error: a modelled capture left no START/END lines, so no report was written: {empty}", file=sys.stderr
            )
            return 1
        except KeyboardInterrupt:
            capture_owner.current().mode = capture_owner.HELD
            print(
                format_post_build_interrupt(
                    args.output,
                    wrapped_log_path,
                    args.run_dir,
                    args.project_dir,
                    build_interrupted=interrupted or stopped,
                ),
                file=sys.stderr,
            )
            return _interrupt_status()

    # report
    # UX-38: `run` writes a JSON report and discards the raw log unless --raw-log is passed: detect one and
    # re-render it.
    saved = load_saved_report(args.path)
    if saved is not None:
        # UX-105: the census reads files on disk, so a re-render with a project directory has it too
        if args.project_dir and "static_census" not in saved:
            elements = discover_element_names(args.project_dir)
            if elements:
                saved["static_census"] = census_project(args.project_dir, elements)
        recc_worth.price_from(saved, args.recc_price_from)
        print(json.dumps(saved, indent=2) if args.json else _format_text(saved))
        return 0
    if args.cpu_samples and not os.path.isfile(args.cpu_samples):
        # UX-1681: a mistyped path would drop the CPU windows with no word, unlike the in-job report.
        print(f"Error: CPU samples not found: {args.cpu_samples}", file=sys.stderr)
        return 1
    try:
        report = load_and_summarize(
            args.path,
            project_dir=args.project_dir,
            invocation_log_path=args.invocations,
            plane1_log_path=args.plane1_log,
            cpu_samples_path=args.cpu_samples,
            element_logs_dir=args.element_logs,
        )
    except (FileNotFoundError, TraceError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    recc_worth.price_from(report, args.recc_price_from)
    print(json.dumps(report, indent=2) if args.json else _format_text(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
