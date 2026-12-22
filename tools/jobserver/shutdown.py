"""UX-1462 review 4: `PoolShutdown`, the one stop order and the one fd close."""

import _signal
import contextlib
import os
import signal
import threading
import time
from typing import Optional

from ._io import (
    _EXITED,
    _HANDED,
    _HANDOFF_LOCK,
    _OUTLIVED,
    _UNREAD,
    _append_row,
    _error_text,
    _fd_identity,
    capture_owner,
)
from ._jsonl import line_rows, regular_file

_STOP_RAISED = "a pool worker's stop() raised: what it moved after its last row is unread"

_FINAL_SOURCE = {"admission": None, "pool": "controller", "broker": "broker"}  # the final row each loop writes

# UX-1535: the signals a Python handler turns into raises; QUIT only has one under UX-2273's model
_DEFERRED = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT)

_TRIES = 3  # UX-1535: a bookkeeping step a raise cut short is run again this many times


class _Interrupts:
    """UX-1535: one teardown's signals. Inside `step()` the first raises through its own handler; anywhere
    else, or after that first, each is recorded and the earliest re-sent once the teardown ends. Once `closed`,
    a handler a cut restore left in place forwards to the one it replaced."""

    def __init__(self):
        self.saved: dict = {}
        self.pending: list = []
        self.stepping = False
        self.closed = False
        self.before: Optional[set] = None  # the caller's mask, read once by the guard that owns the swap

    def _on(self, signum, frame):
        if self.closed or self.stepping:
            self.stepping = False
            self.saved[signum](signum, frame)
            return
        self.pending.append(signum)

    @contextlib.contextmanager
    def step(self):
        self.stepping = True
        try:
            yield
        finally:
            self.stepping = False

    def cut(self, fn, *args, **kwargs):
        with self.step():
            return fn(*args, **kwargs)


def _swapped_in(guard: _Interrupts) -> _Interrupts:
    """UX-1535: the guard the block runs under - an open outer one, or `guard` with its handlers swapped in under
    the mask. UX-1655: run again after an interrupt, it resumes: the mask read once, a handler swapped once."""
    if threading.current_thread() is not threading.main_thread():
        return guard
    if guard.before is None:
        outer = {getattr(signal.getsignal(sig), "__self__", None) for sig in _DEFERRED}
        nested = (
            found for found in outer if isinstance(found, _Interrupts) and not found.closed and found is not guard
        )
        if (found := next(nested, None)) is not None:
            return found
        guard.before = signal.pthread_sigmask(signal.SIG_BLOCK, [])
    before = guard.before
    try:
        _signal.pthread_sigmask(signal.SIG_BLOCK, _DEFERRED)
        for sig in _DEFERRED:
            handler = signal.getsignal(sig)
            if sig not in guard.saved and callable(handler):
                guard.saved[sig] = handler  # kept before the swap: a resumed swap never loses what it replaced
            if sig in guard.saved and handler != guard._on:
                signal.signal(sig, guard._on)
    finally:
        _signal.pthread_sigmask(signal.SIG_SETMASK, before)  # UX-1649: the C call, no check point before the unblock
    return guard


@contextlib.contextmanager
def _teardown_signals():
    """UX-1535: an `_Interrupts` over the block, its handlers swapped in and out with the signals masked. A signal
    that lands while they are swapped in waits for the block's end like one inside it. UX-1655: one that cuts the
    swap short is re-raised at the end, and the swap is resumed, so the block still runs guarded. UX-1931: under a
    capture's owner nothing is swapped: the owner holds, and it is what the block gets."""
    owner = capture_owner()
    if owner is not None:
        with owner.held():
            yield owner
        return
    guard, used, early = None, None, None
    for _ in range(_TRIES):
        try:
            guard = guard or _Interrupts()
            used = _swapped_in(guard)
            break
        except BaseException as raised:
            early = early or raised
    used = used or guard or _Interrupts()
    owner = used is guard and used.before is not None
    try:
        yield used
    except BaseException as raised:
        _given_back(used, owner)
        if early is not None and not isinstance(raised, KeyboardInterrupt):
            raise early from raised  # the entry's interrupt is the caller's, whatever the block raised
        raise
    _given_back(used, owner)
    if early is not None:
        raise early


def _given_back(guard: _Interrupts, owner: bool) -> None:
    """Each handler restored while `_on` still records, SIGINT last, a cut restore run again; then `closed`, so one
    a cut left in place forwards. The mask went back at the swap's end."""
    if not owner:
        return
    order = sorted(guard.saved, key=lambda sig: sig == signal.SIGINT)  # UX-1700: a pending one runs under `_on`
    late = None
    try:
        for _ in range(_TRIES):
            try:
                for sig in order:
                    signal.signal(sig, guard.saved[sig])
                break
            except BaseException as raised:
                late = late or raised
    finally:
        guard.closed = True
    if guard.pending:  # one: each later interrupt would cut the caller's own cleanup; a TERM outranks
        signal.raise_signal(signal.SIGTERM if signal.SIGTERM in guard.pending else guard.pending[0])
    if late is not None:
        raise late


def _completed(step, *args) -> Optional[BaseException]:
    """UX-1535: `step` run until it returns, at most `_TRIES` times; the first raise it met, or None."""
    first = None
    for _ in range(_TRIES):
        try:
            step(*args)
            return first
        except BaseException as raised:
            first = first or raised
    return first


def _written_since(path: str, offset: int, wanted: dict) -> bool:
    """UX-1558: whether a row holding every item of `wanted` landed past `offset`; a ledger that cannot be read says no."""
    try:
        with open(path, "rb", opener=regular_file) as handle:
            handle.seek(offset)
            lines = handle.read().split(b"\n")
    except OSError:
        return False
    rows = (row for line in lines for row in line_rows(line))
    return any(isinstance(row, dict) and wanted.items() <= row.items() for row in rows)


def _ledger_size(path: Optional[str]) -> int:
    try:
        return os.stat(path).st_size if path else 0
    except OSError:
        return 0


class PoolShutdown:
    """UX-1462 review 4: the one shutdown order `run_traced_build` uses. Every writer of the shared vault
    stops before the last final row is read: admission first (its stop sends `unsent` home), then the
    controller (its tick grows and withdraws), then the broker, whose row is the definitive one. A thread
    past its join makes every later row unknown; admission's unpaid tokens are owed in the broker's.
    `close` is the teardown: an fd a live thread may still use is closed by that thread, not under it."""

    def __init__(self, controller, broker, admission):
        self.controller, self.broker, self.admission = controller, broker, admission
        self._begun: dict = {}  # UX-1526: loop -> its step's outcome, written once worker.stop is entered
        self._unrecorded: dict = {}  # UX-1655: loop -> (ledger offset, error) of a raised stop whose rows may be unwritten

    def stop(self) -> None:
        """Each step not yet begun runs; one that raises makes each later row unknown, and `close` still follows.
        A BaseException in a step sets that worker's `_stop`, lets the rest run, then the first is re-raised."""
        with _teardown_signals() as interrupts:  # UX-1535: only a worker's own stop can be interrupted
            self._stop_each(interrupts)

    def _stop_each(self, interrupts: _Interrupts) -> None:
        unknown, first = None, None
        for loop, worker in (("admission", self.admission), ("pool", self.controller), ("broker", self.broker)):
            if worker is None:
                continue
            try:
                if loop not in self._begun:
                    peers = {} if loop == "admission" else {"peer_unknown": unknown}
                    if loop == "broker":
                        peers["peer_unsent"] = self.admission.unsent if self.admission is not None else 0
                    self._step(worker, loop, interrupts, **peers)
                elif loop in self._unrecorded:  # UX-1655: a raise cut its rows short; a later stop writes them
                    late = _completed(self._record, worker, loop)
                    if late is not None:
                        raise late
                stopped = None if worker.stopped else _OUTLIVED  # review 5: its row may be refused
                unknown = self._begun[loop] or unknown or getattr(worker, "unknown", None) or stopped
            except BaseException as raised:
                first, unknown = first or raised, unknown or _STOP_RAISED
                late = _completed(worker._stop.set)  # its thread exits at its next check, closing what it holds
                first = first or late
        if first is not None:
            raise first

    def _step(self, worker, loop: str, interrupts: _Interrupts, **peers) -> None:
        outcome, since = _STOP_RAISED, _ledger_size(worker.ledger_path)
        try:
            worker._stop.set()  # UX-1701: here `_on` records; a raise inside the step would strand the Event's lock
            interrupts.cut(worker.stop, **peers)
            outcome = None
        except BaseException as exc:  # UX-1558: an interrupt leaves the same error row and a final row naming it
            self._begun[loop] = outcome
            self._unrecorded[loop] = (since, _error_text(exc))
            late = _completed(self._record, worker, loop)  # UX-1655: a raise at its own append runs it again
            if not isinstance(exc, Exception):
                raise  # an interrupt reaches `stop`, which finishes the order before re-raising it
            if late is not None:
                raise late from exc
        finally:
            self._begun.setdefault(loop, outcome)

    def _record(self, worker, loop: str) -> None:
        """UX-1558: the error row and, unless its loop wrote one, a final row naming it - each written once."""
        since, error = self._unrecorded[loop]
        path, source = worker.ledger_path, _FINAL_SOURCE[loop]
        if path and not _written_since(path, since, {"event": "error", "loop": f"{loop}-stop"}):
            _append_row(path, {"event": "error", "loop": f"{loop}-stop", "error": error, "t": time.time()})
        if source is not None and path and not _written_since(path, since, {"event": "final", "source": source}):
            row = {"event": "final", "source": source} | _UNREAD | {"balanced": None, "unknown": _STOP_RAISED}
            _append_row(path, row | {"t": time.time()})
        del self._unrecorded[loop]

    def close(self, *fds: Optional[int]) -> None:
        """Each fd closed now, or - while any pool thread outlives its join - handed to those threads, the
        last of which closes it as it exits: a resumed worker never writes into a reused fd number."""
        with _teardown_signals():  # UX-1535: no real signal cuts the close short; one arriving waits for its end
            self._close(fds)

    def _close(self, fds: tuple) -> None:
        workers = (self.admission, self.controller, self.broker)
        threads = [getattr(worker, name, None) for worker in workers for name in ("_thread", "_audit_thread")]
        with _HANDOFF_LOCK:
            live = {thread for thread in threads if thread is not None and thread.is_alive() and thread not in _EXITED}
            owned = [fd for fd in fds if fd is not None]
            if live:
                _HANDED.extend([(fd, set(live)) for fd in owned])
                return
            seen: dict = {}  # UX-1526 review: each fd's file before any close, so an interrupt closes the rest once
            first = None
            try:
                for fd in owned:
                    seen[fd] = _fd_identity(fd)
                for fd in owned:
                    with contextlib.suppress(OSError):
                        os.close(fd)
            except BaseException as raised:
                first = raised
            for fd in owned:  # UX-1535: a raise cut the pass above short; this one runs to its end
                late = _completed(self._close_if_same, fd, seen)  # run first: `or` would skip it
                first = first or late
            if first is not None:
                raise first

    @staticmethod
    def _close_if_same(fd: int, seen: dict) -> None:
        if fd not in seen or (seen[fd] is not None and _fd_identity(fd) == seen[fd]):
            with contextlib.suppress(OSError):
                os.close(fd)
