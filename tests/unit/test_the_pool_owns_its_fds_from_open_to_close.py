"""UX-1511: each pool fd is closed once - never under a live pool thread that may use it, never twice,
never left open. A walk of the real `run_traced_build`, one fault per case, 20 distinct: EMFILE at the
k-th proxy, a worker's step held past its join, ENOSPC on each status dump, the FIFO unlink raising, an
interrupt in the build, UX-3779: the k-th pool thread refused, one in a report step after `copy_out`, one from `PoolController.start` inside
`Pool.__enter__` (the tracer's `except KeyboardInterrupt` catches only the build's); UX-1526: one from
each worker's stop, one in a shutdown step before its stop, and an interrupted build whose unlink
raises; UX-1526 review: an interrupt at the k-th close of `PoolShutdown.close`, raised before or after
it. `os.open`/`os.close` are wrapped to book every pool FIFO fd; `/proc/self/fd` is read after;
every started worker is told to stop once. Beside it: the tracer runs each shutdown step once, and
copies its ledger out only after the last.
"""

import errno
import json
import os
import stat
import sys
import threading

import pytest

from tests import jobserver_harness
from tools import bst_native_build_tracer as tracer
from tools import capture_owner
from tools.jobserver import _io, broker, controller
from tools.jobserver import shutdown as shutdown_mod

ELEMENTS = {"leaf-a.bst": "cmake", "giant.bst": "cmake"}
PROXIES = len(ELEMENTS)
STATUS = ("jobserver_status_path", "broker_status_path")
HELD = {
    "controller": (controller.PoolController, "tick"),
    "broker": (broker.Broker, "poll"),
}
STEPS = {"pool": controller.PoolController, "broker": broker.Broker}
FAULTS = {
    "emfile": range(1, PROXIES + 1),
    "refused_thread": (1, 2),
    "held": sorted(HELD),
    "enospc": STATUS,
    "unlink": [None],
    "interrupt": [None],
    "report_interrupt": [None],
    "start_interrupt": [None],
    "stop_interrupt": sorted(STEPS),
    "begin_interrupt": [None],
    "interrupt_unlink": [None],
    "close_interrupt": [("before", 1), ("before", 3), ("after", 2), ("after", 3)],
}
REFUSED = ("emfile", "refused_thread")
INTERRUPTED = ("report_interrupt", "start_interrupt", "stop_interrupt", "begin_interrupt", "close_interrupt")


CASES = [(kind, arg) for kind in sorted(FAULTS) for arg in FAULTS[kind]]  # each once


def fault(seed: int) -> tuple:
    return CASES[seed % len(CASES)]


def refuse_a_dump(monkeypatch, target: str) -> None:
    """ENOSPC from the status dump into `target` (or its temp file), after half of it was written."""
    real = json.dump

    def dump(row, handle, *args, **kw):
        try:
            where = os.readlink(f"/proc/self/fd/{handle.fileno()}")
        except (OSError, ValueError):
            where = ""
        if where.startswith(target):
            handle.write('{"pool_size"')
            handle.flush()
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(row, handle, *args, **kw)

    monkeypatch.setattr(tracer.json, "dump", dump)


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


class Books:
    """Every pool FIFO fd's open and close, the pool threads, and each close a pool thread could still race."""

    def __init__(self, monkeypatch, root: str, emfile_at=None, refuse_at=None):
        self.open, self.closed, self.opens, self.problems, self.by_worker = {}, {}, 0, [], 0
        self.threads, self.exited, self.started, self.stops, self.asked = [], set(), set(), {}, 0
        real_open, real_close, real_start, real_exits = os.open, os.close, threading.Thread.start, _io._thread_exits
        proxies = [0]

        def opened(path, flags, *args, **kwargs):
            if str(path).endswith(".fifo"):
                proxies[0] += 1
                if proxies[0] == emfile_at:
                    raise OSError(errno.EMFILE, "Too many open files")
            fd = real_open(path, flags, *args, **kwargs)
            self.closed.pop(fd, None)
            if str(path).startswith(root) and stat.S_ISFIFO(os.fstat(fd).st_mode):
                self.open[fd], self.opens = str(path), self.opens + 1
            return fd

        def close(fd):
            if fd in self.open:
                me = threading.current_thread()
                live = [t for t in self.threads if t.is_alive() and t is not me and t not in self.exited]
                if live:
                    self.problems.append(f"{self.open[fd]} closed under {len(live)} live pool thread(s)")
                self.closed[fd], self.by_worker = self.open.pop(fd), self.by_worker + (me in self.threads)
            elif fd in self.closed:
                self.problems.append(f"{self.closed[fd]} closed twice")
            return real_close(fd)

        def start(thread):
            worker = getattr(getattr(thread, "_target", None), "__self__", None)
            if isinstance(worker, tuple(c for c, _ in HELD.values())):
                self.asked += 1
                if self.asked == refuse_at:
                    raise RuntimeError("can't start new thread")  # what pids.max and RLIMIT_NPROC raise
                self.threads.append(thread)
                self.started.add(worker)
            return real_start(thread)

        def exits():
            self.exited.add(threading.current_thread())
            real_exits()

        monkeypatch.setattr(os, "open", opened)
        monkeypatch.setattr(os, "close", close)
        monkeypatch.setattr(threading.Thread, "start", start)
        jobserver_harness.patch_actors(monkeypatch, "_thread_exits", exits)

    def count_stops(self, monkeypatch):
        """Outermost, so a stop a fault interrupts on entry is still a stop told."""
        for cls in STEPS.values():

            def stop(worker, *args, _real=cls.stop, **kw):
                self.stops[worker] = self.stops.get(worker, 0) + 1
                return _real(worker, *args, **kw)

            monkeypatch.setattr(cls, "stop", stop)


def _capture(tmp_path, monkeypatch, popen, **kwargs):
    for name in ("compile_hook", "compile_token", "compile_jsgate", "probe_bwrap_shim"):
        monkeypatch.setattr(tracer, name, lambda _path: None)
    monkeypatch.setattr(tracer, "install_bwrap_shim", lambda _dir: "/usr/bin/bwrap")
    monkeypatch.setattr(tracer.subprocess, "Popen", popen)
    (tmp_path / "proj").mkdir(exist_ok=True)
    (tmp_path / "plan.json").write_text("{}", encoding="utf-8")
    kwargs["plan_path"] = str(tmp_path / "plan.json")  # a plan starts the Broker
    deps = dict.fromkeys(ELEMENTS, [])
    trace = str(tmp_path / "trace.log")
    project = str(tmp_path / "proj")
    return tracer.run_traced_build(
        project, ["bst", "build", "all.bst"], trace, jobserver=4, element_kinds=ELEMENTS, element_deps=deps, **kwargs
    )


class _Build:
    def __init__(self, entered=None, raises=None):
        self.entered, self.raises, self.ran = entered, raises, False

    def __call__(self, cmd, cwd=None, env=None, **_kw):
        self.ran, self.env = True, env
        if self.raises is not None:
            capture_owner.current().began = True  # its wait is what raises
            raise self.raises
        if self.entered is not None:
            assert self.entered.wait(5), "the held worker never reached its step"
        return self

    def wait(self):
        return 0


def _interrupt_close(monkeypatch, when: str, k: int) -> None:
    """A KeyboardInterrupt at `PoolShutdown.close`'s k-th `os.close`, before the close or after it."""
    booked, counted = os.close, []

    def close(fd):
        if sys._getframe(1).f_code is not shutdown_mod.PoolShutdown._close.__code__ or len(counted) >= k:
            return booked(fd)
        counted.append(fd)
        if len(counted) < k:
            return booked(fd)
        if when == "after":
            booked(fd)
        raise KeyboardInterrupt

    monkeypatch.setattr(os, "close", close)


@pytest.mark.parametrize("seed", range(len(CASES)))
def test_each_pool_fd_is_closed_once_never_under_a_live_thread_never_left_open(tmp_path, monkeypatch, seed):
    kind, arg = fault(seed)
    before = _fifo_fds()
    books = Books(
        monkeypatch,
        str(tmp_path),
        emfile_at=arg if kind == "emfile" else None,
        refuse_at=arg if kind == "refused_thread" else None,
    )
    entered, release = threading.Event(), threading.Event()
    build, kwargs, expected = _Build(), {}, None
    if kind == "held":
        jobserver_harness.patch_actors(monkeypatch, "_STOP_GRACE_S", 0.05)
        cls, step = HELD[arg]
        real = getattr(cls, step)

        def held(self, *args, **kw):
            if threading.current_thread() in books.threads and not entered.is_set():
                entered.set()
                release.wait(10)
            return real(self, *args, **kw)

        monkeypatch.setattr(cls, step, held)
        build = _Build(entered=entered)
    elif kind == "enospc":
        kwargs, expected = {arg: str(tmp_path / arg)}, errno.ENOSPC
        refuse_a_dump(monkeypatch, kwargs[arg])
    elif kind in REFUSED:  # UX-3779: the pool goes, the build does not
        kwargs["pool_refused"] = []
    elif kind == "stop_interrupt":
        cls, told = STEPS[arg], []
        real_stop = cls.stop

        def interrupted_stop(self, *args, **kw):
            if not told:
                told.append(self)
                raise KeyboardInterrupt
            return real_stop(self, *args, **kw)

        monkeypatch.setattr(cls, "stop", interrupted_stop)
    elif kind == "begin_interrupt":
        real_step, begun = shutdown_mod.PoolShutdown._step, []

        def interrupted_step(self, *args, **kw):
            if not begun:
                begun.append(args)
                raise KeyboardInterrupt  # in the step, before its worker's stop is entered
            return real_step(self, *args, **kw)

        monkeypatch.setattr(shutdown_mod.PoolShutdown, "_step", interrupted_step)
    if kind in ("unlink", "interrupt_unlink"):
        real_remove = os.remove

        def remove(path, *args, **kw):
            if os.path.basename(str(path)) == "jobserver":
                raise PermissionError(errno.EACCES, "refused", str(path))
            return real_remove(path, *args, **kw)

        monkeypatch.setattr(os, "remove", remove)
        expected = errno.EACCES if kind == "unlink" else None
    if kind == "report_interrupt":
        # past `copy_out`, where the tracer's `except KeyboardInterrupt` no longer stands
        def interrupted(*_args, **_kw):
            raise KeyboardInterrupt

        monkeypatch.setattr(tracer, "lto_preflight_warnings", interrupted)
    elif kind == "start_interrupt":

        def start(self):
            raise KeyboardInterrupt

        monkeypatch.setattr(controller.PoolController, "start", start)
    elif kind in ("interrupt", "interrupt_unlink"):
        build = _Build(raises=KeyboardInterrupt())
    elif kind == "close_interrupt":
        _interrupt_close(monkeypatch, *arg)
    books.count_stops(monkeypatch)
    try:
        if kind in INTERRUPTED:  # one cut before the teardown's guard is still a bare interrupt
            with pytest.raises(KeyboardInterrupt if kind == "start_interrupt" else tracer.CaptureInterrupted):
                _capture(tmp_path, monkeypatch, build, **kwargs)
        elif kind in ("interrupt", "interrupt_unlink"):
            with pytest.raises(tracer.CaptureInterrupted) as raised:
                _capture(tmp_path, monkeypatch, build, **kwargs)
            if kind == "interrupt_unlink":
                cause = raised.value.__cause__
                assert isinstance(cause, PermissionError) and cause.errno == errno.EACCES, repr(cause)
        elif expected is None:
            assert _capture(tmp_path, monkeypatch, build, **kwargs) == 0
        else:
            with pytest.raises(OSError) as raised:
                _capture(tmp_path, monkeypatch, build, **kwargs)
            assert raised.value.errno == expected, raised.value
    finally:
        release.set()
        for thread in books.threads:
            thread.join(5)
    assert books.opens >= 1 and build.ran is (kind != "start_interrupt"), (kind, arg, books.opens)
    assert books.problems == [], (kind, arg)
    assert len(kwargs.get("pool_refused", [])) == (kind in REFUSED), (kind, arg)
    assert not [thread for thread in books.threads if thread.is_alive()], (kind, arg)
    if kind in REFUSED:
        assert not (tmp_path / "jobserver").exists() and "BST_TRACE_JOBSERVER" not in build.env, build.env
    assert all(books.stops.get(worker) == 1 for worker in books.started), (kind, arg, books.stops)
    assert set(books.stops.values()) <= {1}, f"a worker told to stop twice ({kind}, {arg})"
    if kind != "stop_interrupt":  # an interrupted worker may still be exiting when `close` runs
        assert (books.by_worker > 0) is (kind == "held"), "a worker past its join closes its own fds as it exits"
    assert books.open == {}, f"left open: {sorted(books.open.values())} ({kind}, {arg})"
    assert _fifo_fds() - before == set(), (kind, arg)


def test_the_walk_draws_each_fault_and_argument_once():
    drawn = [fault(seed) for seed in range(len(CASES))]
    assert len(set(drawn)) == len(drawn) == sum(map(len, FAULTS.values())), drawn
    assert {kind for kind, _ in drawn} == set(FAULTS)


def test_the_tracer_stops_the_pool_once_and_copies_its_ledger_out_after(tmp_path, monkeypatch):
    steps, real = [], shutdown_mod.PoolShutdown._step

    def step(self, worker, loop, *args, **peers):
        steps.append(loop)
        return real(self, worker, loop, *args, **peers)

    monkeypatch.setattr(shutdown_mod.PoolShutdown, "_step", step)
    ledger = tmp_path / "ledger.jsonl"
    assert _capture(tmp_path, monkeypatch, _Build(), jobserver_ledger_path=str(ledger)) == 0
    assert steps == ["pool", "broker"], "each step once, in PoolShutdown's one order"
    finals = [
        row["source"]
        for row in map(json.loads, filter(str.strip, ledger.read_text().splitlines()))
        if row.get("event") == "final"
    ]
    assert finals == ["controller", "broker"], "the ledger was copied out before the pool's last row"
