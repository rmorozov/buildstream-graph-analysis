"""UX-1458: a tick that raises costs that tick, not the thread - each of
the four jobserver loops writes an `error` row and runs on; a ledger the
disk refuses (ENOSPC) loses rows, never tokens or the thread. Real FIFOs.
"""

import builtins
import errno
import json
import os
import time
import types

import pytest

from tests import jobserver_harness
from tools.jobserver import _io
from tools.jobserver import admission as admission_mod
from tools.jobserver import broker as broker_mod
from tools.jobserver import controller as controller_mod

_FAST = 0.02


def _rows(path):
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _fail_first(monkeypatch, owner, name, times=1):
    """`owner.name` raises `times` times, then runs as itself."""
    real = getattr(owner, name)
    calls = []

    def flaky(*args, **kwargs):
        calls.append(1)
        if len(calls) <= times:
            raise RuntimeError("scripted tick failure")
        return real(*args, **kwargs)

    monkeypatch.setattr(owner, name, flaky)
    return calls


def _no_space(monkeypatch, path):
    """Every append to `path` raises ENOSPC, as a full disk does."""
    real = builtins.open

    def full(file, mode="r", *args, **kwargs):
        if str(file) == str(path) and "a" in mode:
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(file, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", full)


def _run_for(owner, thread_attr="_thread", seconds=10 * _FAST):
    owner.start()
    time.sleep(seconds)
    alive = getattr(owner, thread_attr).is_alive()
    owner.stop()
    return alive


def _controller(tmp_path, **paths):
    path, vault, _ = _io.open_jobserver(4, str(tmp_path))
    controller = controller_mod.PoolController(
        vault, 4, ledger_path=str(tmp_path / "ledger.jsonl"), psi_paths=paths, capacity=4
    )
    controller.interval_s = _FAST
    return controller


def _broker(tmp_path):
    path, vault, _ = _io.open_jobserver(4, str(tmp_path))
    proxies = _io.create_jobserver_proxies(str(tmp_path / "px"), {"a.bst": "make"})
    broker = broker_mod.Broker(vault, proxies, {"a.bst": 1}, ledger_path=str(tmp_path / "ledger.jsonl"))
    broker.interval_s = _FAST
    return broker, vault, proxies


def _admission(tmp_path):
    path, vault, _ = _io.open_jobserver(4, str(tmp_path))
    proxies = _io.create_jobserver_proxies(str(tmp_path / "ax"), {"a.bst": "make"})
    requests = tmp_path / "requests.jsonl"
    requests.write_text('{"element":"a.bst","pid":7,"t":1}\n', encoding="utf-8")
    broker = admission_mod.AdmissionBroker(vault, proxies, {"a.bst": 1}, str(requests), str(tmp_path / "ledger.jsonl"))
    broker.interval_s = _FAST
    return broker, vault, proxies


def test_the_pool_loop_survives_a_failing_tick(tmp_path, monkeypatch):
    controller = _controller(tmp_path, broker_owns_audit=True)
    calls = _fail_first(monkeypatch, controller, "tick")
    assert _run_for(controller), "the pool thread died on one failing tick"
    assert len(calls) > 2, "ticks ran on after the failure"
    errors = [row for row in _rows(controller.ledger_path) if row.get("event") == "error"]
    assert [(row["loop"], row["error"]) for row in errors] == [("pool", "RuntimeError: scripted tick failure")]


def test_the_audit_loop_survives_a_failing_audit(tmp_path, monkeypatch):
    jobserver_harness.patch_actors(monkeypatch, "JOBSERVER_AUDIT_INTERVAL_S", _FAST)
    controller = _controller(tmp_path)
    calls = _fail_first(monkeypatch, controller, "audit_leaks")
    assert _run_for(controller, "_audit_thread"), "the audit thread died on one failing audit"
    assert len(calls) > 2
    assert [row["loop"] for row in _rows(controller.ledger_path) if row.get("event") == "error"] == ["audit"]


def test_the_broker_loop_survives_a_failing_poll(tmp_path, monkeypatch):
    broker, vault, proxies = _broker(tmp_path)
    calls = _fail_first(monkeypatch, broker, "poll")
    assert _run_for(broker), "the broker thread died on one failing poll"
    assert len(calls) > 2
    assert [row["loop"] for row in _rows(broker.ledger_path) if row.get("event") == "error"] == ["broker"]


def test_the_admission_loop_survives_a_failing_tick(tmp_path, monkeypatch):
    broker, vault, proxies = _admission(tmp_path)
    calls = _fail_first(monkeypatch, broker, "tick")
    assert _run_for(broker), "the admission thread died on one failing tick"
    assert broker.grants == 1, "the request was granted after the failure"
    assert len(calls) > 2
    assert [row["loop"] for row in _rows(broker.ledger_path) if row.get("event") == "error"] == ["admission"]


@pytest.mark.parametrize("loop", ["pool", "audit", "broker", "admission"])
def test_a_full_disk_kills_no_loop(tmp_path, monkeypatch, loop):
    """The error row itself cannot land either: the thread still lives."""
    jobserver_harness.patch_actors(monkeypatch, "JOBSERVER_AUDIT_INTERVAL_S", _FAST)
    if loop in ("pool", "audit"):
        owner = _controller(tmp_path)
        if loop == "pool":
            _fail_first(monkeypatch, owner, "tick", times=3)
        else:
            _fail_first(monkeypatch, owner, "audit_leaks", times=3)
    elif loop == "broker":
        owner, _, _ = _broker(tmp_path)
        _fail_first(monkeypatch, owner, "poll", times=3)
    else:
        owner, _, _ = _admission(tmp_path)
        _fail_first(monkeypatch, owner, "tick", times=3)
    _no_space(monkeypatch, owner.ledger_path)
    assert _run_for(owner, "_audit_thread" if loop == "audit" else "_thread"), f"ENOSPC killed the {loop} loop"


def test_a_full_disk_loses_no_pool_tick(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "cpu_count", lambda: 16)  # a big host must not make 9.0 busy cores "under capacity"
    controller = _controller(tmp_path, broker_owns_audit=True)
    _no_space(monkeypatch, controller.ledger_path)
    for _ in range(2):
        row = controller.tick(busy_cores=9.0, psi_some10=0.0, psi_mem10=0.0)
    assert (row["action"], controller.pool) == ("withdraw", 1), "both withdrawals counted though no row landed"


def test_a_full_disk_loses_no_broker_token(tmp_path, monkeypatch):
    broker, vault, proxies = _broker(tmp_path)
    broker.note_running("a.bst", max_jobs=2)
    _no_space(monkeypatch, broker.ledger_path)
    broker.tick()
    assert broker.granted["a.bst"] == 1
    assert _io._readable_tokens(vault) == 2, "the grant's remainder went back to the vault"


def test_a_full_disk_admits_a_request_once(tmp_path, monkeypatch):
    broker, vault, proxies = _admission(tmp_path)
    _no_space(monkeypatch, broker.ledger_path)
    broker.tick()
    broker.tick()
    assert (broker.grants, _io._readable_tokens(proxies["a.bst"]), _io._readable_tokens(vault)) == (1, 1, 2)


class _Ticks:
    """A stop event that ends the loop after `n` checks and records every wait it is asked for."""

    def __init__(self, n):
        self.left, self.waits = n, []

    def is_set(self):
        self.left -= 1
        return self.left < 0

    def wait(self, seconds):
        self.waits.append(seconds)
        return False


def _scripted(errors):
    """A step raising each of `errors` in turn (`None` succeeds), then succeeding."""
    queue = list(errors)

    def step():
        error = queue.pop(0) if queue else None
        if error:
            raise RuntimeError(error)

    return step


@pytest.mark.parametrize("errors", [[], ["x"] * 5], ids=["passing", "failing"])
def test_every_step_is_paced_by_its_interval(tmp_path, monkeypatch, errors):
    """Counted, not timed: one interval wait per step, failing or not."""
    controller = _controller(tmp_path, broker_owns_audit=True)
    ticks = _Ticks(5)
    monkeypatch.setattr(controller, "_stop", ticks)
    monkeypatch.setattr(controller, "tick", _scripted(errors))
    controller._run()
    assert ticks.waits == [_FAST] * 5


def _error_rows(path, errors, ticks=None):
    owner = types.SimpleNamespace(_stop=_Ticks(ticks or len(errors)), ledger_path=str(path))
    _io._run_guarded(owner, _scripted(errors), _FAST, "pool")
    return [(row["error"], row.get("repeats")) for row in _rows(path) if row.get("event") == "error"]


def test_a_repeated_error_is_one_row_and_a_count(tmp_path):
    assert _error_rows(tmp_path / "l", ["same"] * 50) == [("RuntimeError: same", None), ("RuntimeError: same", 49)]


def test_a_changed_error_closes_the_count_of_the_last(tmp_path):
    rows = _error_rows(tmp_path / "l", ["a", "a", "a", None, "b", "b", "a"])
    a, b = "RuntimeError: a", "RuntimeError: b"
    assert rows == [(a, None), (a, 2), (b, None), (b, 1), (a, None)]


def test_an_error_row_is_cut_at_its_cap(tmp_path):
    [(text, _)] = _error_rows(tmp_path / "l", ["x" * 10_000])
    assert len(text) == _io._ERROR_TEXT_MAX
