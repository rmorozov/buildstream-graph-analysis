"""UX-1931: one owner per process for SIGHUP, SIGINT and SIGTERM: a signal is state, an exception only in a named span.

`entry(body, process)` runs `body` as the owner; a nested one finds the live owner by its handler and only runs.
`mode`: OPEN (a signal raises KeyboardInterrupt), HELD (recorded), CUTTABLE (SIGINT and SIGTERM raise, SIGHUP never).
`first` is the signal that sets the exit status and never changes. A signal within `PAIR_S` of the last counted one is
its twin (a closing terminal's second SIGHUP, `timeout`'s second SIGTERM): recorded, never raised nor escalated on.
A signal another thread took, or one just before a wait, reaches the handler when the main thread next runs: `polled` ends
at it, and no OPEN wait is unbounded.
A `process` entry also owns stdout and stderr (`stdio_sink`) and, once interrupted or raised out of, ends the processes
it left: all of a direct `bst`'s; of a wrapper's, only its session, its recorded builds, a killed inner capture's and our helpers."""

import _signal
import _thread
import atexit
import contextlib
import functools
import os
import select
import signal
import subprocess
import sys
import threading
import time
from typing import Callable, Optional

from . import process_tree, stdio_sink

OPEN, HELD, CUTTABLE = "open", "held", "cuttable"
_unheard: list = []  # the live entry that was started with all three ignored: no handler names it, and nothing cuts it
SIGNALS = (signal.SIGHUP, signal.SIGTERM, signal.SIGINT)  # SIGQUIT stays the user's way out
PAIR_S = 1.0
SPARES = 8  # descriptors: a listing, a file, a pidfd, and what runs beside them
LATE_S = 1.0
REAP_S = 0.25


class Owner:
    owns_the_capture = property(lambda self: self.live)  # what tools/jobserver finds it by

    def __init__(self, process: bool = False):
        self.process, self.mode, self.live = process, HELD, False
        self.seen: list = []
        self.saved: dict = {}
        self.presses = self.delivered = 0  # counted signals; how many of them were raised or acted on
        self.counted_at: Optional[float] = None
        self.lapsed_at = -PAIR_S  # when a stop's own grace ran out
        self.stopping, self.stops = False, 0  # being stopped or swept: no write waits long for a reader; stops ended
        self.adopts: Optional[bool] = None  # whether this process was a subreaper before it adopted; None until then
        self.reaped_at = 0.0
        self.known: set = set()  # what was already below us
        self.wrapper: Optional[subprocess.Popen] = None  # the command that is not `bst` itself, unreaped while stopping
        self.builds: set = set()  # the `(pid, start)` its shims recorded
        self.inner: Callable = (
            tuple  # the `(session, capture)` of each capture inside this one: `process_tree.unattended`
        )
        self.shims: Optional[str] = None  # in a shim: where it records the `bst` it starts
        self.log_mark: Optional[str] = None  # in a shim: the file it renames when its log is refused
        self.all_read: Callable = lambda: None  # in a shim: tells its capture that `bst` ended and its log is whole
        self.ending: Callable = lambda: False  # in a shim: whether its capture stops, which it may have no signal of
        self.unraised: Optional[int] = None  # the signal whose raise Python dropped
        self.again = False  # it is sent again now: one before that is a twin
        self.hook: Optional[Callable] = None  # `sys.unraisablehook` before ours
        self.late: set = (
            set()
        )  # the members of a build found by its mark: what it leaves has neither mark nor its session
        self.shim: Optional[tuple] = (
            None  # the shim's own path, and the mark each `bst` it became carries, before its pid
        )
        self.building = False  # a build runs that a signal has to reach: no write waits for a reader past one
        self.began = False  # a `bst build` was started, whatever its log says
        self.hurried = False  # a signal came with no build to stop: from then on no write waits long for a reader
        self.streams: Optional[tuple] = None
        self.owed: tuple = ()  # the file of stdout, whose reader is owed the report
        self.stalled: dict = {}  # each file whose reader stopped reading: muted until `stops` passes this, or for good
        self.spares: list = []  # held so that a stop has descriptors to look with
        self.wake: tuple = ()  # UX-4040: the pipe Python's C handler writes each signal to, whichever thread took it

    @property
    def first(self) -> Optional[int]:
        return self.seen[0] if self.seen else None

    def _on(self, signum, _frame):
        now = time.monotonic()
        self.adopt()
        if self.unraised == signum and self.again:  # that one again, and no other
            self.unraised, self.again = None, False
            if self.presses > self.delivered:
                self._raise(signum)
            return
        self.seen.append(signum)
        if self.counted_at is not None and (now - self.counted_at < PAIR_S or signum == signal.SIGHUP):
            return
        # a capture around this one: its grace ran out too
        if signum == signal.SIGTERM and now - self.lapsed_at < PAIR_S:
            return
        self.counted_at, self.presses = now, self.presses + 1
        self.hurried = self.hurried or not (self.building or self.stopping)
        self._raise(signum)

    def _raise(self, signum) -> None:
        """Where the span allows it."""
        if self.mode is OPEN or (self.mode is CUTTABLE and signum != signal.SIGHUP):
            self.delivered = self.presses
            raised = KeyboardInterrupt()
            raised.__dict__["by"] = self, signum
            raise raised

    def _dropped(self, unraisable) -> None:
        """`sys.unraisablehook`: a raise of ours in a weakref callback or a finalizer, which Python drops, is no delivery. The
        same signal comes again from a thread, past the callback, and cuts a call the span may be in by then."""
        by, signum = getattr(unraisable.exc_value, "by", (None, 0))
        if by is not self or self.unraised is not None:
            return (self.hook or sys.__unraisablehook__)(unraisable)
        self.delivered, self.unraised = self.presses - 1, signum
        try:
            _thread.start_new_thread(_again, (self, threading.main_thread().ident or 0, signum))
        except RuntimeError:  # no thread to be had: the next span raises it
            self.unraised = None

    def _unhook(self) -> None:
        if self.hook is not None and sys.unraisablehook == self._dropped:
            sys.unraisablehook = self.hook
        until = time.monotonic() + 1
        while self.unraised is not None and time.monotonic() < until:
            time.sleep(0.001)  # its signal is on its way, and is no one's after this

    def adopt(self) -> None:
        """From the first signal or the build's stop, never before: a build's orphans are not ours to reap for hours."""
        if self.process and self.adopts is None:
            self.adopts = process_tree.adopt_orphans(True)

    def reap(self) -> None:
        if self.adopts is not None and time.monotonic() - self.reaped_at >= REAP_S:
            with contextlib.suppress(OSError):
                process_tree.reap(self.known)
            self.reaped_at = time.monotonic()

    @contextlib.contextmanager
    def halting(self):
        """The span a build is stopped or swept in; call it held."""
        before, self.stopping = self.stopping, True
        self._spare(0)
        try:
            yield
        finally:
            self.stopping = before
            if not before:
                self.stops += 1
                self._spare(SPARES)

    def _spare(self, count: int) -> None:
        while len(self.spares) > count:
            os.close(self.spares.pop())
        with contextlib.suppress(OSError):
            while self.process and self.live and len(self.spares) < count:
                self.spares.append(os.open(os.devnull, os.O_RDONLY))

    def _run(self, mode, fn, args, kwargs):
        before = self.mode
        try:  # a function, not a `with`: no check point lies between the store and the `finally` that undoes it
            self.mode = mode
            if mode is OPEN and self.first is not None:  # a raise some finalizer swallowed included
                self.delivered = self.presses
                raise KeyboardInterrupt
            return fn(*args, **kwargs)
        finally:
            self.mode = before

    def opened(self, fn: Callable, *args, **kwargs):
        """`fn` where a signal raises, any earlier one included; call it inside the `try` that handles it."""
        return self._run(OPEN, fn, args, kwargs)

    def polled(self, fds: dict, seconds: float) -> list:
        """UX-4040: `{fd: events}` polled as `opened` does, those ready; [] at once for a signal that came just before."""
        poller = select.poll()
        for fd, events in (*fds.items(), *((fd, select.POLLIN) for fd in self.wake[:1])):
            poller.register(fd, events)
        ready = [fd for fd, _events in self.opened(poller.poll, seconds * 1000)]
        if self.wake and self.wake[0] in ready:
            with contextlib.suppress(BlockingIOError):
                os.read(self.wake[0], 4096)
        return [fd for fd in ready if fd in fds]

    def _listen(self) -> None:
        """`wake` made; none where the descriptors ran out or the caller's own event loop listens already."""
        with contextlib.suppress(OSError):
            self.wake = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
            theirs = signal.set_wakeup_fd(self.wake[1], warn_on_full_buffer=False)
            if theirs != -1:
                self._unlisten(theirs)

    def _unlisten(self, theirs: int = -1) -> None:
        if self.wake:
            signal.set_wakeup_fd(theirs, warn_on_full_buffer=False)
            for fd in self.wake:
                os.close(fd)
            self.wake = ()

    def cut(self, fn: Callable, *args, **kwargs):
        """`fn` where a new SIGINT or SIGTERM raises; an earlier one, or a SIGHUP, does not."""
        return self._run(CUTTABLE, fn, args, kwargs)

    @contextlib.contextmanager
    def held(self):
        before, self.mode = self.mode, HELD
        try:
            yield self
        finally:
            self.mode = before
        if before is OPEN and self.presses > self.delivered:
            self.delivered = self.presses
            raise KeyboardInterrupt

    def add(self, signum) -> None:
        """Own `signum` too, unless it was inherited ignored (nohup) or has no Python-visible handler."""
        if self.live and signum not in self.saved and signal.getsignal(signum) not in (signal.SIG_IGN, None):
            self.saved[signum] = signal.getsignal(signum)
            signal.signal(signum, self._on)

    def drop(self, signum) -> None:
        if signum in self.saved:
            signal.signal(signum, self.saved.pop(signum))

    def install(self) -> None:
        self.live = True
        self.hook, sys.unraisablehook = sys.unraisablehook, self._dropped
        before = signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS)
        try:
            for sig in SIGNALS:
                self.add(sig)
        finally:
            _signal.pthread_sigmask(signal.SIG_SETMASK, before)
        if not self.saved:
            _unheard.append(self)
        if self.process:
            self.streams = stdio_sink.install(self)
            self._spare(SPARES)
        self._listen()
        if self.process:
            with contextlib.suppress(OSError):
                rows = process_tree.scan()
                self.known = process_tree.living(rows, process_tree.below(rows, os.getpid()))

    def left(self, rows: dict) -> set:
        """What the capture still runs. A wrapper's own service is the user's: under one, only the wrapper's session, the
        builds its shims recorded or started, a shim, and what is in our own session: bga's helpers."""
        ours = process_tree.below(rows, os.getpid(), self.known)
        if self.wrapper is not None:
            mine = {pid for pid in ours if rows[pid].sid == rows[os.getpid()].sid}
            leader = self.wrapper.pid if self.wrapper.returncode is None else None
            # a shim or its `bst` with no record when `builds` was read, init's child by now or ours
            late = {(pid, rows[pid].start) for pid in rows if self.shim and process_tree.carries(pid, *self.shim)}
            self.late |= process_tree.living(rows, process_tree.of_build(rows, None, late))
            ours = mine | process_tree.of_build(rows, leader, self.builds)
            ours |= process_tree.unattended(rows, self.inner())
            ours |= {pid for pid, start in self.late if pid in rows and rows[pid].start == start}
        return process_tree.living(rows, ours, self.known)

    def sweep(self) -> None:
        """End what is `left`, and name what is the wrapper's own. Nothing here raises: the status is decided."""
        with self.halting():
            try:
                self.adopt()
                process_tree.end(self.left, self.reap)
                rows = process_tree.scan()
                below = process_tree.below(rows, os.getpid(), self.known)
                others = process_tree.living(rows, below, self.known) - self.left(rows)
                if others and self.wrapper is not None:
                    names = ", ".join(sorted(f"{rows[pid].name} ({pid})" for pid, _start in others))
                    print(f"bga: left running what the wrapper started for itself: {names}", file=sys.stderr)
            except Exception as error:
                _say(f"bga: could not look for what the capture left running: {error}")

    def leave(self) -> None:
        """The streams, the subreaper flag and, last, the handlers given back: until then no signal changes the status."""
        if self.wrapper is not None:
            self.wrapper.poll()  # kept unreaped until its session was swept
        stdio_sink.restore(self.streams)
        self._spare(0)
        self._unlisten()
        if self.process:
            atexit.unregister(_settled)
            atexit.register(_settled)  # now, so that it runs before every callback the body registered
        if self.adopts is not None:
            process_tree.adopt_orphans(self.adopts)
        self._unhook()
        before = signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS)
        try:
            over = self.process and self.first is not None  # the status is that signal's: another must not replace it
            for sig in list(self.saved):
                saved = self.saved.pop(sig)
                signal.signal(sig, _too_late(saved) if over and sig in SIGNALS else saved)
        finally:
            _signal.pthread_sigmask(signal.SIG_SETMASK, before)
            self.live = False
            _unheard[:] = [owner for owner in _unheard if owner is not self]

    def status(self, code: Optional[int]) -> int:
        """The exit status: the first signal's, else `code`; a file or disk that refused stdout makes a 0 a 1."""
        lost = stdio_sink.lost() if self.process else None
        if lost == stdio_sink.INTERRUPTED:
            _say(f"bga: {lost}: standard output may lack part of what was printed there, or hold a part twice.")
        elif lost:
            _say(f"bga: standard output refused a write ({lost}): what is printed there is cut short.")
        if self.first is not None:
            return 128 + int(self.first)
        return int(code or 0) or (1 if lost else 0)


def _again(owner: Owner, thread: int, signum: int) -> None:
    signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS)
    time.sleep(0.002)
    owner.again = True
    signal.pthread_kill(thread, signum)


def _say(line: str) -> None:
    with contextlib.suppress(OSError, ValueError):  # a caller's own stream may still refuse
        print(line, file=sys.stderr)


def _too_late(saved) -> Callable:
    """The status is decided: nothing, for `LATE_S`, which an exit does not take. A program that goes on after its entry
    then has `saved` back. No SIG_IGN: its children would inherit that, and its next entry find itself deaf."""
    if isinstance(saved, functools.partial) and saved.func is _late:  # of an entry before this one
        saved = saved.args[0]
    return functools.partial(_late, saved, time.monotonic() + LATE_S)


def _late(saved, until: float, signum: int, _frame) -> None:
    if time.monotonic() >= until:
        signal.signal(signum, saved)
        os.kill(os.getpid(), signum)


def _settled() -> None:
    """A process entry returned and the interpreter is exiting: the status is decided, no signal changes it."""
    for sig in SIGNALS:
        signal.signal(sig, signal.SIG_IGN)


class _Unowned(Owner):
    """No owner: a signal does what the caller's handlers do, and every span only runs its body."""

    def _run(self, mode, fn, args, kwargs):
        return fn(*args, **kwargs)

    @contextlib.contextmanager
    def held(self):
        yield self


def current() -> Owner:
    """The live owner, found by the handler it installed (never a flag a cut restore could leave), on the main thread."""
    if threading.current_thread() is threading.main_thread():
        for sig in (*SIGNALS, signal.SIGQUIT):
            found = getattr(signal.getsignal(sig), "__self__", None)
            if isinstance(found, Owner) and found.live:
                return found
        if _unheard:
            return _unheard[-1]
    return _Unowned()


def _die_of(signum: int) -> None:
    """End by `signum`'s default action: a shell stops its script only for a child that a signal killed."""
    signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS)
    for sig in SIGNALS:
        signal.signal(sig, signal.SIG_DFL if sig == signum else signal.SIG_IGN)
    os.kill(os.getpid(), signum)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, SIGNALS)


def entry(body: Callable[[], Optional[int]], process: bool = False, dies: bool = False) -> int:
    """`body()`'s exit status, or 128 + the first signal; `process`: this call is the whole command line's; `dies`: a first
    signal then ends this process by its default action."""
    if not isinstance(current(), _Unowned) or threading.current_thread() is not threading.main_thread():
        return int(body() or 0)
    owner, code = Owner(process), None
    raised: Optional[BaseException] = None
    try:
        owner.install()
        code = owner.opened(body)
    except BaseException as error:  # HELD again: nothing below is cut
        raised = error
    status = _closed(owner, code, raised)
    if owner.first is None:
        if raised is None:
            return status
        if isinstance(raised, SystemExit) and status and not raised.code:
            raise SystemExit(status)  # stdout was refused
        raise raised
    if dies:
        _die_of(owner.first)
    return 128 + int(owner.first)  # read again: one may have come while the streams were flushed


def _closed(owner: Owner, code: Optional[int], raised: Optional[BaseException]) -> int:
    """The sweep, the body's last word, the status and everything given back, all held."""
    exits = isinstance(raised, SystemExit)
    if owner.process and (owner.first is not None or (raised is not None and not exits)):
        owner.sweep()
    if isinstance(raised, SystemExit):
        code = raised.code if isinstance(raised.code, int) else int(raised.code is not None)
    quiet = raised is None or (exits and not isinstance(raised.args[0] if raised.args else None, str))
    if owner.first is not None and not quiet:
        name = signal.Signals(owner.first).name
        interrupted = isinstance(raised, KeyboardInterrupt)
        _say(f"\nInterrupted ({name})." if interrupted else f"bga: after {name}: {type(raised).__name__}: {raised}")
    status = owner.status(code)  # its flush of stdout may wait: a signal can still come in it
    if owner.first is not None and status != code and quiet:
        _say(
            f"bga: {signal.Signals(owner.first).name} came once the work was over (exit {code or 0}); exiting {status}."
        )
    owner.leave()
    return status


def held_throughout(fn: Callable) -> Callable:
    """`fn` with every signal recorded but in the spans it opens itself."""

    @functools.wraps(fn)
    def held(*args, **kwargs):
        with current().held():
            return fn(*args, **kwargs)

    return held


def owned(main: Callable) -> Callable:
    """A tool's `main(argv)` as an `entry`: a process one when `argv` is None, which is the command line's call."""

    @functools.wraps(main)
    def entered(argv: Optional[list] = None) -> int:
        return entry(lambda: main(argv), process=argv is None)

    return entered
