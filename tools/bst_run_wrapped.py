#!/usr/bin/env python3
"""Run a real `bst` command and capture its output as a "wrapped"-format
log (`[wrapper][UTC timestamp] LEVEL: <line>` per line, timestamped live
as each line arrives) - the same shape tools/bst_log_to_chrome_trace.py's
wrapped-mode parser expects (see tests/fixtures/synthetic_multi_subproject/
wrapper_log.txt for the reference format).

Why this exists: BuildStream's own `[HH:MM:SS]` per-line elapsed prefix
(consumed by --format raw) is a PER-ACTIVITY duration measured from each
task's own start (confirmed against BuildStream 2.7.0's
_messenger.py:timed_activity - `elapsed = datetime.datetime.now() -
timedata.start_time`, scoped to that one `timed_activity` call), not a
session-wide wall clock. `--format raw`'s parser (bst_log_to_chrome_trace.py
_process_raw_line) treats it as a global offset (`raw_start_time_us +
elapsed_s`), which corrupts cross-task ordering for any real multi-task
build captured to a file and parsed afterward - see
docs/backlog/scenarios/UX-0006-raw-log-timestamp-corruption.md for the full
writeup. `--format wrapped` doesn't have this problem (it anchors on an
externally-supplied absolute timestamp, never on BuildStream's own
elapsed field) - this tool supplies that external timestamp live, one
per line, as the command actually runs, so its extraction is real wall
clock rather than a saved log file's mtime-derived guess.

Usage:
    python3 -m tools.bst_run_wrapped PROJECT_DIR OUTPUT_LOG -- bst --builders 2 build all.bst

A command not starting with `bst` (a wrapper script) runs with a `bst` shim
first on its PATH, which records its first `bst build` the same way (UX-1322).
"""

import argparse
import contextlib
import os
import re
import select
import signal
import stat
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from typing import Optional

from bga import suspend


def _now_str():
    # Matches tests/fixtures/synthetic_multi_subproject/wrapper_log.txt's
    # reference format exactly: "%Y-%m-%d %H:%M:%S,%f" truncated to
    # milliseconds, which is what WrapperTraceConverter.parse_timestamp
    # (strptime "%Y-%m-%d %H:%M:%S,%f") expects.
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S,%f")[:-3]


def signal_build_group(proc, sig) -> None:
    """Send `sig` to the whole process group the build runs in.

    `UX-157`. The build is spawned with `start_new_session=True`, so it
    is not in this process's group and a terminal's Ctrl-C no longer
    reaches it. That is deliberate: `bga` decides when the build is
    interrupted, so it can salvage the trace afterwards rather than
    being torn down alongside it. The cost is that forwarding becomes
    our job, which is what this is.

    Silent on a group that is already gone - a race with the build's own
    exit is the normal case here, not an error.
    """
    with contextlib.suppress(ProcessLookupError, PermissionError, OSError):
        os.killpg(os.getpgid(proc.pid), sig)


# UX-163 item 3: how long to let `bst` stop by itself before escalating.
# 120s was a guess, and round 17 found the cost of getting it wrong: on a
# big element bst's graceful stop can exceed it, SIGTERM then kills it
# before it prints its closing Pipeline Summary, the run loses
# `queue_summary`, and the "N of M scheduled" clause - the most useful
# number - silently disappears from exactly the biggest builds.
SIGINT_GRACE_ENV = "BGA_INTERRUPT_GRACE_SECONDS"
DEFAULT_SIGINT_GRACE = 300.0


def sigint_grace_seconds() -> float:
    """The SIGINT grace window, overridable for a project that needs more."""
    try:
        value = float(os.environ.get(SIGINT_GRACE_ENV, DEFAULT_SIGINT_GRACE))
    except (TypeError, ValueError):
        return DEFAULT_SIGINT_GRACE
    return value if value > 0 else DEFAULT_SIGINT_GRACE


def drain_until_exit(proc, deadline: float, say) -> bool:
    """Read everything the stopping build still writes, until it exits.

    `UX-175`, and the whole reason the grace window is worth anything.
    `UX-163` raised the SIGINT grace to 300s so `bst`'s closing Pipeline
    Summary - the source of every `queue_summary` count - could survive
    an interrupt. It could not: the read loop had already exited, so
    nothing read the child's stdout again and the summary `bst` wrote
    *during* its graceful stop went nowhere. Worse, once the pipe's
    ~64KB buffer filled, the stopping `bst` blocked in `write()` and
    burned the entire grace before the escalation killed it - the grace
    causing the slow path it existed to prevent.

    Raw reads on a non-blocking fd rather than `readline()`: a child
    that writes half a line and then hangs must not be able to hold this
    past the deadline, which is the one thing the escalation is for.
    Whatever Python had already buffered ahead of the interrupt is
    picked up first, so no line the build produced before it is lost.

    Returns True when the process exited before the deadline.
    """
    # `getattr`: a process spawned without `stdout=PIPE` has nothing to
    # drain, and neither does a stand-in for one.
    stream = getattr(proc, "stdout", None)
    if stream is None:
        return _wait_until(proc, deadline)
    fd = stream.fileno()
    try:
        os.set_blocking(fd, False)
        # What the buffered reader read ahead of the last line the loop
        # emitted. `read1` on a non-blocking fd returns it without a
        # syscall when it is there, and `None` rather than blocking when
        # it is not. An unbuffered stream has no `read1` and nothing to
        # hand over.
        read1 = getattr(stream, "read1", None)
        pending = (read1(1 << 20) or b"") if read1 is not None else b""
    except (OSError, ValueError):
        return _wait_until(proc, deadline)

    def flush_lines():
        nonlocal pending
        while b"\n" in pending:
            line, _, pending = pending.partition(b"\n")
            say(line.decode("utf-8", "replace").rstrip("\r"))

    flush_lines()
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            ready, _, _ = select.select([fd], [], [], min(remaining, 0.5))
        except (OSError, ValueError):
            break
        if ready:
            try:
                chunk = os.read(fd, 65536)
            except (BlockingIOError, InterruptedError):
                continue
            except OSError:
                break
            if not chunk:
                break  # EOF: the build closed its output and is on its way out
            pending += chunk
            flush_lines()
            continue
        if proc.poll() is not None:
            # UX-181: one more read before giving up. A tail written in
            # the gap between the select timeout and this poll would
            # otherwise be lost with the build that wrote it.
            try:
                chunk = os.read(fd, 65536)
            except (BlockingIOError, InterruptedError, OSError):
                chunk = b""
            if chunk:
                pending += chunk
                flush_lines()
                continue
            break
    if pending:
        say(pending.decode("utf-8", "replace"))
    return _wait_until(proc, deadline)


#: How long the SIGTERM step waits before the kill step.
TERM_WAIT_S = 30


class _Kept(subprocess.Popen):
    """UX-2220: a build under its keeper, whose kill step is SIGUSR1: the keeper SIGKILLs bst's group and drains it."""

    kill_signal = signal.SIGUSR1


def start_build(launch, keeper=None, env=None, **popen):
    """`launch` in a session of its own. UX-2220: `keeper`, `(wrap, fd)`, runs it under `wrap(launch, fd)`'s argv and
    env, `fd` (the D pipe's write end) passed and closed here."""
    if keeper is None:
        return subprocess.Popen(launch, env=env, start_new_session=True, **popen)
    wrap, fd = keeper
    try:
        argv, extra = wrap(launch, fd)
        return _Kept(
            argv, env={**(os.environ if env is None else env), **extra}, pass_fds=(fd,), start_new_session=True, **popen
        )
    finally:
        os.close(fd)


def _wait_until(proc, deadline: float) -> bool:
    remaining = max(0.0, deadline - time.monotonic())
    try:
        proc.wait(timeout=remaining)
    except subprocess.TimeoutExpired:
        return False
    return True


def shutdown_build_group(proc, emit=None, grace: Optional[float] = None) -> bool:
    """Stop an interrupted build the way a user pressing Ctrl-C expects.

    `UX-157`. SIGINT first, because `bst` handles it properly - it stops
    scheduling, lets running jobs finish or abort, and writes its
    summary, which is what makes the partial Plane 1 log worth having.
    Escalates only if it does not go, and the escalation is to the whole
    group: round 16 observed a `bst` that kept building for hours after
    `bga` died, because nothing had ever addressed anything but the
    direct child.

    Returns True when `bst` stopped on its own, False when it was
    killed. The distinction matters downstream: a killed `bst` never
    printed its closing summary, so the run's `queue_summary` is missing
    rather than absent-by-nature, and a caller that says "N of M
    scheduled" should say why it cannot instead (`UX-163` item 3).
    """

    def say(message):
        if emit is not None:
            emit(message)

    if grace is None:
        grace = sigint_grace_seconds()
    signal_build_group(proc, signal.SIGINT)
    # UX-175: draining *is* the wait. `proc.wait(timeout=grace)` left the
    # pipe unread for the whole window.
    if drain_until_exit(proc, time.monotonic() + grace, say):
        return True
    say(
        f"the build did not stop within {grace:g}s of SIGINT - sending "
        f"SIGTERM. bst's closing summary may be lost; set "
        f"{SIGINT_GRACE_ENV} higher if this project needs longer."
    )
    signal_build_group(proc, signal.SIGTERM)
    try:
        proc.wait(timeout=TERM_WAIT_S)
        return False
    except subprocess.TimeoutExpired:
        say("the build did not stop after SIGTERM - sending SIGKILL")
    signal_build_group(proc, getattr(proc, "kill_signal", signal.SIGKILL))  # UX-2220: a keeper's is SIGUSR1
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        say("the build's process group survived SIGKILL; giving up on it")
    return False


# UX-185: the marker the extractor reads back. A wrapper INFO line
# rather than a side file, so a log a user kept still carries it.
CLOCK_MARKER = "bga-clocks"
CLOCK_RE = re.compile(r"bga-clocks (start|end) wall=([0-9.]+) monotonic=([0-9.]+)")


def _clock_line(which: str, pair: dict) -> str:
    return f"{CLOCK_MARKER} {which} wall={pair['wall']:.6f} monotonic={pair['monotonic']:.6f}"


def read_clock_pairs(log_path: str) -> dict:
    """`{"start": {...}, "end": {...}}` from a wrapped log, best effort.

    Absent from every log written before `UX-185`, and those must keep
    extracting exactly as they did - a capture too old to have looked
    is not a capture that slept.
    """
    pairs = {}
    try:
        with open(log_path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                found = CLOCK_RE.search(line)
                if found:
                    pairs[found.group(1)] = {
                        "wall": float(found.group(2)),
                        "monotonic": float(found.group(3)),
                    }
    except OSError:
        return {}
    return pairs


# UX-870: the `cli` click group's own options in
# `buildstream/_frontend/cli.py` (BuildStream 2.8.0, this box), read off
# the installed package rather than guessed - `-o`/`--option` is the
# only one that takes two values (`click.Tuple([str, str])`); the rest
# below take exactly one; anything else the group defines (`--verbose`,
# `--strict`, `--pull-buildtrees`, ...) is a bare flag, zero.
_BST_GLOBAL_OPTIONS_TWO_VALUES = frozenset({"-o", "--option"})
_BST_GLOBAL_OPTIONS_ONE_VALUE = frozenset(
    {
        "--config",
        "-c",
        "--directory",
        "-C",
        "--on-error",
        "--fetchers",
        "--builders",
        "--pushers",
        "--max-jobs",
        "--network-retries",
        "--error-lines",
        "--message-lines",
        "--log-file",
        "--default-mirror",
        "--cache-buildtrees",
    }
)


def _bst_global_options(cmd: list[str]) -> tuple[list[str], bool]:
    """UX-870: the tokens between `cmd[0]` and the subcommand, each
    consumed by its own arity so a value (`c.yml`, a second `-o` value)
    is never mistaken for the subcommand itself. `(opts, True)` once a
    bare token is reached - the subcommand, discarded here since the
    caller always inserts its own `show`. `(opts, False)` when the whole
    of `cmd[1:]` parses as option-shaped and no subcommand ever turns
    up - the one case this read cannot graft `show` onto at all."""
    opts: list[str] = []
    i, n = 1, len(cmd)
    while i < n:
        tok = cmd[i]
        if not tok.startswith("-"):
            return opts, True
        if tok in _BST_GLOBAL_OPTIONS_TWO_VALUES and i + 3 <= n:
            opts.extend(cmd[i : i + 3])
            i += 3
        elif tok in _BST_GLOBAL_OPTIONS_ONE_VALUE and i + 2 <= n:
            opts.extend(cmd[i : i + 2])
            i += 2
        else:
            opts.append(tok)
            i += 1
    return opts, False


def is_bst_command(cmd) -> bool:
    """`cmd` runs `bst` itself, rather than a wrapper that may (UX-1322)."""
    return bool(cmd) and (cmd[0] == "bst" or cmd[0].endswith("/bst"))


def bst_subcommand(cmd: list[str]) -> Optional[str]:
    """`build` of `bst --on-error continue build t.bst`; `None` when absent."""
    opts, found = _bst_global_options(cmd)
    return cmd[1 + len(opts)] if found else None


# UX-1322: the wrapper sits between bga and the shim, so the channel is the environment.
SHIM_LOG_ENV = "BGA_BST_SHIM_LOG"
SHIM_DIR_ENV = "BGA_BST_SHIM_DIR"
SHIM_INHIBIT_ENV = "BGA_BST_SHIM_INHIBIT"
MORE_BUILDS_NAME = "more-builds.txt"
NO_BST_BUILD_EXIT = 2
WRAPPER_JOBSERVER_REFUSAL = (
    "Error: --jobserver needs the `bst` command itself (`-- bst build TARGET`): it reads the "
    "target before the build, and a wrapper's `bst` argv is only known once it runs. "
    "Nothing was captured."
)


class NoBstBuild(Exception):
    """The wrapper command exited without running `bst build` (UX-1322)."""

    def __init__(self, cmd: list, returncode: int):
        self.returncode = returncode
        super().__init__(
            f"Error: `{' '.join(cmd)}` exited {returncode} without running `bst build`, "
            f"so there was no build to capture. bga records the first `bst build` a "
            f"wrapper runs through `bst` on its PATH."
        )


def _path_without(shim_dir: str, path: Optional[str] = None) -> list[str]:
    shim = os.path.realpath(shim_dir)
    entries = (os.environ.get("PATH", "") if path is None else path).split(os.pathsep)
    return [entry for entry in entries if entry and os.path.realpath(entry) != shim]


def find_real_bst(shim_dir: str, path: Optional[str] = None) -> Optional[str]:
    """The first `bst` on PATH outside `shim_dir` - never the shim itself."""
    for entry in _path_without(shim_dir, path):
        candidate = os.path.join(entry, "bst")
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def write_bst_shim(shim_dir: str) -> str:
    """`<shim_dir>/bst`: this interpreter, importing this copy of this module."""
    package = __package__ or "tools"
    top = sys.modules.get(package.split(".")[0])
    anchor = getattr(top, "__file__", None) or os.path.join(os.path.dirname(os.path.abspath(__file__)), "x")
    root = os.path.dirname(os.path.dirname(os.path.abspath(anchor)))
    path = os.path.join(shim_dir, "bst")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(
            f"#!{sys.executable}\nimport sys\nsys.path.insert(0, {root!r})\n"
            f"from {package}.bst_run_wrapped import shim_main\nsys.exit(shim_main(sys.argv[1:]))\n"
        )
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
    return path


def shim_main(argv: list[str]) -> int:
    """The `bst` a wrapper finds: records its first `build`, passes the rest through."""
    shim_dir = os.environ.get(SHIM_DIR_ENV) or os.path.dirname(os.path.abspath(sys.argv[0]))
    real = find_real_bst(shim_dir)
    if real is None:
        print("bga: no real `bst` on PATH behind bga's own `bst` shim.", file=sys.stderr)
        return 127
    log_path = os.environ.get(SHIM_LOG_ENV)
    if log_path and bst_subcommand(["bst", *argv]) == "build":
        try:
            fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except FileExistsError:
            with open(os.path.join(shim_dir, MORE_BUILDS_NAME), "a", encoding="utf-8") as handle:
                handle.write(" ".join(["bst", *argv]) + "\n")
        else:
            # The recorded argv stays `bst ...`; the launch finds `real` on a PATH without the shim.
            env = dict(os.environ, PATH=os.pathsep.join(_path_without(shim_dir)))
            with os.fdopen(fd, "w", encoding="utf-8") as out_f:
                try:
                    inhibit = bool(os.environ.get(SHIM_INHIBIT_ENV))
                    return run_wrapped(os.getcwd(), ["bst", *argv], out_f, env=env, inhibit=inhibit)
                except KeyboardInterrupt:
                    return 130
    os.execv(real, ["bst", *argv])
    return 127


def run_wrapper_command(project_dir: str, cmd: list, log_path: str, env=None, shim_root: Optional[str] = None) -> int:
    """Run a non-`bst` `cmd` with the `bst` shim first on PATH; its exit code.

    `shim_root`: a directory to hold the shim (the capture's scratch), else a temporary one.
    `SHIM_INHIBIT_ENV` in `env` asks the shim for `run_wrapped(inhibit=True)`.
    Raises `NoBstBuild` when no `bst build` ran, so `log_path` was never written.
    """
    env = dict(os.environ if env is None else env)
    log_path = os.path.abspath(log_path)
    with contextlib.ExitStack() as stack:
        if shim_root is None:
            shim_root = stack.enter_context(tempfile.TemporaryDirectory(prefix="bga-bst-shim-"))
        shim_dir = os.path.abspath(os.path.join(shim_root, "bst-shim"))
        os.makedirs(shim_dir, exist_ok=True)
        write_bst_shim(shim_dir)
        with contextlib.suppress(FileNotFoundError):
            os.remove(log_path)
        env["PATH"] = shim_dir + os.pathsep + env.get("PATH", "")
        env[SHIM_DIR_ENV] = shim_dir
        env[SHIM_LOG_ENV] = log_path
        proc = subprocess.Popen(cmd, cwd=project_dir, env=env, start_new_session=True)
        try:
            returncode = proc.wait()
        except BaseException:
            shutdown_build_group(proc)
            raise
        try:
            with open(os.path.join(shim_dir, MORE_BUILDS_NAME), encoding="utf-8") as handle:
                more = [line.strip() for line in handle if line.strip()]
        except OSError:
            more = []
    if not os.path.exists(log_path):
        raise NoBstBuild(cmd, returncode)
    if more:
        print(
            f"Note: `{' '.join(cmd)}` ran `bst build` {len(more)} more time(s) after the first; "
            f"only the first is captured (not captured: {'; '.join(more)}).",
            file=sys.stderr,
        )
    return returncode


EXEC_LINE_RE = re.compile(r"INFO: Executing command: (.*)$")


def recorded_bst_argv(log_path: str) -> Optional[list[str]]:
    """The `bst` argv a wrapped log's first line recorded, or `None`."""
    try:
        with open(log_path, encoding="utf-8", errors="replace") as handle:
            found = EXEC_LINE_RE.search(handle.readline().rstrip("\n"))
    except OSError:
        return None
    return found.group(1).split() if found else None


class Launched(list):
    """UX-2212: a `bst` argv recorded as itself and started as `launch`; UX-2220: under `keeper`, when one is set."""

    def __init__(self, cmd, launch):
        super().__init__(cmd)
        self.launch = list(launch)
        self.keeper: Optional[tuple] = None


def run_wrapped(project_dir: str, cmd: list, out_f, env=None, inhibit: bool = False) -> int:
    """`env`: UX-24 - when given, replaces the subprocess's own
    environment entirely (matching `subprocess.Popen`'s own semantics),
    instead of always inheriting this process's environment unmodified.
    Needed so `tools/bst_native_build_tracer.py` can capture a real
    wrapped-format Plane 1 log *and* a real Plane 2 native trace from one
    single real `bst build` invocation, at once - the tracer's own PATH-
    shadowing/LD_PRELOAD env vars have to reach the same subprocess this
    function spawns, not a second, separate one. `None` (the default)
    reproduces this function's own prior behavior exactly, unchanged. A `Launched` cmd's `keeper`: `start_build`'s."""
    if not is_bst_command(cmd):
        raise ValueError(f"command must start with 'bst', got: {cmd!r}")

    def emit(line: str):
        out_f.write(f"[wrapper][{_now_str()}] INFO: {line}\n")
        out_f.flush()
        # Also echo live to this process's own stderr - without this, a
        # real build failure is completely silent to whatever's watching
        # this process (e.g. a CI job log), since every line otherwise
        # only ever reaches the log *file* - confirmed via a real CI
        # failure that showed nothing but a bare "exit code 255", making
        # the actual underlying bst error impossible to diagnose from the
        # CI log alone.
        print(line, file=sys.stderr, flush=True)

    emit(f"Executing command: {' '.join(cmd)}")
    # UX-185: both clocks, at both ends. The hook and the spine stamp
    # CLOCK_MONOTONIC, which does not advance while the machine is
    # suspended, and this wrapper stamps wall clock - so the difference
    # between how much of each elapsed *is* how long the machine slept.
    # Emitted into the log rather than kept in memory, because the
    # extractor may run later, from another process, against a log the
    # user kept.
    started = suspend.clocks()
    emit(_clock_line("start", started))

    # UX-185: the inhibitors wrap what is *launched*, not what is
    # recorded. `Executing command:` above stays the real `bst`
    # invocation, because `UX-29` recovers `--max-jobs` from it and a
    # line reading `systemd-inhibit ... bst build` would break that.
    launch = getattr(cmd, "launch", cmd)  # UX-2212: a `Launched` cmd starts as its own argv
    if inhibit:
        notice = suspend.unavailable_notice()
        if notice:
            emit(notice)
        else:
            launch = suspend.inhibit_argv(launch)
            emit(f"Inhibiting sleep for this build: {' '.join(launch[:4])} ...")

    proc = start_build(
        launch,
        getattr(cmd, "keeper", None),  # UX-2220
        cwd=project_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        # UX-175: bytes, not text. The shutdown path has to keep reading
        # this pipe after the read loop has gone, with a deadline it can
        # actually hold, and that means raw reads on the fd - which
        # cannot be mixed with a text wrapper's own decoding buffer.
        # Decoding moves to the one place that emits. Buffering stays
        # default: `readline` still returns as soon as a newline is in
        # the buffer, and unbuffered would read the whole build a byte
        # at a time.
        env=env,
        # UX-157: start_build gives it its own session, hence its own
        # process group, so a `bga` gone never leaves it building unaddressed.
    )
    try:
        for line in proc.stdout:
            emit(line.decode("utf-8", "replace").rstrip("\n").rstrip("\r"))
        proc.wait()
    except BaseException as error:
        # `BaseException`, not `Exception`: `KeyboardInterrupt` is the
        # case this exists for, and it is not an `Exception`. Anything
        # that gets us out of the read loop leaves a build running that
        # nobody is reading from any more, so it is stopped either way.
        emit(f"Stopping the build after {type(error).__name__}")
        # UX-175: the answer is used, not discarded. "Say why the summary
        # is missing instead of just missing it" was UX-163's own wording
        # for this, and it reached the tests and nothing else.
        if not shutdown_build_group(proc, emit=emit):
            emit(
                "bst was escalated before it could print its closing "
                "summary - this run has no queue_summary, so the "
                "built/cached counts are unavailable rather than zero."
            )
        raise

    emit(_clock_line("end", suspend.clocks()))
    emit(f"Return code: {proc.returncode}")
    return proc.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project_dir", help="Path to the BuildStream project directory (cwd for the command).")
    parser.add_argument("output_log", help="Path to write the wrapped-format log to.")
    parser.add_argument(
        "cmd", nargs=argparse.REMAINDER, help="The bst command to run, e.g. -- bst --builders 2 build all.bst."
    )
    args = parser.parse_args()

    cmd = args.cmd
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        parser.error("no command given (pass it after --, e.g. -- bst build all.bst)")

    if not is_bst_command(cmd):
        try:
            return run_wrapper_command(args.project_dir, cmd, args.output_log)
        except NoBstBuild as refusal:
            print(refusal, file=sys.stderr)
            return NO_BST_BUILD_EXIT
    with open(args.output_log, "w", encoding="utf-8") as out_f:
        returncode = run_wrapped(args.project_dir, cmd, out_f)

    return returncode


if __name__ == "__main__":
    sys.exit(main())
