"""UX-1462 review 4: a pool worker that outlived `stop()`'s join keeps every fd it may use - the
tracer's teardown hands them to it, and its thread closes them as it exits - so a worker resuming
after teardown never writes into an fd number the process has since reused. Real FIFOs, real
threads, the tracer's own teardown calls; each worker is paused, then resumed after teardown.
"""

import ast
import inspect
import json
import os
import subprocess
import threading
import types

import pytest

from tools import bst_native_build_tracer as tracer
from tools.jobserver import pool

CEILING = 4  # the vault holds CEILING - 1


def _psi(tmp_path, **extra):
    return {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem")} | extra


def _pause_tick(monkeypatch, worker, step):
    """`worker`'s next tick waits for `release`, then runs `step` - its real work, on its own fds."""
    entered, release = threading.Event(), threading.Event()

    def tick(*_args):
        entered.set()
        release.wait(10)
        step()

    monkeypatch.setattr(worker, "tick", tick)
    return entered, release


def _broker(tmp_path, monkeypatch, vault):
    proxies = pool.create_jobserver_proxies(str(tmp_path / "px"), {"a.bst": "make"})
    broker = pool.Broker(vault, proxies, {"a.bst": 0}, scratch={"proxies_dir": str(tmp_path / "px")})
    broker.note_running("a.bst", max_jobs=CEILING)
    broker.tick()
    entered, release = threading.Event(), threading.Event()
    real = os.write

    def write(fd, data):  # paused inside the exit refund's vault write
        if fd == vault and threading.current_thread() is broker._thread and not entered.is_set():
            entered.set()
            release.wait(10)
        return real(fd, data)

    monkeypatch.setattr(pool.os, "write", write)
    (tmp_path / "px" / "a.bst.done").touch()
    return pool.PoolShutdown(None, broker, None), broker, list(proxies.values()), entered, release


def _controller(tmp_path, monkeypatch, vault):
    os.read(vault, CEILING - 2)  # the pool opened at 1, room to grow
    pc = pool.PoolController(vault, CEILING, CEILING, None, _psi(tmp_path, seed=1))
    pc._below_streak = 1
    real = pc.tick
    entered, release = _pause_tick(monkeypatch, pc, lambda: real(0.0))  # the `+` that grows the pool
    return pool.PoolShutdown(pc, None, None), pc, [], entered, release


def _controller_audit(tmp_path, monkeypatch, vault):
    """The controller's audit thread, paused, then refunding a dead holder's three into the vault."""
    ledger = tmp_path / "ledger.jsonl"
    proc = subprocess.Popen(["true"])
    proc.wait()
    os.read(vault, CEILING - 1)
    row = {"event": "acquire", "tool": "ld.lld", "pid": proc.pid, "tokens": CEILING - 1, "t": 1.0}
    ledger.write_text(json.dumps(row | {"inv": "", "pidns": "", "element": ""}) + "\n", encoding="utf-8")
    pc = pool.PoolController(vault, CEILING, CEILING, str(ledger), _psi(tmp_path))
    real = pc.audit_leaks
    entered, release = threading.Event(), threading.Event()

    def audit():
        if threading.current_thread() is pc._audit_thread and not entered.is_set():
            entered.set()
            release.wait(10)
        return real()

    monkeypatch.setattr(pc, "audit_leaks", audit)
    monkeypatch.setattr(pc, "tick", lambda *_args: None)
    return pool.PoolShutdown(pc, None, None), pc, [], entered, release


def _admission(tmp_path, monkeypatch, vault):
    proxies = pool.create_jobserver_proxies(str(tmp_path / "ax"), {"a.bst": "make"})
    requests = tmp_path / "ax" / "requests.jsonl"
    requests.write_text('{"element": "a.bst", "pid": 7, "t": 0}\n', encoding="utf-8")
    admission = pool.AdmissionBroker(vault, proxies, {"a.bst": 0}, str(requests))
    real = admission.tick
    entered, release = _pause_tick(monkeypatch, admission, real)  # the grant into a.bst's proxy
    return pool.PoolShutdown(None, None, admission), admission, list(proxies.values()), entered, release


@pytest.mark.parametrize(
    "make",
    [_broker, _controller, _controller_audit, _admission],
    ids=["broker", "controller", "controller-audit", "admission"],
)
def test_a_worker_resuming_after_teardown_writes_into_no_reused_fd(tmp_path, monkeypatch, make):
    path, vault, _ = pool.open_jobserver(CEILING, str(tmp_path))
    monkeypatch.setattr(pool, "_STOP_GRACE_S", 0.05)
    shutdown, worker, proxies, entered, release = make(tmp_path, monkeypatch, vault)
    worker.interval_s = 0.01
    worker.start()
    assert entered.wait(5), "the worker is inside its step"
    shutdown.stop()
    assert worker.stopped is False, "the join timed out"
    shutdown.close(*proxies)  # `run_traced_build`'s teardown, in its order
    shutdown.close(vault)
    pool.close_jobserver(path, None)
    probes = [os.open(tmp_path / f"probe-{i}", os.O_RDWR | os.O_CREAT) for i in range(len(proxies) + 3)]
    release.set()
    for thread in (worker._thread, getattr(worker, "_audit_thread", None)):
        if thread is not None:
            thread.join(5)
            assert not thread.is_alive()
    landed = {i: os.pread(fd, 64, 0) for i, fd in enumerate(probes)}
    assert landed == dict.fromkeys(range(len(probes)), b""), "a resumed worker wrote into a reused fd number"
    for fd in [vault, *proxies]:
        with pytest.raises(OSError):
            os.fstat(fd)  # closed by the worker's thread as it exited, not leaked
    for fd in probes:
        os.close(fd)


def test_a_thread_past_its_exit_hand_off_is_not_handed_an_fd(tmp_path):
    """Alive, but its last act already run: an fd handed it would never close."""
    exited, hold = threading.Event(), threading.Event()

    def run():
        pool._thread_exits()
        exited.set()
        hold.wait(10)

    thread = threading.Thread(target=run)
    thread.start()
    assert exited.wait(5)
    fd = os.open(tmp_path / "fd", os.O_RDWR | os.O_CREAT)
    pool.PoolShutdown(None, types.SimpleNamespace(_thread=thread), None).close(fd)
    hold.set()
    thread.join(5)
    with pytest.raises(OSError):
        os.fstat(fd)


def test_an_fd_handed_to_two_threads_closes_when_the_second_exits(tmp_path):
    exit_first, exit_second, first_done = threading.Event(), threading.Event(), threading.Event()

    def run(go, done=None):
        go.wait(10)
        pool._thread_exits()
        if done is not None:
            done.set()

    first = threading.Thread(target=run, args=(exit_first, first_done))
    second = threading.Thread(target=run, args=(exit_second,))
    first.start()
    second.start()
    fd = os.open(tmp_path / "fd", os.O_RDWR | os.O_CREAT)
    pool.PoolShutdown(types.SimpleNamespace(_thread=first, _audit_thread=second), None, None).close(fd)
    exit_first.set()
    assert first_done.wait(5)
    os.fstat(fd)  # still open: the second thread may still use it
    exit_second.set()
    first.join(5)
    second.join(5)
    with pytest.raises(OSError):
        os.fstat(fd)


def test_run_traced_build_closes_the_pool_fds_only_through_the_shutdown():
    tree = ast.parse(inspect.getsource(tracer.run_traced_build))
    calls = [ast.unparse(node) for node in ast.walk(tree) if isinstance(node, ast.Call)]
    assert [call for call in calls if call.startswith("shutdown.close(")] == [
        "shutdown.close(*proxy_fds.values(), *admission_proxy_fds.values(), jobserver_fd)"
    ]
    assert [call for call in calls if call.startswith("close_jobserver(")] == ["close_jobserver(jobserver_fifo, None)"]
    assert not [call for call in calls if call.startswith("os.close(")], "no pool fd closed under a live worker"
    at = {ast.unparse(node): node.lineno for node in ast.walk(tree) if isinstance(node, ast.Call)}
    closes = [line for call, line in at.items() if call.startswith(("shutdown.close(", "close_jobserver("))]
    assert at["shutdown.stop()"] < min(closes), "every worker stopped (or found alive) before any fd is closed"
    teardown = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Try)
        and [ast.unparse(step) for step in node.finalbody]
        == [
            "shutdown.close(*proxy_fds.values(), *admission_proxy_fds.values(), jobserver_fd)",
            "close_jobserver(jobserver_fifo, None)",
        ]
    ]
    assert len(teardown) == 1, "the fds and the FIFO go in one finally"
    covered = "\n".join(ast.unparse(step) for step in teardown[0].body)
    for step in (
        "shutdown.stop()",
        "copy_out()",
        "jobserver_status_path",
        "broker_status_path",
        "admission_status_path",
    ):
        assert step in covered, f"{step} raising must not skip the teardown (UX-1462 review 5)"
