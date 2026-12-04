"""UX-1535: a second interrupt during pool teardown - one inside `PoolShutdown.close` while it already handles
the first, or one inside `PoolShutdown.stop`'s `except` before it sets the interrupted worker's `_stop` - leaks
today. Both are pinned at the leak (the breaker's `closeint3.py` 3,4 and F1, round 182): each asserts what
leaks now, turns red once fixed, and then becomes the guard.
"""

import os
import stat
import threading

import pytest

from tests import jobserver_harness
from tools.jobserver import _io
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


def test_1535_a_second_interrupt_inside_close_leaves_every_fifo_fd_open(tmp_path, monkeypatch):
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
        assert len(left) == 9, "UX-1535 fixed? this pin becomes the guard: every fd closed"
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


def test_1535_a_second_interrupt_in_stops_handler_leaves_the_worker_running(tmp_path):
    before = _fifo_fds()
    stop = _TwiceInterrupted()
    with pytest.raises(KeyboardInterrupt), Pool(_spec(tmp_path)) as opened:
        opened._controller._stop = stop
    thread = opened._controller._thread
    thread.join(opened._controller.interval_s + 2)  # a worker told to stop exits within one interval
    try:
        assert stop.raised == 2 and thread.is_alive(), "UX-1535 fixed? this pin becomes the guard: the worker stops"
        assert _fifo_fds() - before, "UX-1535 fixed? the fds handed to the running worker are closed"
    finally:
        stop.event.set()
        thread.join(10)
