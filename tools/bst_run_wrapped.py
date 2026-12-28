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

HELP = """Run a command and write its output to a log, each line stamped with the time.

BuildStream's own log times each task from that task's start; these stamps are
one clock for the whole build, which `bga extract --format wrapped` needs.

  bga wrap PROJECT_DIR build.log -- bst build TARGET

A command that is a script gets a `bst` shim first on its PATH, so its first
`bst build` is recorded the same way.
"""

import argparse
import contextlib
import errno
import fcntl
import functools
import os
import re
import select
import signal
import stat
import subprocess
import sys
import tempfile
import time
import weakref
import zlib
from datetime import datetime, timezone
from typing import Callable, Optional

from bga import suspend

if __package__:
    from . import capture_folder, capture_owner, process_tree, stdio_sink, stop_looks
else:  # run as a file
    from tools import capture_folder, capture_owner, process_tree, stdio_sink, stop_looks

#: UX-1931: how long an OPEN wait may sleep: a signal another thread took is seen when it ends.
POLL_S = 0.25
_PIECE = select.PIPE_BUF  # a FIFO with room takes this much without blocking
_POPEN = subprocess.Popen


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
    exit is the normal case here, not an error. UX-1931: nor is one whose
    leader was reaped signalled: its number may be another process's by now.
    """
    if getattr(proc, "returncode", None) is not None:
        return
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


def drain_until_exit(proc, deadline: float, say, cut=lambda: False, begun: bytes = b"") -> bool:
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

    `cut()`: a caller's reason to stop waiting (`UX-1931`). `begun`: a
    line the read loop took the start of. Returns True when the process
    exited before the deadline.
    """
    # `getattr`: a process spawned without `stdout=PIPE` has nothing to
    # drain, and neither does a stand-in for one.
    stream = getattr(proc, "stdout", None)
    if stream is None:
        return _wait_until(proc, deadline, cut)
    fd = stream.fileno()
    try:
        os.set_blocking(fd, False)
        # What the buffered reader read ahead of the last line the loop
        # emitted. `read1` on a non-blocking fd returns it without a
        # syscall when it is there, and `None` rather than blocking when
        # it is not. An unbuffered stream has no `read1` and nothing to
        # hand over.
        read1 = getattr(stream, "read1", None)
        pending = begun + ((read1(1 << 20) or b"") if read1 is not None else b"")
    except (OSError, ValueError):
        return _wait_until(proc, deadline, cut)

    def flush_lines():
        nonlocal pending
        while b"\n" in pending:
            line, _, pending = pending.partition(b"\n")
            say(line.decode("utf-8", "replace").rstrip("\r"))

    flush_lines()
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or cut():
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
    return _wait_until(proc, deadline, cut)


#: UX-1931: BuildStream 2.8.2 hangs on a SIGINT that comes within about 0.1 s of its setting its handler.
HEARD_S = 1.0
#: How long the SIGTERM step waits before the kill step.
TERM_WAIT_S = 30
#: And how much longer for a shim still there: its own kill step ends the build, and spares what its script started before it.
SHIM_LEAD_S = 3.0
#: UX-1931: past the keeper's own drain, whose KILL is at 15 s and whose give-up is at 45 s.
KEEPER_WAIT_S = 50
KILL_WAIT_S = 10


class _Kept(subprocess.Popen):
    """UX-2220: a build under its keeper, whose kill step is SIGUSR1: the keeper SIGKILLs bst's group and drains it."""

    kill_signal = signal.SIGUSR1


def start_build(launch, keeper=None, env=None, **popen):
    """`launch` in a session of its own. UX-2220: `keeper`, `(wrap, fd)`, runs it under `wrap(launch, fd)`'s argv and
    env, `fd` (the D pipe's write end) passed and closed here."""
    if keeper is None:
        return process_tree.started(subprocess.Popen, launch, env=env, start_new_session=True, **popen)
    wrap, fd = keeper
    proc = None
    try:
        argv, extra = wrap(launch, fd)
        env = {**(os.environ if env is None else env), **extra}
        # UX-2234: the keeper starts with every signal blocked, so one before its own block waits instead of killing it
        mask = signal.pthread_sigmask(signal.SIG_BLOCK, signal.valid_signals())
        try:
            proc = process_tree.started(_Kept, argv, env=env, pass_fds=(fd,), start_new_session=True, **popen)
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, mask)
        proc.launched = launch  # the keeper's own argv does not show it
        return proc
    except BaseException:  # without an owner a signal that waited raises here, before the caller has `proc` to stop
        if proc is not None:
            shutdown_build_group(proc)
        raise
    finally:
        os.close(fd)


def open_log(path: str, owner):
    """`path` for writing, called held. A FIFO's blocking open waits for its reader deaf to a signal another thread took,
    so it is tried until one is there."""

    def at_once(name, flags) -> int:
        fd = os.open(name, flags | os.O_NONBLOCK, 0o666)
        os.set_blocking(fd, True)
        return fd

    while True:
        owner.opened(time.sleep, 0)  # an earlier signal raises here, with nothing open
        try:
            return open(path, "w", encoding="utf-8", opener=at_once)
        except OSError as error:
            if error.errno != errno.ENXIO or not stat.S_ISFIFO(os.stat(path).st_mode):
                raise
        owner.opened(time.sleep, 0.05)


def wait_open(proc, owner) -> int:
    """`proc.wait()` in sleeps of at most `POLL_S`, the only spans a signal raises in: none cuts the reap itself."""
    if not isinstance(getattr(proc, "pid", None), int) or not hasattr(proc, "poll"):
        return owner.opened(proc.wait)
    fd, poller = None, select.poll()
    with contextlib.suppress(AttributeError, OSError):
        fd = os.pidfd_open(proc.pid)
        poller.register(fd, select.POLLIN)
    try:
        while True:
            if fd is not None:
                owner.opened(poller.poll, POLL_S * 1000)
            else:
                owner.opened(time.sleep, 0.02)
            if (returncode := proc.poll()) is not None:
                return returncode
    finally:
        if fd is not None:
            os.close(fd)


def _wait_until(proc, deadline: float, cut=lambda: False) -> bool:
    while not cut():
        remaining = max(0.0, deadline - time.monotonic())
        try:
            proc.wait(timeout=min(remaining, POLL_S))
            return True
        except subprocess.TimeoutExpired:
            if remaining <= POLL_S:
                return False
    return False


class _Unreaped:
    """UX-1931: a stopping build's process, waited for without the reap: its zombie keeps its number, so the number still
    names its group and its session until `shutdown_build_group` has signalled both for the last time."""

    def __init__(self, proc):
        self.proc, self.pid, self.stdout = proc, proc.pid, proc.stdout

    def poll(self):
        if self.proc.returncode is not None:
            return self.proc.returncode
        try:
            row = os.waitid(os.P_PID, self.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        except ChildProcessError:  # reaped behind Popen's back
            return self.proc.poll()
        return None if row is None else row.si_status

    def wait(self, timeout: float) -> int:
        deadline = time.monotonic() + timeout
        while (status := self.poll()) is None:
            if time.monotonic() >= deadline:
                raise subprocess.TimeoutExpired(self.proc.args, timeout)
            time.sleep(0.02)
        return status


def shutdown_build_group(
    proc,
    emit=None,
    grace: Optional[float] = None,
    rest: Optional[Callable] = None,
    begun: bytes = b"",
) -> bool:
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

    UX-1931: held, so no signal cuts it; the next Ctrl-C or SIGTERM ends the wait under way instead, and no refused
    `emit` does. `rest()`: `proc` is a wrapper, and these are the `(pid, start)` its shims recorded, waited for like
    `proc`: a shell that died of the SIGINT leaves them running. `begun`: `drain_until_exit`'s.
    """

    def say(message):
        if emit is not None:
            with contextlib.suppress(OSError):
                emit(message)

    if grace is None:
        grace = sigint_grace_seconds()
    owner = capture_owner.current()
    with owner.held():
        owner.adopt()
        try:
            with owner.halting():
                stop = _Stop(proc, say, owner, rest)
                why = stop.by_itself(grace, begun)
                if why:
                    stop.escalate(why)
                return not why
        finally:
            if hasattr(proc, "poll") and owner.wrapper is not proc:  # a wrapper's number names its session to the sweep
                proc.poll()


def _to_stderr(line: str) -> None:
    print(line, file=sys.stderr, flush=True)


def _hears_sigint(group: int) -> bool:
    """Whether a process in `group`, which is whom a stop's signal reaches, does not ignore SIGINT."""
    for pid, row in process_tree.scan().items():
        with contextlib.suppress(OSError):
            if not row.dead and os.getpgid(pid) == group and not process_tree.disposes(pid, signal.SIGINT, "SigIgn"):
                return True
    return False


class _Stop:
    """One stop of `proc`; `rest`, `begun`: `shutdown_build_group`'s."""

    def __init__(self, proc, say, owner, rest):
        self.proc, self.say, self.owner, self.rest = proc, say, owner, rest
        self.waited = _Unreaped(proc) if isinstance(proc, _POPEN) else proc
        self.kept = hasattr(proc, "kill_signal")  # under its keeper
        self.sig = signal.SIGINT
        self.group: Optional[int] = self._leads()
        self.told: set = set()  # the recorded builds this stage's signal went to
        self.asked: set = set()  # the captures inside this one it went to
        self.deaf: dict = {}  # each that ignored it, and when it was first seen not to
        self.unheard: Optional[float] = None  # since when `abandoned` found nothing that hears
        self.by_path: set = set()  # each `bst` no shim records that does not hear this stage's signal: `look`
        self.apart: set = set()  # those of `by_path` the script runs in a group of their own
        self.stays: set = set()  # each the script runs by its path and is waited for, though its shell dies
        self.halting: set = set()  # each that had stopped a job of its own at the last `watch`: it asks
        self.wrappers: set = set()  # each seen with another `bst` below it: `wraps`
        self.answered: set = set()  # each of those told that nobody is there
        self.cut: set = set()  # each that got a SIGTERM alone, its terminal gone
        self.there: set = set()  # each `bst` a script ran by its path when the SIGINT came: a later one is a cleanup's
        self.watched_at = -POLL_S
        self.quiet = stop_looks.Quiet()  # of the `bst` this process stops
        self.sent_at, self.hung = float("inf"), False

    def _leads(self) -> Optional[int]:
        return self.proc.pid if getattr(self.proc, "returncode", None) is None else None

    def running(self) -> list:
        return [] if self.rest is None else [row for row in self.rest() if process_tree.alive(row)]

    def waited_for(self) -> list:
        """The builds a script's end does not end: the recorded ones, and each `bst` by its path."""
        return self.running() + [row for row in self.stays if self.stops(row)]

    def stops(self, member: tuple) -> bool:
        """Whether `member` runs and may have heard the signal: neither stopped, nor deaf to it as while it loads."""
        return process_tree.answers(member) and not process_tree.disposes(member[0], signal.SIGINT, "SigIgn")

    def told_late(self) -> list:
        """Whom `tell` looks after: the recorded builds and each `bst` a script runs by its path, or the direct one, which
        may still load as they may."""
        if self.group is None or not isinstance(self.proc, _POPEN):
            return self.running()
        if self.rest is None and not self.kept:
            return [row for row in [process_tree.identity(self.group)] if row is not None]
        recorded = self.running()
        self.by_path.difference_update(recorded)
        self.apart.difference_update(recorded)
        self.stays.difference_update(recorded)
        return recorded + [row for row in self.by_path if process_tree.alive(row)]

    def is_bst(self, pid: int) -> bool:
        """By its path; under the keeper by the arguments that was given, which what it adopts does not have."""
        if self.kept:
            given = [os.fsencode(word) for word in getattr(self.proc, "launched", ())][1:]
            return bool(given) and process_tree.words(pid)[-len(given) :] == given
        return process_tree.runs(pid, "/bst")

    @staticmethod
    def builds(pid: int) -> bool:
        """Whether the `bst` script `pid` runs is a `bst build`."""
        given = [os.fsdecode(word) for word in process_tree.words(pid)]
        at = next((at for at, word in enumerate(given[:3]) if word.endswith("/bst")), 0)
        return bst_subcommand(given[at:]) == "build"

    def look(self) -> None:
        """Just before the stage's signal: each `bst` by its path that ignores it for now, in the script's group or below the
        keeper; at SIGINT each `bst build` in a group of its own too (`timeout`, `set -m`), which that signal does not reach.
        None at a Ctrl-C with either output on a terminal: a script may join its two, and on one a SIGINT is a question, and
        one more its answer, which is for who is there."""
        self.by_path, self.apart, self.stays, self.halting, self.watched_at = set(), set(), set(), set(), -POLL_S
        self.watch()
        if self.rest is None and not self.kept or self.group is None:
            return
        if self.rest is not None and not self.unattended() and (stdio_sink.is_terminal(1) or stdio_sink.is_terminal(2)):
            return
        for pid, row in process_tree.scan().items():
            if row.dead or self.group != (row.ppid if self.kept else row.sid) or not self.is_bst(pid):
                continue
            with contextlib.suppress(OSError):
                same, member = self.kept or os.getpgid(pid) == self.group, {(pid, row.start)}
                builds = not self.kept and self.sig == signal.SIGINT and self.builds(pid)
                self.stays |= member if builds else set()
                self.apart |= member if builds and not same else set()
                self.by_path |= member if same and process_tree.disposes(pid, self.sig, "SigIgn") else set()
        self.by_path |= self.apart

    def watch(self) -> None:
        """The jobs a `bst` a script runs by its path has stopped, to ask what next: each leads a session of its own, and once
        that `bst` is dead nothing says whose they were, nor continues them. The sweep ends them. Where nobody is there to
        answer, a second SIGINT does, once: it ends the build with its summary, and a SIGTERM without."""
        if self.rest is None or self.group is None or time.monotonic() - self.watched_at < POLL_S:
            return
        self.watched_at = time.monotonic()
        with contextlib.suppress(OSError):
            rows = process_tree.scan()
            found = {pid for pid, row in rows.items() if row.sid == self.group and not row.dead and self.is_bst(pid)}
            found = {pid for pid in found if not self.wraps(rows, (pid, rows[pid].start))}
            halted = {one for pid in found for one in process_tree.below(rows, pid) if rows[one].state == "T"}
            halting = {(pid, rows[pid].start) for pid in found.intersection(rows[one].ppid for one in halted)}
            halted.update(*(process_tree.below(rows, pid) for pid in halted))
            self.owner.late |= process_tree.living(rows, halted, self.owner.known)
            for member in (halting & self.halting) - self.answered if self.unattended() else ():
                if self.sig == signal.SIGINT and not process_tree.disposes(member[0], signal.SIGINT, "SigBlk"):
                    self.answered.add(member)
                    process_tree.send(member, signal.SIGINT)
            self.halting = halting
            if self.sent_at == float("inf"):  # just before the signal
                self.there = self.unshimmed(rows, found)
            for member in (self.unshimmed(rows, found) & self.there) - self.cut if self.sig == signal.SIGINT else ():
                heard = self.sent_at + (1 + (member in self.apart)) * HEARD_S  # `not_yet` tells it that late
                asked = "--no-interactive" not in self.words(member[0])  # it failed there, and waits for its jobs
                if asked and time.monotonic() >= heard and stop_looks.lost_its_terminal(member[0]):
                    self.cut.add(member)
                    process_tree.send(member, signal.SIGTERM)

    @staticmethod
    def words(pid: int) -> list:
        return [os.fsdecode(word) for word in process_tree.words(pid)]

    def unshimmed(self, rows: dict, found: set) -> set:
        """Those of `found`, each a `bst` in the script's session, that no shim looks after."""
        shims = {pid for pid in found if process_tree.runs(pid, SHIM_SCRIPT)}
        below = shims.union(*(process_tree.below(rows, pid) for pid in shims))
        return {(pid, rows[pid].start) for pid in found - below}

    def stuck(self) -> bool:
        """Whether the `bst build` that this process stops has done nothing for `QUIET_S`, and waits for no answer. A shim
        and a capture inside this one judge their own."""
        if self.hung or not self.quiet.due() or self.group is None or self.sig != signal.SIGINT:
            return self.hung
        with contextlib.suppress(OSError):
            rows = process_tree.scan()
            if self.rest is not None:
                found = {
                    pid for pid, row in rows.items() if row.sid == self.group and not row.dead and self.is_bst(pid)
                }
                found = {
                    pid for pid, start in self.unshimmed(rows, found) & self.there if not self.wraps(rows, (pid, start))
                }
                found = set() if self.running() or self.owner.inner() else {pid for pid in found if self.builds(pid)}
            elif (
                bst_subcommand(getattr(self.proc, "launched", None) or getattr(self.proc, "args", None) or [])
                == "build"
            ):
                found = {pid for pid in process_tree.below(rows, self.group) | {self.group} if self.is_bst(pid)}
            else:
                found = set()
            if self.unattended() or not any(map(stop_looks.may_ask, found)):
                below = found.union(*(process_tree.below(rows, pid) for pid in found))
                self.hung = self.quiet.look(process_tree.living(rows, below))
        return self.hung

    def unattended(self) -> bool:
        """Whether nobody is there to answer a question: a signal came that is no Ctrl-C, or a terminal of ours is gone, which
        a capture around this one passes on as a SIGINT."""
        return any(sig != signal.SIGINT for sig in self.owner.seen) or bool(stop_looks.gone_terminals())

    def unanswerable(self) -> bool:
        """A `bst` on a terminal of ours answers SIGINT with a question, its jobs stopped: only a Ctrl-C has someone there
        to answer it. It asks when stdout and stderr are terminals, whatever stdin is, and not under --no-interactive."""
        if getattr(self.proc, "stdout", None) is not None or self.rest is not None or self.owner.first is None:
            return False
        argv = getattr(self.proc, "launched", None) or getattr(self.proc, "args", None) or ()
        asks = "--no-interactive" not in argv and stdio_sink.is_terminal(1) and stdio_sink.is_terminal(2)
        return asks and self.unattended()

    def signal(self, sig) -> None:
        """A stage's signal to the group and to the recorded builds."""
        self.sig, self.told, self.asked = sig, set(), set()
        self.group = self._leads()  # whom that reaches
        self.look()
        self.deaf = {row: None for row in self.told_late() if process_tree.disposes(row[0], sig, "SigIgn")}
        self.deaf.update((row, self.deaf.get(row)) for row in self.apart)  # its script may tell it: that comes first
        starting = None
        if self.rest is not None and self.group is not None and sig == signal.SIGINT:
            with contextlib.suppress(OSError):  # no descriptor is free: the signal matters more than who misses it
                starting = stop_looks.Starting(self.group)
        if starting is None:
            signal_build_group(self.proc, sig)
            self.tell()
        else:
            starting.sent(sig)
            self.tell()
            for member in starting.lost():  # a `bst build` has begun nothing yet, and may hang on a SIGINT as it loads
                process_tree.send(member, signal.SIGTERM if self.is_bst(member[0]) and self.builds(member[0]) else sig)
        self.sent_at = time.monotonic()

    def tell(self) -> None:
        """The stage's signal once to each recorded build, a late one too, to its whole group when it leads one; to a `bst`
        by its path alone, for a script's other steps may share its group. Not to one the group's signal reached, nor at
        SIGINT to one whose own shim passes it on: two would cost `bst` its summary."""
        rows, sig = self.told_late(), self.sig
        self.wake(rows)
        recorded = {row[0] for row in rows if row not in self.by_path}  # a wrapper of `bst`'s name passes nothing on
        shims = {pid for pid in recorded if sig == signal.SIGINT and process_tree.disposes(pid, sig, "SigCgt")}
        for member in [row for row in rows if row not in self.told]:
            with contextlib.suppress(OSError):
                group = os.getpgid(member[0])
                if self.not_yet(member):
                    continue
                self.told.add(member)
                reached = group == self.group and member not in self.deaf
                inner = self.inner(member[0])
                if inner is not None and inner not in rows:
                    self.ask(inner)
                    continue
                if reached or process_tree.parent(member[0]) in shims or not process_tree.alive(member):
                    continue
                if group == member[0] and member not in self.by_path:
                    os.killpg(group, sig)
                else:
                    process_tree.send(member, sig)
        if self.rest is not None:
            self.ask_each(rows)

    def not_yet(self, member: tuple) -> bool:
        """While `member` ignores the signal, as `bst build &` in a script does until it sets its handler, and for `HEARD_S`
        more. In a group of its own: while it blocks SIGINT, as `bst` does from its first on, for then its script told it, and
        for a moment as it loads; and one that only wraps the `bst` below it."""
        if process_tree.disposes(member[0], self.sig, "SigIgn"):
            self.deaf[member] = None
            return True
        if member in self.deaf:
            self.deaf[member] = self.deaf[member] or time.monotonic()
            if time.monotonic() - self.deaf[member] < HEARD_S:
                return True
        if member not in self.apart:
            return False
        return process_tree.disposes(member[0], self.sig, "SigBlk") or self.wraps(process_tree.scan(), member)

    def wraps(self, rows: dict, member: tuple) -> bool:
        """Whether another `bst` runs or ran below `member`, a wrapper of its name; a fork of itself has its very words."""
        if member not in self.wrappers:
            mine = process_tree.words(member[0])
            inner = [pid for pid in process_tree.below(rows, member[0]) if self.is_bst(pid)]
            self.wrappers |= {member} if any(process_tree.words(pid) not in ([], mine) for pid in inner) else set()
        return member in self.wrappers

    def wake(self, rows: list) -> None:
        """A stopped shim is continued: it alone reads its `bst`, which hangs on a SIGINT when nobody does."""
        for member in rows if self.rest is not None else ():
            if process_tree.state(member) == "T" and process_tree.runs(member[0], SHIM_SCRIPT):
                process_tree.send(member, signal.SIGCONT)

    def abandoned(self) -> bool:
        """Whether, for `HEARD_S`, all that is left has been captures inside this one that wait for a script in whose group,
        which their signal goes to, nothing hears SIGINT, as `bga capture run ... &` starts one: left to the sweep."""
        inner = [(session, capture) for session, capture in self.owner.inner() if process_tree.answers(capture)]
        left = {capture for _session, capture in inner}
        deaf = self.sig == signal.SIGINT and not self.waited_for()
        deaf = deaf and all(one in left for one in self.asked if process_tree.answers(one))
        # past its script a capture writes its report
        deaf = deaf and all(process_tree.alive(session) for session, _capture in inner)
        deaf = deaf and not any(map(_hears_sigint, [session[0] for session, _capture in inner]))
        self.unheard = (self.unheard or time.monotonic()) if deaf else None
        return self.unheard is not None and time.monotonic() - self.unheard >= HEARD_S

    def ask_each(self, rows: list) -> None:
        """Each live capture inside this one: before its `bst build` too, or over a `bst` no shim records."""
        for _session, capture in self.owner.inner():
            inner = self.inner(capture[0]) or capture
            if inner not in rows and process_tree.alive(inner):
                self.ask(inner)

    def ask(self, inner: tuple) -> None:
        """This stage's signal once to a capture inside this one, unless the group's reached it: SIGTERM to one that
        ignores SIGINT, as `bga capture run ... &` in a script does; it stops its build as at a SIGINT."""
        with contextlib.suppress(OSError):
            deaf = process_tree.disposes(inner[0], self.sig, "SigIgn")
            if inner not in self.asked and (deaf or os.getpgid(inner[0]) != self.group):
                process_tree.send(inner, signal.SIGTERM if deaf else self.sig)
        self.asked.add(inner)

    @staticmethod
    def inner(pid: int) -> Optional[tuple]:
        """The outermost capture inside ours that has `pid` for its `bst` too (UX-2531) and passes a SIGINT on to it."""
        found, below = None, pid
        while below:
            below = process_tree.ancestor(below, LOGGED_ENV)[0] or process_tree.ancestor(below, CAPTURE_ENV)[0]
            if below == os.getpid():
                break
            found = below or found
        catches = found and any(process_tree.disposes(found, sig, "SigCgt") for sig in (signal.SIGINT, signal.SIGTERM))
        member = process_tree.identity(found) if found and catches else None
        return member if member and process_tree.answers(member) else None

    def ended(self, deadline: float, begun: bytes = b"", hopeless=lambda: False) -> bool:
        """Whether the build ended before `deadline` or the next counted signal, which this then has acted on."""
        asked = self.owner.delivered  # state, not an event: every loop below reads the same answer

        def cut() -> bool:
            self.owner.reap()
            self.watch()
            self.tell()
            return self.owner.presses > asked or hopeless()

        done = drain_until_exit(self.waited, deadline, self.say, cut, begun)
        # the shell is gone, the shim it started is still stopping bst, or a capture inside this one its own
        while done and (self.waited_for() or any(map(process_tree.answers, self.asked))) and not self.abandoned():
            done = not cut() and time.monotonic() < deadline
            time.sleep(0.05)
        self.owner.delivered = self.owner.presses
        return done

    def tree(self, rows: dict) -> set:
        """The build's processes: `proc`'s session and each recorded build's tree and session; of a direct `bst` its
        whole tree too, and what this process adopted since the first signal, never what it had before the run."""
        proc, owner = self.proc, self.owner
        leader = proc.pid if getattr(proc, "returncode", None) is None else None
        found = process_tree.of_build(rows, leader, () if self.rest is None else self.rest())
        if self.rest is None and leader is not None:
            found |= process_tree.below(rows, leader)
        if self.rest is None and owner.process:
            found |= process_tree.below(rows, os.getpid(), owner.known)
        return process_tree.living(rows, found, owner.known)

    def by_itself(self, grace: float, begun: bytes) -> str:
        """SIGINT and the grace: "" once the build stopped in it, else why the SIGTERM is next. Said after that signal: a line
        may wait `STALL_S` for a reader, and a capture around this one or inside it counts from the lapse."""
        if self.unanswerable():
            return "nobody is left to answer bst's prompt: sending SIGTERM, not SIGINT"
        if self.owner.first is not None:
            self.say(
                f"waiting up to {grace:g}s for the build to stop and print its summary; interrupt again to end the wait"
            )
        self.signal(signal.SIGINT)
        # UX-175: draining *is* the wait. `proc.wait(timeout=grace)` left the
        # pipe unread for the whole window.
        began = time.monotonic()
        if self.ended(began + grace, begun, lambda: self.unanswerable() or self.stuck()):
            return ""
        took = time.monotonic() - began
        if took >= grace or self.hung:  # so did that of a capture around this one: its SIGTERM is no second Ctrl-C
            self.owner.lapsed_at = time.monotonic()
            self.owner.delivered = self.owner.presses  # nor is one that came just before that line
        if self.hung:
            return (
                f"bst is stuck: {took:.0f}s after SIGINT, it has done nothing for {stop_looks.QUIET_S}s - sending SIGTERM. "
                f"Its closing summary is lost"
            )
        why = f"the build did not stop within {grace:g}s of SIGINT"
        return (
            f"{why if took >= grace else f'interrupted again after {took:.0f}s'} - sending "
            f"SIGTERM. bst's closing summary may be lost; set "
            f"{SIGINT_GRACE_ENV} higher if this project needs longer."
        )

    def escalate(self, why: str) -> None:
        """SIGTERM, then the kill step."""
        self.signal(signal.SIGTERM)
        self.say(why)
        ended = self.ended(time.monotonic() + TERM_WAIT_S + (SHIM_LEAD_S if self.running() else 0))
        kill_signal = getattr(self.proc, "kill_signal", None)
        if not ended:
            self.say("the build did not stop after SIGTERM - sending SIGKILL")
        if not ended and kill_signal is not None:  # UX-2220: a keeper's is SIGUSR1, and it ends bst's tree itself
            signal_build_group(self.proc, kill_signal)
            ended = _wait_until(self.waited, time.monotonic() + KEEPER_WAIT_S, self.owner.reap)
        if not ended:
            process_tree.kill(self.tree)
            signal_build_group(self.proc, signal.SIGKILL)
            if not _wait_until(self.waited, time.monotonic() + KILL_WAIT_S, self.owner.reap):
                self.say("the build's process group survived SIGKILL; giving up on it")
        elif not self.owner.process:  # no sweep follows: what left bst's group and outlived it goes here
            with contextlib.suppress(OSError):
                process_tree.end(self.tree, told=False)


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


MORE_BUILDS_NAME = "more-builds.txt"
LOG_WHOLE_NAME = "log-whole"  # there until the shim's log is refused, then renamed to one of these and its errno
LOG_STOPPED_NAME, LOG_SHORT_NAME = "log-stopped-", "log-short-"
#: UX-2803: the first is renamed by the shim that starts a build, or passes a second one through, or gives up.
UNBEGUN_NAME, BEGUN_NAME, GIVEN_UP_NAME = "no-build-yet", "build-begun", "given-up-"
RECORDER_NAME = "recorder"  # UX-2683: one byte, and the lock of the shim that records
#: That byte, written over in place: a full disk does not refuse it. `READ`: its `bst` has ended and all it wrote is in the log.
NOBODY, HOLDS, READ, OVER = b"-", b"h", b"r", b"o"
RECORDED_ENV = "BGA_BST_RECORDED"  # as SHIM_MARK_ENV, without a pid: on the one `bst` that shim starts
DYING_S = 1.0  # how long after the script's end a killed shim may still look alive: 1 ms on an idle host
SHIM_SCRIPT = "/bst-shim/bst"
SHIMS_NAME = "shims.txt"  # UX-1931: `pid start` of each `bst` a shim ran, and of the recording shim
SHIM_MARK_ENV = "BGA_BST_SHIM_RAN"  # and a number for each shim: see `_mark`
#: UX-2531: the pid of the process that logs this `bst` and passes a SIGINT on to it: another capture's shim, maybe.
LOGGED_ENV = "BGA_BST_LOGGED_BY"
CAPTURE_ENV = "BGA_CAPTURED_BY"  # on a wrapper script: the pid of its capture, and the directory of that one's records
SESSIONS_NAME = "sessions.txt"  # `pid start` of each session a capture inside this one started, and that capture's
SHIM_PROBE = "--bga-shim-runs"  # the shim's one argument that starts nothing
PROBE_S = 30
STOPPING_NAME = "stopping"  # made before the shims' records are read; a shim records itself, then looks for it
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


class ShimWillNotRun(NoBstBuild):
    """The OS refuses to run the shim, so the wrapper would find the real `bst` past it, unrecorded (UX-2554)."""

    def __init__(self, shim_dir: str, why: str, temporary: bool):
        self.returncode = NO_BST_BUILD_EXIT
        where = f"the temp dir {tempfile.gettempdir()}" if temporary else shim_dir
        what, remedy = f"bga's own `bst` in {where} does not run ({why})", ""
        if why == os.strerror(errno.EACCES):
            what, remedy = f"nothing runs from {where} ({why})", "Point TMPDIR at" if temporary else "bga needs"
            remedy += " a directory on a mount with exec. "
        Exception.__init__(
            self,
            f"Error: {what}, so the wrapper would pass it over and the build would not be recorded. {remedy}"
            "No command was started.",
        )


class LogIsNoFile(NoBstBuild):
    """UX-3022: what stands at the log's path is no regular file, and a script's log is made anew there."""

    def __init__(self, path: str, what: str):
        self.returncode = NO_BST_BUILD_EXIT
        Exception.__init__(
            self,
            f"Error: {path} is {what}, and the log of a build that a script runs needs a path of its own: name a "
            "regular file or a new one. No command was started.",
        )


#: What a path that is no regular file is, for a reader.
_KINDS = ((stat.S_ISDIR, "a directory"), (stat.S_ISFIFO, "a FIFO"), (stat.S_ISSOCK, "a socket"))


def refuse_no_file(path: str) -> None:
    """UX-3022: raise `LogIsNoFile` when something other than a regular file is at `path`, or where a link there leads."""
    try:
        mode = os.stat(path).st_mode
    except OSError:  # nothing is there, or a link that leads nowhere
        return
    if not stat.S_ISREG(mode):
        raise LogIsNoFile(path, next((what for is_it, what in _KINDS if is_it(mode)), "a device"))


def _made_anew(log_path: str) -> None:
    """No earlier log at `log_path`. UX-3800: `/dev/stdout` stays, for it is the machine's and its file the caller's."""
    if not capture_folder.is_callers(log_path):
        with contextlib.suppress(FileNotFoundError):
            os.remove(log_path)


def _mark(shim_dir: str, name: str = SHIM_MARK_ENV) -> str:
    """`NAME=directory`, in the environment of each `bst` a shim starts, before that shim's pid. A name for each shim: the
    `bst` of a capture inside a capture carries both (UX-2531)."""
    return f"{name}_{zlib.crc32(os.fsencode(shim_dir)):08x}={shim_dir}"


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


def write_bst_shim(shim_dir: str, log_path: Optional[str] = None, inhibit: bool = False) -> str:
    """`<shim_dir>/bst`: this interpreter, importing this copy of this module. What it does is written in it: another
    capture's shim may be on the same PATH, and an environment would tell both the same (UX-2531)."""
    package = __package__ or "tools"
    top = sys.modules.get(package.split(".")[0])
    anchor = getattr(top, "__file__", None) or os.path.join(os.path.dirname(os.path.abspath(__file__)), "x")
    root = os.path.dirname(os.path.dirname(os.path.abspath(anchor)))
    path = os.path.join(shim_dir, "bst")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(
            f"#!{sys.executable}\nimport sys\nif sys.argv[1:] == [{SHIM_PROBE!r}]:\n    sys.exit(0)\n"
            f"sys.path.insert(0, {root!r})\nfrom {package}.bst_run_wrapped import shim_main\n"
            f"sys.exit(shim_main(sys.argv[1:], {shim_dir!r}, {log_path!r}, {inhibit!r}))\n"
        )
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
    return path


def _why_it_will_not_run(shim: str, owner) -> str:
    """'' when the shim runs, else the reason: a shell passes over one it may not run, and finds the real `bst`."""
    quiet = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    try:
        proc = process_tree.started(subprocess.Popen, [shim, SHIM_PROBE], start_new_session=True, **quiet)
    except OSError as error:
        return error.strerror or str(error)
    deadline = time.monotonic() + PROBE_S
    try:
        while proc.poll() is None and time.monotonic() < deadline:
            owner.opened(time.sleep, 0.01)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    if proc.returncode == -signal.SIGKILL:
        return f"it did not answer in {PROBE_S}s"
    return f"exit {proc.returncode}" if proc.returncode else ""


def _record_pid(path: str, *pids: int) -> None:
    with contextlib.suppress(OSError):  # a full scratch disk is no reason to run no `bst`
        members = [process_tree.identity(pid) for pid in pids]
        if all(members):
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(" ".join(f"{pid} {start}" for pid, start in filter(None, members)) + "\n")


def tell_the_captures_around(proc) -> None:
    """Record the session `proc` leads with each capture around this one: that one ends it when this one was killed first,
    maybe with the session stopped by it (`process_tree.kill`)."""
    at: Optional[int] = os.getpid()
    while at:
        at, records = process_tree.ancestor(at, CAPTURE_ENV)
        if at:
            _record_pid(os.path.join(records, SESSIONS_NAME), proc.pid, os.getpid())


def _recorded(path: str) -> list[tuple]:
    """Each recorded `(pid, start)`, running or not; a reused pid has another start time."""
    return [(row[0], row[1]) for row in _record_rows(path, 2)]


def _recorded_sessions(path: str) -> list[tuple]:
    """Each `(session's leader, capture that started it)`, members both."""
    return [((row[0], row[1]), (row[2], row[3])) for row in _record_rows(path, 4)]


def _record_rows(path: str, width: int) -> list[list[int]]:
    """The whole lines of `width` numbers: one a full disk cut short runs into the next, and costs no other."""
    try:
        with open(path, encoding="utf-8") as handle:
            rows = [line.split() for line in handle if line.endswith("\n")]
    except (OSError, ValueError):
        return []
    return [[int(word) for word in row] for row in rows if len(row) == width and all(map(str.isdigit, row))]


def _stopping(shim_dir: str) -> bool:
    """Whether the capture that wrote this shim stops, or is over and its scratch gone."""
    return os.path.exists(os.path.join(shim_dir, STOPPING_NAME)) or not os.path.isdir(shim_dir)


def _in_two_captures() -> bool:
    """Whether this shim is the `bst` of a capture in a script, or its own capture runs inside another."""
    ours = process_tree.ancestor(os.getpid(), CAPTURE_ENV)[0]
    around = process_tree.ancestor(ours, CAPTURE_ENV)[0] if ours else None
    return bool(around or process_tree.ancestor(os.getpid(), LOGGED_ENV)[0])


def shim_main(argv: list[str], shim_dir: str, log_path: Optional[str] = None, inhibit: bool = False) -> int:
    """The `bst` a wrapper finds: records its first `build`, passes the rest through. The next `bst` on PATH may be the
    shim of a capture around this one: this shim's directory leaves PATH first, so none is met twice (UX-2531)."""
    real = find_real_bst(shim_dir)
    if real is None:
        print("bga: no real `bst` on PATH behind bga's own `bst` shim.", file=sys.stderr)
        return 127
    os.environ["PATH"] = os.pathsep.join(_path_without(shim_dir))
    _record_pid(os.path.join(shim_dir, SHIMS_NAME), os.getpid())  # the pid and its start time survive the execv
    if _stopping(shim_dir):  # after the record: the stop sees that, or this sees the stop
        print(f"bga: the capture is stopping, so `bst {' '.join(argv)}` was not started.", file=sys.stderr)
        return 128 + signal.SIGINT
    name, _, value = _mark(shim_dir).partition("=")
    os.environ[name] = f"{value}:{os.getpid()}"  # an execv keeps the pid
    if log_path and bst_subcommand(["bst", *argv]) == "build":
        try:
            fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except FileExistsError:
            _mark_begun(shim_dir)
            try:
                with open(os.path.join(shim_dir, MORE_BUILDS_NAME), "a", encoding="utf-8") as handle:
                    handle.write(" ".join(["bst", *argv]) + "\n")
            except OSError as error:  # a full disk is no reason to run no `bst`
                with contextlib.suppress(OSError):
                    _to_stderr(f"bga: `bst {' '.join(argv)}` runs and is not captured ({error.strerror}).")
        except OSError as error:  # no log to open, and so no build
            _mark_refused(os.path.join(shim_dir, LOG_WHOLE_NAME), error)
            with contextlib.suppress(OSError):
                _to_stderr(f"bga: `bst {' '.join(argv)}` was not started: its log was refused ({error.strerror}).")
            return 1
        else:
            name, _, value = _mark(shim_dir, RECORDED_ENV).partition("=")
            os.environ[name] = value
            behind = signal.getsignal(signal.SIGINT) == signal.SIG_IGN
            # inside two captures each stop asks the next; under one, that tells `bst` itself, once it has heard for a while
            if behind and _in_two_captures():
                signal.signal(signal.SIGINT, signal.default_int_handler)
            return capture_owner.entry(lambda: _record_build(argv, shim_dir, fd, inhibit), process=True, dies=True)
    os.execv(real, ["bst", *argv])
    return 127


def _mark_begun(shim_dir: str) -> None:
    """By a rename, which a full disk takes; of the mark another shim gave up too, whose log this build is not in."""
    with contextlib.suppress(OSError):
        for name in os.listdir(shim_dir):
            if name == UNBEGUN_NAME or name.startswith(GIVEN_UP_NAME):
                os.rename(os.path.join(shim_dir, name), os.path.join(shim_dir, BEGUN_NAME))


def _give_up(shim_dir: str, log_fd: int) -> None:
    """UX-2803: no `bst` was started, and the shim alone knows: the mark names its log as it leaves it, if none wrote in it."""
    with contextlib.suppress(OSError):
        if os.fstat(log_fd).st_size == os.lseek(log_fd, 0, os.SEEK_CUR):
            left = os.path.join(shim_dir, GIVEN_UP_NAME + _as_left(os.fstat(log_fd)))
            os.rename(os.path.join(shim_dir, UNBEGUN_NAME), left)


def _as_left(row: os.stat_result) -> str:
    return f"{row.st_dev}-{row.st_ino}-{row.st_size}-{row.st_mtime_ns}"


def _may_have_begun(shim_dir: str, log_path: str) -> bool:
    """Any log is a build's, whoever wrote it, but the one a shim gave up, if it is still as that shim left it."""
    try:
        given_up = os.path.exists(os.path.join(shim_dir, GIVEN_UP_NAME + _as_left(os.lstat(log_path))))
    except OSError:
        given_up = True  # there is none
    return os.path.exists(os.path.join(shim_dir, BEGUN_NAME)) or not given_up


def _clear_given_up(shim_dir: str, log_path: str) -> None:
    """After an interrupt nothing is left behind."""
    if not _may_have_begun(shim_dir, log_path):
        with contextlib.suppress(OSError):
            os.remove(log_path)


def _mark_refused(whole: Optional[str], error: OSError, stopped: bool = True) -> None:
    """UX-2682: told at once, so a signal or a kill cannot lose it, and by a rename, which a full disk takes."""
    if whole:
        told = os.path.join(os.path.dirname(whole), f"{LOG_STOPPED_NAME}{error.errno}")
        with contextlib.suppress(OSError):
            os.rename(whole, told)
        if not stopped:
            with contextlib.suppress(OSError):
                os.rename(told, os.path.join(os.path.dirname(whole), f"{LOG_SHORT_NAME}{error.errno}"))


def _holds(shim_dir: str) -> Optional[int]:
    """This shim records the build: a lock says so for as long as it lives, whatever ends it and whichever pid namespace it
    is in. Its descriptor; None where either is refused, and then nobody takes this shim for a dead one."""
    with contextlib.suppress(OSError):
        fd = os.open(os.path.join(shim_dir, RECORDER_NAME), os.O_RDWR)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.pwrite(fd, HOLDS, 0)
        return fd
    return None


def _says(held: int, word: bytes) -> None:
    with contextlib.suppress(OSError):
        os.pwrite(held, word, 0)


class _Recorder:
    """The capture's view of the shim that records its build, by one descriptor that is opened before any is short."""

    def __init__(self, shim_dir: str, log_path: str):
        self.mark, self.log_path, self.fd = _mark(shim_dir, RECORDED_ENV), log_path, -1
        self.hastened = False
        with contextlib.suppress(OSError):
            self.fd = os.open(os.path.join(shim_dir, RECORDER_NAME), os.O_CREAT | os.O_RDWR, 0o600)
            os.pwrite(self.fd, NOBODY, 0)

    def close(self) -> None:
        if self.fd >= 0:
            os.close(self.fd)

    def says(self) -> bytes:
        with contextlib.suppress(OSError, ValueError):
            return os.pread(self.fd, 1, 0)
        return b""

    def gone(self) -> bool:
        """Whether it held the lock and is dead, before it was over: read again once the lock is free, so nothing changes
        it any more."""
        if self.says() not in (HOLDS, READ):
            return False
        try:
            fcntl.flock(self.fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
            fcntl.flock(self.fd, fcntl.LOCK_UN)
        except OSError:
            return False
        return self.says() in (HOLDS, READ)

    def left(self, owner) -> bool:
        """`gone`, asked at the script's end: one killed as the script ended is not dead yet, and one that opened the log may
        be about to take the lock. A signal raises."""
        deadline = time.monotonic() + DYING_S
        while not (gone := self.gone()) and time.monotonic() < deadline:
            said = self.says()
            if said not in (HOLDS, READ) and not (said == NOBODY and os.path.exists(self.log_path)):
                break
            owner.opened(time.sleep, 0.02)
        return gone

    def said(self) -> None:
        with contextlib.suppress(OSError):
            _to_stderr("bga: bga's own `bst` was gone before the build it recorded had ended: stopping that build.")

    def end_build(self, owner) -> None:
        """End whatever is left of the build nobody watches; `process_tree.end` names it."""
        seen: set = set()

        def build(rows: dict) -> set:
            """What has the mark, wherever it was left, and all below, also once what was between is gone."""
            found = {pid for pid in rows if process_tree.has(pid, self.mark)}
            found |= {pid for pid, start in seen if pid in rows and rows[pid].start == start}
            found = process_tree.living(rows, found.union(*(process_tree.below(rows, pid) for pid in found)))
            seen.update(found)
            return found

        with owner.halting(), contextlib.suppress(OSError):
            owner.adopt()
            process_tree.end(build, owner.reap)
        with contextlib.suppress(OSError):
            os.pwrite(self.fd, OVER, 0)

    def settled(self, owner, returncode: int) -> int:
        """The script's status, once what a dead shim left is ended; 1 for a 0 when that was a build."""
        if not self.left(owner):
            return returncode
        cut = self.says() == HOLDS
        if cut:
            with owner.halting():
                self.said()
        self.end_build(owner)
        return returncode or int(cut)

    def hasten(self, recorded: list) -> list:
        """`recorded`, read all through a stop. One SIGTERM to the `bst` whose shim is gone, which keeps its grace: it may be
        hung on the SIGINT it got, at which `bst` 2.8.2 prints, and nobody reads that any more. Not to the shim of a capture
        around this one, which reads its own and would count a second Ctrl-C."""
        if not self.hastened and self.says() == HOLDS and self.gone():
            ours = [row for row in recorded if process_tree.has(row[0], self.mark)]
            for member in [row for row in ours if not process_tree.runs(row[0], SHIM_SCRIPT)]:
                self.hastened = process_tree.send(member, signal.SIGTERM) or self.hastened
            if self.hastened:
                self.said()
        return recorded


def _refusal(shim_dir: str, returncode: Optional[int]) -> Optional["LogRefused"]:
    """What a shim's mark says of its log."""
    for name in os.listdir(shim_dir):
        kind, _dash, code = name.rpartition("-")
        if f"{kind}-" in (LOG_STOPPED_NAME, LOG_SHORT_NAME) and code.isdigit():
            error = OSError(int(code), f"the log of the build under the wrapper was refused: {os.strerror(int(code))}")
            return LogRefused(error, returncode, stopped=f"{kind}-" == LOG_STOPPED_NAME)
    return None


@contextlib.contextmanager
def closed_after(out_f):
    """`out_f`, closed; a full disk refuses that again, which must not replace what the body raised."""
    try:
        yield out_f
    except BaseException:
        with contextlib.suppress(OSError):
            out_f.close()
        raise
    out_f.close()


def _record_build(argv: list[str], shim_dir: str, log_fd: int, inhibit: bool) -> int:
    owner = capture_owner.current()
    owner.shims = os.path.join(shim_dir, SHIMS_NAME)
    owner.log_mark = os.path.join(shim_dir, LOG_WHOLE_NAME)
    owner.ending = functools.partial(_stopping, shim_dir)
    kept = os.dup(log_fd)  # the same file and place in it, after the log is closed
    held = None
    try:
        with owner.held():  # no signal raises between the lock and the name of its descriptor
            held = _holds(shim_dir)
        if held is not None:
            owner.all_read = functools.partial(_says, held, READ)
        with closed_after(os.fdopen(log_fd, "w", encoding="utf-8")) as out_f:
            return run_wrapped(os.getcwd(), ["bst", *argv], out_f, inhibit=inhibit)
    except LogRefused as refused:
        _mark_refused(owner.log_mark, refused, refused.stopped)
        ended = "was stopped" if refused.stopped else "finished"
        _to_stderr(f"bga: `bst {' '.join(argv)}` {ended}: its log was refused ({refused.strerror}).")
        return refused.returncode or int(refused.stopped)
    finally:
        if owner.live and not owner.began:  # where every signal is ignored no owner is kept to say so
            _give_up(shim_dir, kept)
        os.close(kept)
        if held is not None:
            _says(held, OVER)


def run_wrapper_command(
    project_dir: str,
    cmd: list,
    log_path: str,
    env=None,
    shim_root: Optional[str] = None,
    inhibit: bool = False,
) -> int:
    """Run a non-`bst` `cmd` with the `bst` shim first on PATH; its exit code.

    `shim_root`: a directory to hold the shim (the capture's scratch), else a temporary one.
    `inhibit`: the shim's `run_wrapped`'s.
    Raises `LogRefused`, with `cmd`'s exit code, when the shim's build had its log refused, whatever `cmd` made of that;
    `NoBstBuild` when no `bst build` ran, so `log_path` was never written; `ShimWillNotRun` and `LogIsNoFile` before
    anything is started.
    """
    env = dict(os.environ if env is None else env)
    log_path = os.path.join(os.path.realpath(os.path.dirname(log_path)), os.path.basename(log_path))
    with contextlib.ExitStack() as stack:
        temporary = shim_root is None
        if shim_root is None:
            shim_root = stack.enter_context(tempfile.TemporaryDirectory(prefix="bga-bst-shim-"))
        shim_dir = os.path.abspath(os.path.join(shim_root, "bst-shim"))
        os.makedirs(shim_dir, exist_ok=True)
        owner, shims = capture_owner.current(), os.path.join(shim_dir, SHIMS_NAME)
        with owner.held():
            why = _why_it_will_not_run(write_bst_shim(shim_dir, log_path, inhibit), owner)
        if why:
            raise ShimWillNotRun(shim_dir, why, temporary)
        with contextlib.suppress(OSError):
            open(os.path.join(shim_dir, LOG_WHOLE_NAME), "w").close()
            open(os.path.join(shim_dir, UNBEGUN_NAME), "w").close()
        recorder = _Recorder(shim_dir, log_path)
        stack.callback(recorder.close)
        refuse_no_file(log_path)
        _made_anew(log_path)
        env["PATH"] = shim_dir + os.pathsep + env.get("PATH", "")
        env[CAPTURE_ENV] = f"{os.getpid()}:{shim_dir}"
        with owner.held():
            proc = process_tree.started(subprocess.Popen, cmd, cwd=project_dir, env=env, start_new_session=True)
            owner.wrapper, owner.shim = proc, (os.path.join(shim_dir, "bst"), _mark(shim_dir))
            owner.building = True
            sessions = os.path.join(shim_dir, SESSIONS_NAME)
            owner.inner = lambda: _recorded_sessions(sessions)
            tell_the_captures_around(proc)
            try:
                returncode = recorder.settled(owner, wait_open(proc, owner))
            except BaseException as error:
                with contextlib.suppress(OSError):  # before the first read of the records
                    open(os.path.join(shim_dir, STOPPING_NAME), "w").close()
                shutdown_build_group(proc, emit=_to_stderr, rest=lambda: recorder.hasten(_recorded(shims)))
                if recorder.gone():
                    recorder.end_build(owner)
                _clear_given_up(shim_dir, log_path)
                refused = _refusal(shim_dir, None)
                if refused is not None:
                    raise error from refused
                raise
            finally:
                owner.building = False
                began = _may_have_begun(shim_dir, log_path)
                owner.began = owner.began or began
                owner.builds.update(_recorded(shims))  # the scratch that holds them goes before the sweep
                owner.inner = functools.partial(list, _recorded_sessions(sessions))
        refused = _refusal(shim_dir, returncode)
        try:
            with open(os.path.join(shim_dir, MORE_BUILDS_NAME), encoding="utf-8") as handle:
                more = [line.strip() for line in handle if line.strip()]
        except OSError:
            more = []
    if refused is None and not began:
        raise NoBstBuild(cmd, returncode)
    if more:
        print(
            f"Note: `{' '.join(cmd)}` ran `bst build` {len(more)} more time(s) after the first; "
            f"only the first is captured (not captured: {'; '.join(more)}).",
            file=sys.stderr,
        )
    if refused is not None:
        raise refused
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


class LogRefused(OSError):
    """The OS refused the wrapped log: `returncode`, the build's own, and whether that `stopped` it. The log is a prefix."""

    def __init__(self, error: OSError, returncode: Optional[int], stopped: bool):
        super().__init__(error.errno, error.strerror or str(error), error.filename)
        self.returncode, self.stopped = returncode, stopped


def _look_for_the_end(proc, owner, poller) -> None:
    """Tell the owner once `proc` has ended and its pipe is empty after that: a job it left may hold it for long. Asked without
    the reap: a stop still signals the group by `proc`'s number."""
    if isinstance(proc, _POPEN) and _Unreaped(proc).poll() is not None and not poller.poll(0):
        owner.all_read()


def _read_to_eof(stream, owner, emit, begun: bytearray, idle: Callable = lambda _poller: None) -> None:
    """`emit` every line as it comes, to EOF, whoever holds the pipe; `begun`: the start of one whose end has not come.
    Under an owner nothing raises but the polls, so no line is lost. `idle(poller)`: at each poll that finds nothing, with
    every line emitted whole."""

    def line(raw: bytes) -> None:
        emit(raw.decode("utf-8", "replace").rstrip("\n").rstrip("\r"))

    if not hasattr(stream, "fileno"):  # a stand-in for a process
        for raw in stream:
            line(raw)
        return
    poller = select.poll()
    poller.register(stream.fileno(), select.POLLIN)
    while True:
        if not owner.opened(poller.poll, POLL_S * 1000):
            _ = begun or idle(poller)
            continue
        ready = stream.peek(1)  # the whole buffer, filled by one read when empty: a raise with no owner costs a line
        if not ready:
            break
        for _ in range(ready.count(b"\n")):
            raw = bytes(begun) + stream.readline()
            begun.clear()
            line(raw)
        if not ready.endswith(b"\n"):
            begun.extend(stream.read1(len(ready)))
    if begun:
        raw = bytes(begun)
        begun.clear()
        line(raw)


class _Log:
    """The wrapped log, echoed on stderr. `fault`: the first line of a stop the OS refused. One that is no regular file
    (a FIFO, a terminal) can keep a write waiting: a line waits in `owed` instead, for room or a signal. A terminal with
    room for a byte holds a longer write, Ctrl-S one that `poll` allowed, and so does a pipe's second writer: it is written
    through `own_description`."""

    def __init__(self, out_f, owner):
        self.out_f, self.owner, self.fault = out_f, owner, None
        self.owed, self.room, self.waits = b"", select.poll(), False
        self.nested = LOGGED_ENV in os.environ  # what is echoed is another log's `bst` output: none of our own lines
        self.stuck = False  # the last write found no room where the poll had
        with contextlib.suppress(AttributeError, OSError, ValueError):
            self.fd = out_f.fileno()
            if not stat.S_ISREG(os.fstat(self.fd).st_mode):
                out_f.flush()
                self.fd = stdio_sink.own_description(self.fd)
                if self.fd != out_f.fileno():
                    weakref.finalize(self, os.close, self.fd)
                self.room.register(self.fd, select.POLLOUT)
                self.waits = True

    def refused(self, error: BaseException, returncode: Optional[int], stopped: bool) -> None:
        """`LogRefused` when `error` is this log's own fault in a build that ran; else nothing."""
        if isinstance(error, OSError) and error is self.fault and returncode is not None:
            raise LogRefused(error, returncode, stopped=stopped) from error

    def write(self, line: str, wait: Optional[Callable]) -> None:
        text = f"[wrapper][{_now_str()}] INFO: {line}\n"
        if not self.waits:
            self.out_f.write(text)
            self.out_f.flush()
        else:
            self.owed += text.encode(self.out_f.encoding or "utf-8", self.out_f.errors or "strict")
            self._pay(wait)

    def _pay(self, wait: Optional[Callable]) -> None:
        """`owed`, as `wait` finds room for it; with none, what there is room for now."""
        while self.owed and (wait() if wait else self.room.poll(0)):
            try:
                self.owed = self.owed[os.write(self.fd, self.owed[:_PIECE]) :]
                self.stuck = False
            except BlockingIOError:  # stopped since the poll, or room for less than a newline takes
                self.stuck = True
                if wait is None:
                    return
                time.sleep(0.05)

    def _waited(self) -> bool:
        while not self.owner.opened(self.room.poll, POLL_S * 1000):
            pass
        return True

    def settle(self) -> None:
        """What the stop said and found no room for: until a signal, or for as long as the report waits for a reader."""
        presses, end = self.owner.presses, time.monotonic() + stdio_sink.REPORT_S
        if self.owed and not self.room.poll(0):
            waits = f"waiting up to {stdio_sink.REPORT_S:g}s for a reader of the build's log; interrupt again to end the wait"
            _to_stderr(waits)

        def room() -> bool:
            while not self.room.poll(POLL_S * 1000) or self.stuck:
                self.stuck = False
                if self.owner.presses != presses or time.monotonic() > end:
                    raise OSError(errno.ETIMEDOUT, "nobody read the build's log", getattr(self.out_f, "name", None))
            return True

        try:
            self._pay(room)
        except OSError as error:
            self.fault, self.owed = self.fault or error, b""

    def emit(self, line: str, own: bool = True) -> None:
        try:
            self.write(line, self._waited)
        except OSError as error:
            self.fault = LogRefused(error, None, stopped=True)  # what it stays when no build had started
            raise self.fault from error
        # Also echo live to this process's own stderr - without this, a
        # real build failure is completely silent to whatever's watching
        # this process (e.g. a CI job log), since every line otherwise
        # only ever reaches the log *file* - confirmed via a real CI
        # failure that showed nothing but a bare "exit code 255", making
        # the actual underlying bst error impossible to diagnose from the
        # CI log alone.
        if not (own and self.nested):
            _to_stderr(line)

    def told(self, line: str) -> None:
        """`emit` while the build stops: a full disk under the log is kept as the fault and never cuts the stop."""
        try:
            self.write(line, None)
        except OSError as error:
            self.fault = self.fault or error
            _mark_refused(self.owner.log_mark, error)
        with contextlib.suppress(OSError):
            _to_stderr(line)


#: UX-2530: how long a build waits for its sleep locks; a session manager that hangs holds nothing up for longer.
LOCK_WAIT_S = 10.0


class _SleepLock:
    """UX-2530: one inhibitor over a command of ours that says `held`, then waits for the end of its stdin, which this
    process alone can write. The build is never under it: gnome-session-inhibit gives its command a process group no
    signal of ours reaches, exits 0 over one that a signal killed, and runs none when it is refused."""

    HOLD = ("sh", "-c", "echo held; exec cat >/dev/null")

    def __init__(self, inhibitor: list):
        self.name = os.path.basename(inhibitor[0])
        self.said, self.held = b"", False
        self.proc = process_tree.started(
            subprocess.Popen,
            [*inhibitor, *self.HOLD],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        os.set_blocking(self.proc.stdout.fileno(), False)
        tell_the_captures_around(self.proc)

    def _hear(self) -> None:
        with contextlib.suppress(BlockingIOError):
            self.said += os.read(self.proc.stdout.fileno(), 4096)
        self.held = b"held" in self.said.splitlines()

    def _look(self, poller) -> None:
        if poller.poll(50):
            self._hear()
            time.sleep(0.01)  # an output closed by one that still runs polls ready for ever

    def take(self, owner, deadline: float) -> None:
        """Until it is held, its inhibitor has ended, whoever still holds its output, or `deadline`."""
        poller = select.poll()
        poller.register(self.proc.stdout.fileno(), select.POLLIN)
        while not self.held and self.proc.poll() is None and time.monotonic() < deadline:
            owner.opened(self._look, poller)
        self._hear()

    def outcome(self) -> str:
        if self.held:
            return f"Inhibiting sleep for this build: {self.name}"
        words = [line.strip() for line in self.said.decode("utf-8", "replace").splitlines() if line.strip()]
        why = words[-1] if words else f"exit {self.proc.returncode}"
        if self.proc.returncode is None:
            why = f"no answer in {LOCK_WAIT_S:g}s"
        return f"{self.name} holds no sleep lock ({why}). Running anyway."

    def release(self) -> None:
        """Let go of; one that ended before the build is told, as nobody else would say the machine could sleep."""
        if self.held and self.proc.poll() is not None:
            with contextlib.suppress(OSError):
                _to_stderr(f"bga: {self.name} ended before the build did: the machine may have slept since.")
        for pipe in (self.proc.stdin, self.proc.stdout):
            pipe.close()
        for sig in (None, signal.SIGTERM, signal.SIGKILL):
            if sig is not None:
                with contextlib.suppress(OSError):
                    os.killpg(self.proc.pid, sig)
            if _wait_until(self.proc, time.monotonic() + 1):
                return


@contextlib.contextmanager
def sleep_held_off(inhibit: bool, owner):
    """The machine's sleep held off as far as its inhibitors allow; yields the lines that say how far."""
    locks: list = []
    lines: list = []
    notice = suspend.unavailable_notice() if inhibit else None
    if notice:
        lines.append(notice)
    try:
        for inhibitor in suspend.inhibitors() if inhibit else ():
            try:
                locks.append(_SleepLock(inhibitor))
            except OSError as error:
                lines.append(
                    f"{os.path.basename(inhibitor[0])} could not be started ({error.strerror}). Running anyway."
                )
                continue
            member = process_tree.identity(locks[-1].proc.pid)
            owner.known |= {member} if member else set()  # no part of the build: neither its stop nor the sweep ends it
        deadline = time.monotonic() + LOCK_WAIT_S
        for lock in locks:
            lock.take(owner, deadline)
            lines.append(lock.outcome())
        yield lines
    finally:
        for lock in locks:
            lock.release()


@capture_owner.held_throughout
def run_wrapped(project_dir: str, cmd: list, out_f, env=None, inhibit: bool = False, said=()) -> int:
    """`said`: lines for the log, of the sleep locks a caller holds.

    `env`: UX-24 - when given, replaces the subprocess's own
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
    owner = capture_owner.current()
    with sleep_held_off(inhibit, owner) as lines:  # before the log's first line, which is where its run starts
        return _build(project_dir, cmd, env, _Log(out_f, owner), owner, [*said, *lines])


def _build(project_dir: str, cmd: list, env, log: _Log, owner, lines: list) -> int:
    """`run_wrapped`'s build. `lines`: what to say of it before its clock starts: a log that ends there is of a build
    that never started (`bga_snapshot.build_ever_started`)."""
    emit = log.emit
    emit(f"Executing command: {' '.join(cmd)}")
    for line in lines:
        emit(line)
    # UX-185: both clocks, at both ends. The hook and the spine stamp
    # CLOCK_MONOTONIC, which does not advance while the machine is
    # suspended, and this wrapper stamps wall clock - so the difference
    # between how much of each elapsed *is* how long the machine slept.
    # Emitted into the log rather than kept in memory, because the
    # extractor may run later, from another process, against a log the
    # user kept.
    started = suspend.clocks()
    emit(_clock_line("start", started))

    proc = start_build(
        getattr(cmd, "launch", cmd),  # UX-2212: a `Launched` cmd starts as its own argv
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
        env={**(os.environ if env is None else env), LOGGED_ENV: str(os.getpid())},
        # UX-157: start_build gives it its own session, hence its own
        # process group, so a `bga` gone never leaves it building unaddressed.
    )

    begun = bytearray()  # a line whose end has not come
    owner.building = owner.began = True
    try:
        if owner.shims:
            _mark_begun(os.path.dirname(owner.shims))
            _record_pid(owner.shims, proc.pid)
        tell_the_captures_around(proc)
        _read_to_eof(
            proc.stdout,
            owner,
            lambda line: emit(line, own=False),
            begun,
            functools.partial(_look_for_the_end, proc, owner),
        )
        wait_open(proc, owner)
    except BaseException as error:
        # `BaseException`, not `Exception`: `KeyboardInterrupt` is the
        # case this exists for, and it is not an `Exception`. Anything
        # that gets us out of the read loop leaves a build running that
        # nobody is reading from any more, so it is stopped either way.
        with owner.halting():  # from the first line said about it
            log.told(f"Stopping the build after {type(error).__name__}")
            # UX-175: the answer is used, not discarded. "Say why the summary
            # is missing instead of just missing it" was UX-163's own wording
            # for this, and it reached the tests and nothing else.
            if not shutdown_build_group(proc, emit=log.told, begun=bytes(begun)):
                log.told(
                    "bst was escalated before it could print its closing "
                    "summary - this run has no queue_summary, so the "
                    "built/cached counts are unavailable rather than zero."
                )
            log.settle()
        if log.fault is not None and not isinstance(error, OSError):
            raise error from log.fault  # the caller names the log the OS refused
        log.refused(error, proc.returncode, stopped=True)
        raise
    finally:
        owner.building = False

    owner.all_read()  # where nothing held the pipe, its end came first
    try:
        emit(_clock_line("end", suspend.clocks()))
        emit(f"Return code: {proc.returncode}")
    except OSError as error:
        log.refused(error, proc.returncode, stopped=False)
        raise
    return proc.returncode


@capture_owner.owned
def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description=HELP, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project_dir", help="Path to the BuildStream project directory (cwd for the command).")
    parser.add_argument("output_log", help="Path to write the wrapped-format log to.")
    parser.add_argument(
        "cmd", nargs=argparse.REMAINDER, help="The bst command to run, e.g. -- bst --builders 2 build all.bst."
    )
    args = parser.parse_args(argv)

    cmd = args.cmd
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        parser.error("no command given (pass it after --, e.g. -- bst build all.bst)")

    try:
        if not is_bst_command(cmd):
            return run_wrapper_command(args.project_dir, cmd, args.output_log)
        with closed_after(open(args.output_log, "w", encoding="utf-8")) as out_f:
            returncode = run_wrapped(args.project_dir, cmd, out_f)
    except NoBstBuild as refusal:
        print(refusal, file=sys.stderr)
        return NO_BST_BUILD_EXIT
    except LogRefused as short:
        ended = "was stopped" if short.stopped else "finished"
        _to_stderr(f"Error: the build {ended} and {args.output_log} is cut short: {short.strerror}")
        return short.returncode or 1
    return returncode


if __name__ == "__main__":
    sys.exit(main())
