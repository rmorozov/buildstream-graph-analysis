"""UX-1535: a second interrupt during pool teardown - one inside `PoolShutdown.close` while it already handles
the first, or one inside `PoolShutdown.stop`'s `except` before it sets the interrupted worker's `_stop` - leaks
no fd and no running worker (the breaker's `closeint3.py` 3,4 and F1, round 182). A real signal in
either waits for the step's end, held by the last two tests.
"""

import json
import os
import signal
import stat
import threading
import time

import pytest

from tests import jobserver_harness
from tools.jobserver import _io, broker, lifecycle, shutdown
from tools.jobserver.lifecycle import Pool, PoolSpec

ELEMENTS = {f"e{i}.bst": "cmake" for i in range(4)}


def _fifo_fds() -> set:
    fds = set()
    for name in os.listdir("/proc/self/fd"):
        try:
            if stat.S_ISFIFO(os.fstat(int(name)).st_mode) and not os.readlink(f"/proc/self/fd/{name}").startswith(
                "pipe:"
            ):
                fds.add(int(name))
        except OSError:
            continue
    return fds


def _spec(tmp_path) -> PoolSpec:
    plan = {element: 10 * i for i, element in enumerate(ELEMENTS)}
    ledger = str(tmp_path / "ledger.jsonl")
    return PoolSpec(4, str(tmp_path), ledger_path=ledger, elements=ELEMENTS, plan=plan, admission=True)


def test_a_second_interrupt_inside_close_leaves_no_fifo_fd_open(tmp_path, monkeypatch):
    before, real, calls = _fifo_fds(), _io._fd_identity, []

    def identity(fd):
        calls.append(fd)
        if len(calls) in (3, 4):  # the first in close's identity pass, the second in its `finally`
            raise KeyboardInterrupt
        return real(fd)

    with pytest.raises(KeyboardInterrupt), Pool(_spec(tmp_path)):
        jobserver_harness.patch_actors(monkeypatch, "_fd_identity", identity)
    left = _fifo_fds() - before
    try:
        assert not left, "the pass after the first interrupt closes every fd the second one cut short"
    finally:
        for fd in left:
            os.close(fd)


class _TwiceInterrupted:
    """A worker's `_stop` whose first two `set` calls raise: one inside the worker's stop, one in the handler."""

    def __init__(self):
        self.event, self.raised = threading.Event(), 0

    def set(self):
        if self.raised < 2:
            self.raised += 1
            raise KeyboardInterrupt
        self.event.set()

    def __getattr__(self, name):
        return getattr(self.event, name)


def test_a_second_interrupt_in_stops_handler_still_stops_the_worker(tmp_path):
    before = _fifo_fds()
    stop = _TwiceInterrupted()
    with pytest.raises(KeyboardInterrupt), Pool(_spec(tmp_path)) as opened:
        opened._controller._stop = stop
    thread = opened._controller._thread
    thread.join(opened._controller.interval_s + 2)  # a worker told to stop exits within one interval
    try:
        assert stop.raised == 2 and not thread.is_alive(), "the handler sets `_stop` again until it lands"
        assert not _fifo_fds() - before, "the fds handed to the worker are closed as it exits"
    finally:
        stop.event.set()
        thread.join(10)


def _as_the_tracer_does(_signum, _frame):
    raise KeyboardInterrupt  # `_sigterm_is_an_interrupt`'s `on_term`


@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGTERM])
def test_a_real_signal_inside_close_waits_for_its_end(tmp_path, monkeypatch, sig):
    before, real, calls = _fifo_fds(), _io._fd_identity, []

    def identity(fd):
        calls.append(fd)
        if len(calls) == 2:
            os.kill(os.getpid(), sig)
        return real(fd)

    handlers = {signal.SIGINT: signal.getsignal(signal.SIGINT), sig: signal.getsignal(sig)}
    if sig == signal.SIGTERM:
        signal.signal(signal.SIGTERM, _as_the_tracer_does)
    try:
        with pytest.raises(KeyboardInterrupt), Pool(_spec(tmp_path)):
            jobserver_harness.patch_actors(monkeypatch, "_fd_identity", identity)
        assert len(calls) == 18, "both passes over the 9 fds ran: the signal waited for close's end"
        assert not _fifo_fds() - before
        expected = _as_the_tracer_does if sig == signal.SIGTERM else signal.default_int_handler
        assert signal.getsignal(sig) is expected, "the handler is given back"
    finally:
        for number, handler in handlers.items():
            signal.signal(number, handler)


def test_a_real_sigint_in_an_interrupted_stops_bookkeeping_waits_for_its_rows(tmp_path, monkeypatch):
    real, appended = shutdown._append_row, []

    def append(path, row):
        appended.append(row)
        if len(appended) == 1:
            os.kill(os.getpid(), signal.SIGINT)
        return real(path, row)

    def stop(*_args, **_kw):
        raise KeyboardInterrupt

    monkeypatch.setattr(broker.Broker, "stop", stop)
    monkeypatch.setattr(shutdown, "_append_row", append)
    with pytest.raises(KeyboardInterrupt), Pool(_spec(tmp_path)):
        pass
    with open(tmp_path / "ledger.jsonl", encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle if line.strip()]
    assert [row["loop"] for row in rows if row.get("event") == "error"] == ["broker-stop"]
    assert rows[-1]["event"] == "final" and rows[-1]["unknown"] == shutdown._STOP_RAISED, "both rows landed"


def test_a_real_sigint_between_the_fds_forgotten_and_closed_waits(tmp_path, monkeypatch):
    before, real, calls = _fifo_fds(), Pool._shutdown, []

    def shutdown_(pool):
        calls.append(pool)
        if len(calls) == 2:  # `_close_fds`: its fds already forgotten, `close` not yet entered
            os.kill(os.getpid(), signal.SIGINT)
        return real(pool)

    monkeypatch.setattr(Pool, "_shutdown", shutdown_)
    with pytest.raises(KeyboardInterrupt), Pool(_spec(tmp_path)):
        pass
    assert not _fifo_fds() - before


def test_a_term_waiting_behind_an_interrupt_is_the_one_re_sent():
    ran, previous = [], signal.getsignal(signal.SIGTERM)

    def on_term(_signum, _frame):
        ran.append("term")
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, on_term)
    try:
        with pytest.raises(KeyboardInterrupt), shutdown._teardown_signals():
            os.kill(os.getpid(), signal.SIGINT)
            os.kill(os.getpid(), signal.SIGTERM)
        assert ran == ["term"], "the tracer reports the TERM it was sent"
    finally:
        signal.signal(signal.SIGTERM, previous)


def test_a_signal_at_the_guards_own_entry_still_waits_for_the_teardown(tmp_path, monkeypatch):
    before, real, calls = _fifo_fds(), signal.pthread_sigmask, []

    def mask(how, signals):
        calls.append(how)
        if len(calls) == 1:  # `Pool.__exit__`'s guard, before its handlers are swapped in
            raise KeyboardInterrupt
        return real(how, signals)

    with pytest.raises(KeyboardInterrupt), Pool(_spec(tmp_path)):
        monkeypatch.setattr(signal, "pthread_sigmask", mask)
    assert not _fifo_fds() - before, "the teardown ran before the entry's interrupt was raised"


def test_a_signal_during_the_handler_restore_leaves_no_handler_swapped(monkeypatch):
    real, previous = signal.signal, signal.getsignal(signal.SIGTERM)

    def restore(sig, handler):
        given = real(sig, handler)
        if sig == signal.SIGINT and handler is signal.default_int_handler:
            os.kill(os.getpid(), signal.SIGINT)  # lands before SIGTERM's handler is given back, unless masked
        return given

    real(signal.SIGTERM, _as_the_tracer_does)
    try:
        with pytest.raises(KeyboardInterrupt), shutdown._teardown_signals():
            monkeypatch.setattr(signal, "signal", restore)
        with pytest.raises(KeyboardInterrupt):
            os.kill(os.getpid(), signal.SIGTERM)  # a TERM after the guard reaches the tracer's handler
            for _ in range(100):
                time.sleep(0.001)
    finally:
        real(signal.SIGTERM, previous)


def test_the_teardown_gives_a_callers_own_mask_back():
    signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGINT])
    try:
        with shutdown._teardown_signals():
            pass
        assert signal.SIGINT in signal.pthread_sigmask(signal.SIG_BLOCK, [])
    finally:
        signal.pthread_sigmask(signal.SIG_UNBLOCK, [signal.SIGINT])


def test_an_entry_interrupt_outranks_an_error_the_block_raises(monkeypatch):
    real, calls = signal.pthread_sigmask, []

    def mask(how, signals):
        calls.append(how)
        if len(calls) == 1:
            raise KeyboardInterrupt
        return real(how, signals)

    monkeypatch.setattr(signal, "pthread_sigmask", mask)
    with pytest.raises(KeyboardInterrupt), shutdown._teardown_signals():
        raise FileNotFoundError("the FIFO's unlink")


def test_an_interrupt_before_the_guard_is_in_place_still_closes(tmp_path, monkeypatch):
    before, real, calls = _fifo_fds(), shutdown._teardown_signals, []

    def guard():
        calls.append(True)
        if len(calls) == 1:  # contextlib's own entry, before the guard's `try`
            raise KeyboardInterrupt
        return real()

    with pytest.raises(KeyboardInterrupt), Pool(_spec(tmp_path)):
        monkeypatch.setattr(lifecycle, "_teardown_signals", guard)
    assert not _fifo_fds() - before


def test_an_early_interrupt_outranks_an_error_the_retried_close_raises(tmp_path, monkeypatch):
    real, calls = shutdown._teardown_signals, []

    def guard():
        calls.append(True)
        if len(calls) == 1:
            raise KeyboardInterrupt
        return real()

    def unlink(_pool):
        raise FileNotFoundError("the FIFO is gone")

    with pytest.raises(KeyboardInterrupt), Pool(_spec(tmp_path)):
        monkeypatch.setattr(lifecycle, "_teardown_signals", guard)
        monkeypatch.setattr(Pool, "_unlink", unlink)


def test_a_signal_another_thread_took_during_the_restore_still_restores_everything(monkeypatch):
    real, previous, raised = signal.signal, signal.getsignal(signal.SIGTERM), []

    def restore(sig, handler):
        given = real(sig, handler)
        if sig == signal.SIGINT and handler is signal.default_int_handler and not raised:
            raised.append(True)  # a worker thread, unmasked, took the SIGINT: its handler runs here anyway
            raise KeyboardInterrupt
        return given

    real(signal.SIGTERM, _as_the_tracer_does)
    try:
        with pytest.raises(KeyboardInterrupt), shutdown._teardown_signals():
            monkeypatch.setattr(signal, "signal", restore)
        assert not set(shutdown._DEFERRED) & signal.pthread_sigmask(signal.SIG_BLOCK, []), "the mask given back"
        with pytest.raises(KeyboardInterrupt):
            os.kill(os.getpid(), signal.SIGTERM)  # a TERM after the guard reaches the tracer's handler
            for _ in range(100):
                time.sleep(0.001)
    finally:
        real(signal.SIGTERM, previous)


def test_an_entry_cut_after_its_mask_still_gives_the_mask_back(monkeypatch):
    real, calls = signal.pthread_sigmask, []

    def mask(how, signals):
        calls.append(how)
        given = real(how, signals)
        if len(calls) == 2:  # the entry's block landed; its own unblock never runs
            raise KeyboardInterrupt
        return given

    monkeypatch.setattr(signal, "pthread_sigmask", mask)
    with pytest.raises(KeyboardInterrupt), shutdown._teardown_signals():
        pass
    assert not set(shutdown._DEFERRED) & real(signal.SIG_BLOCK, [])
