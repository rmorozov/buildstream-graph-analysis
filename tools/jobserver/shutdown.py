"""UX-1462 review 4: `PoolShutdown`, the one stop order and the one fd close."""

import contextlib
import os
import signal
import threading
import time
from typing import Optional

from ._io import _EXITED, _HANDED, _HANDOFF_LOCK, _OUTLIVED, _UNREAD, _append_row, _error_text, _fd_identity
from ._jsonl import line_rows, regular_file

_STOP_RAISED = "a pool worker's stop() raised: what it moved after its last row is unread"

_FINAL_SOURCE = {"admission": None, "pool": "controller", "broker": "broker"}  # the final row each loop writes

_DEFERRED = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)  # UX-1535: the signals a Python handler turns into raises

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


@contextlib.contextmanager
def _teardown_signals():
    """UX-1535: an `_Interrupts` over the block, its handlers swapped in and out with the signals masked. A signal
    that lands while they are swapped in waits for the block's end like one inside it."""
    guard, owner, early, before = None, False, None, None
    try:
        guard = _Interrupts()
        if threading.current_thread() is threading.main_thread():
            outer = {getattr(signal.getsignal(sig), "__self__", None) for sig in _DEFERRED}
            nested = next((found for found in outer if isinstance(found, _Interrupts) and not found.closed), None)
            if nested is not None:
                guard = nested
            else:
                owner, before = True, signal.pthread_sigmask(signal.SIG_BLOCK, [])
                signal.pthread_sigmask(signal.SIG_BLOCK, _DEFERRED)
                for sig in _DEFERRED:
                    if callable(signal.getsignal(sig)):
                        guard.saved[sig] = signal.signal(sig, guard._on)
                signal.pthread_sigmask(signal.SIG_SETMASK, before)
    except BaseException as raised:
        early = raised
    guard = guard or _Interrupts()
    try:
        yield guard
    except BaseException as raised:
        _given_back(guard, owner, before)
        if early is not None and not isinstance(raised, KeyboardInterrupt):
            raise early from raised  # the entry's interrupt is the caller's, whatever the block raised
        raise
    _given_back(guard, owner, before)
    if early is not None:
        raise early


def _given_back(guard: _Interrupts, owner: bool, before) -> None:
    """A mask blocks this thread only, so a restore another thread's signal cuts short leaves a handler that forwards:
    the mask goes back first, then each handler."""
    if not owner:
        return
    if before is not None:
        signal.pthread_sigmask(signal.SIG_SETMASK, before)  # while `_on` still records: nothing raises here
    guard.closed = True

    def restore():
        for sig, handler in guard.saved.items():
            signal.signal(sig, handler)

    late = None
    try:
        restore()
    except BaseException as raised:  # what it left in place forwards; the mask went back first
        late = raised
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


def _final_since(path: str, offset: int, source: str) -> bool:
    """UX-1558: whether `source` wrote its final row past `offset`; a ledger that cannot be read says no."""
    try:
        with open(path, "rb", opener=regular_file) as handle:
            handle.seek(offset)
            lines = handle.read().split(b"\n")
    except OSError:
        return False
    rows = (row for line in lines for row in line_rows(line))
    return any(isinstance(row, dict) and row.get("event") == "final" and row.get("source") == source for row in rows)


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
            with interrupts.step():
                worker.stop(**peers)
            outcome = None
        except BaseException as exc:  # UX-1558: an interrupt leaves the same error row and a final row naming it
            self._begun[loop] = outcome
            _append_row(
                worker.ledger_path,
                {"event": "error", "loop": f"{loop}-stop", "error": _error_text(exc), "t": time.time()},
            )
            source = _FINAL_SOURCE[loop]
            if source is not None and worker.ledger_path and not _final_since(worker.ledger_path, since, source):
                row = {"event": "final", "source": source} | _UNREAD | {"balanced": None, "unknown": _STOP_RAISED}
                _append_row(worker.ledger_path, row | {"t": time.time()})
            if not isinstance(exc, Exception):
                raise  # an interrupt reaches `stop`, which finishes the order before re-raising it
        finally:
            self._begun.setdefault(loop, outcome)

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
