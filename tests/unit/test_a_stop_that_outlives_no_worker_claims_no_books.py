"""UX-1462 review 3: a worker thread that outlives `stop()`'s join may still be moving tokens, so the
final row publishes no count it could change: `balanced` is null, with the reason. Real FIFOs and
threads; the worker is paused inside its step and released only after the final row is written.
"""

import json
import os
import threading

from tests import jobserver_harness
from tools.jobserver import _io, controller
from tools.jobserver import broker as broker_mod
from tools.jobserver.ledger import summarize_jobserver_books

CEILING = 4  # the vault holds CEILING - 1
COUNTS = ("pool", "vault", "lent", "debt", "holders", "outstanding")


def _rows(ledger):
    with open(ledger, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _psi(tmp_path, **extra):
    return {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem")} | extra


def _paused(monkeypatch):
    entered, release = threading.Event(), threading.Event()
    jobserver_harness.patch_actors(monkeypatch, "_STOP_GRACE_S", 0.05)
    return entered, release


def _unknown(final, source):
    assert final["source"] == source
    assert final["balanced"] is None, "the books are not read while a worker may still move them"
    assert final.get("unknown"), "the reason is named"
    assert [final[key] for key in COUNTS if key in final] == [None] * sum(key in final for key in COUNTS)


def test_an_exit_in_flight_at_stop_leaves_the_broker_books_unknown(tmp_path, monkeypatch):
    """The poll thread is inside a.bst's vault write, its debt already popped, when stop gives up;
    b.bst still holds its token, and a stop that drained it would race the worker."""
    _, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    pc = controller.PoolController(vault, CEILING, CEILING, str(ledger), _psi(tmp_path, broker_owns_audit=True))
    proxies = _io.create_jobserver_proxies(str(tmp_path / "px"), {"a.bst": "make", "b.bst": "make"})
    broker = broker_mod.Broker(
        vault, proxies, {"a.bst": 0, "b.bst": 1}, str(ledger), {"proxies_dir": str(tmp_path / "px")}
    )
    broker.note_running("a.bst", max_jobs=3)
    broker.note_running("b.bst", max_jobs=2)
    broker.tick()
    assert broker.granted == {"a.bst": 2, "b.bst": 1}
    entered, release = _paused(monkeypatch)
    real = os.write

    def write(fd, data):
        if fd == vault and not entered.is_set():
            entered.set()
            release.wait(10)
        return real(fd, data)

    monkeypatch.setattr(_io.os, "write", write)
    (tmp_path / "px" / "a.bst.0123456789abcdef.done").touch()
    broker.interval_s = 0.01
    broker.start()
    assert entered.wait(5), "the poll thread reached its vault write"
    pc.stop()
    broker.stop()
    final = _rows(ledger)[-1]
    b_held = _io._readable_tokens(proxies["b.bst"])
    release.set()
    broker._thread.join(5)
    assert broker.stopped is False
    _unknown(final, "broker")
    assert b_held == 1, "stop drained nothing under a live worker"
    assert _io._readable_tokens(vault) == 2, "a.bst's exit finished after the books, unread by them"
    conservation = summarize_jobserver_books(str(ledger))["conservation"]
    assert (conservation["balanced"], conservation["unknown"]) == (None, final["unknown"]), "the report names why"


def test_a_tick_in_flight_at_stop_leaves_the_controller_books_unknown(tmp_path, monkeypatch):
    _, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    pc = controller.PoolController(vault, CEILING, CEILING, str(ledger), _psi(tmp_path))
    audits, audit = [], pc.audit_leaks
    monkeypatch.setattr(pc, "audit_leaks", lambda: (audits.append(threading.current_thread().name), audit())[1])
    entered, release = _paused(monkeypatch)
    real = pc.tick

    def tick():
        entered.set()
        release.wait(10)
        return real(0.0)

    monkeypatch.setattr(pc, "tick", tick)
    pc.interval_s = 0.01
    pc.start()
    assert entered.wait(5)
    pc.stop()
    final, stop_audits = _rows(ledger)[-1], audits.count(threading.main_thread().name)
    release.set()
    pc._thread.join(5)
    assert pc.stopped is False
    _unknown(final, "controller")
    assert stop_audits == 0, "no last audit from stop() under a live worker"


def test_a_broker_after_an_unknown_controller_claims_no_balance(tmp_path, monkeypatch):
    """The broker stopped cleanly, but its pool is the controller's, and that was still moving."""
    _, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    pc = controller.PoolController(vault, CEILING, CEILING, str(ledger), _psi(tmp_path, broker_owns_audit=True))
    broker = broker_mod.Broker(vault, {}, {}, ledger_path=str(ledger))
    entered, release = _paused(monkeypatch)
    real = pc.tick

    def tick():
        entered.set()
        release.wait(10)
        return real(0.0)

    monkeypatch.setattr(pc, "tick", tick)
    pc.interval_s = 0.01
    pc.start()
    assert entered.wait(5)
    pc.stop()
    broker.stop()
    final = _rows(ledger)[-1]
    release.set()
    pc._thread.join(5)
    _unknown(final, "broker")  # the controller's tick may still move the vault the broker would count
