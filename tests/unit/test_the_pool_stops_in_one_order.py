"""UX-1462 review 4: the tracer stops the pool through one `PoolShutdown`, in one order - admission,
controller, broker - so the last final row is read after every mutator of the shared vault has
stopped. An admission return deferred to stop lands before it, one the vault refuses is owed in it,
an admission thread past its join makes it unknown; a grant no shim read goes home; a stop that
raises makes each later row unknown and the rest still run. Real FIFOs, the production objects.
"""

import ast
import contextlib
import errno
import inspect
import json
import os
import threading

import pytest

from tools import bst_native_build_tracer as tracer
from tools.jobserver import pool

CEILING = 4  # the vault holds CEILING - 1


def _finals(ledger):
    with open(ledger, encoding="utf-8") as handle:
        return [row for row in map(json.loads, handle) if row.get("event") == "final"]


def _final(ledger):
    return _finals(ledger)[-1]


@pytest.fixture
def opened():
    fds: list = []
    yield fds
    for fd in fds:
        with contextlib.suppress(OSError):
            os.close(fd)


def _production(tmp_path, opened, controller=True, proxies=None):
    """`run_traced_build`'s three: a controller deferring to a broker (none under `--jobserver-pool fixed`),
    a broker, an admission broker, on one vault."""
    _, vault, _ = pool.open_jobserver(CEILING, str(tmp_path))
    opened += [vault, *(proxies or {}).values()]
    ledger = tmp_path / "ledger.jsonl"
    psi = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem"), "broker_owns_audit": True}
    pc = pool.PoolController(vault, CEILING, CEILING, str(ledger), psi) if controller else None
    broker = pool.Broker(vault, {}, {}, ledger_path=str(ledger))
    requests = tmp_path / "requests.jsonl"
    element = next(iter(proxies or {"unproxied.bst": None}))
    requests.write_text(json.dumps({"element": element, "pid": 7, "t": 0}) + "\n", encoding="utf-8")
    admission = pool.AdmissionBroker(vault, proxies or {}, {}, str(requests), str(ledger))
    return pool.PoolShutdown(pc, broker, admission), admission, vault, ledger


def _vault_writes(monkeypatch, vault, answer):
    real, calls = os.write, []

    def write(fd, data):
        if fd != vault:
            return real(fd, data)
        calls.append(fd)
        return answer(len(calls), real, fd, data)

    monkeypatch.setattr(pool.os, "write", write)


def _two_then_eio(call, real, fd, data):
    if call == 1:
        return real(fd, bytes(data[:2]))
    raise OSError(errno.EIO, "refused")


def _eio(_call, _real, _fd, _data):
    raise OSError(errno.EIO, "refused")


def test_an_admission_return_deferred_to_stop_lands_before_the_books(tmp_path, monkeypatch, opened):
    shutdown, admission, vault, ledger = _production(tmp_path, opened)
    _vault_writes(monkeypatch, vault, _two_then_eio)
    admission.tick()  # drains all three for a request it cannot place; the vault takes two back
    monkeypatch.undo()
    assert (pool._readable_tokens(vault), admission.unsent) == (CEILING - 2, 1), "one return deferred"
    shutdown.stop()
    final = _final(ledger)
    assert (final["source"], final["vault"], final["debt"], final["balanced"]) == ("broker", CEILING - 1, 0, True)


def test_an_admission_return_refused_through_stop_is_owed(tmp_path, monkeypatch, opened):
    shutdown, admission, vault, ledger = _production(tmp_path, opened)
    _vault_writes(monkeypatch, vault, _eio)
    admission.tick()
    shutdown.stop()
    final = _final(ledger)
    assert (final["vault"], final["debt"], final["balanced"]) == (0, CEILING - 1, False), "held by admission, owed"


def test_a_controller_past_its_join_is_passed_on_without_its_final_row(tmp_path, monkeypatch, opened):
    """UX-1462 review 5: its tick held past the join, its final append refused - the broker still knows."""
    shutdown, _admission, _vault, ledger = _production(tmp_path, opened)
    pc = shutdown.controller
    monkeypatch.setattr(pool, "_STOP_GRACE_S", 0.05)
    entered, release = threading.Event(), threading.Event()

    def tick(*_args):
        entered.set()
        release.wait(10)

    real = pool._append_row

    def append(path, row):
        if (row.get("event"), row.get("source")) == ("final", "controller"):
            return False  # the disk refused it
        return real(path, row)

    monkeypatch.setattr(pc, "tick", tick)
    monkeypatch.setattr(pool, "_append_row", append)
    pc.interval_s = 0.01
    pc.start()
    assert entered.wait(5)
    shutdown.stop()
    release.set()
    pc._thread.join(5)
    assert pc.stopped is False
    finals = [(row["source"], row["vault"], row["balanced"], row["unknown"]) for row in _finals(ledger)]
    assert finals == [("broker", None, None, pool._OUTLIVED)], "no count while the controller may move tokens"


@pytest.mark.parametrize("controller", [True, False], ids=["dynamic", "fixed"])
def test_an_admission_thread_past_its_join_leaves_the_books_unknown(tmp_path, monkeypatch, opened, controller):
    """No row claims a count while admission may still move tokens: the broker's, and the controller's."""
    shutdown, admission, _vault, ledger = _production(tmp_path, opened, controller)
    monkeypatch.setattr(pool, "_STOP_GRACE_S", 0.05)
    entered, release = threading.Event(), threading.Event()

    def tick():
        entered.set()
        release.wait(10)

    monkeypatch.setattr(admission, "tick", tick)
    admission.interval_s = 0.01
    admission.start()
    assert entered.wait(5)
    shutdown.stop()
    finals = _finals(ledger)
    release.set()
    admission._thread.join(5)
    assert admission.stopped is False
    assert [row["source"] for row in finals] == ["controller", "broker"][not controller :]
    assert [(row["balanced"], row["vault"], bool(row["unknown"])) for row in finals] == [(None, None, True)] * len(
        finals
    )


@pytest.mark.parametrize("refused", [False, True], ids=["home", "refused"])
def test_an_admission_grant_no_shim_read_is_classified(tmp_path, monkeypatch, opened, refused):
    """Granted into a.bst's admission proxy, never read: admission drains it back at stop, or owes it."""
    proxies = pool.create_jobserver_proxies(str(tmp_path / "ax"), {"a.bst": "make"})
    shutdown, admission, vault, ledger = _production(tmp_path, opened, proxies=proxies)
    admission.tick()
    assert (admission.grants, pool._readable_tokens(proxies["a.bst"])) == (1, 1), "one grant, unread"
    if refused:
        _vault_writes(monkeypatch, vault, _eio)
    shutdown.stop()
    final = _final(ledger)
    books = (final["vault"], final["debt"], final["balanced"])
    assert books == ((CEILING - 2, 1, False) if refused else (CEILING - 1, 0, True))


def _raises(**_peers):
    raise RuntimeError("injected")


@pytest.mark.parametrize(
    ("step", "later"),
    [("admission", ["controller", "broker"]), ("controller", ["broker"]), ("broker", [])],
)
def test_a_stop_that_raises_leaves_every_later_row_unknown_and_the_rest_run(tmp_path, monkeypatch, opened, step, later):
    shutdown, _admission, vault, ledger = _production(tmp_path, opened)
    monkeypatch.setattr(getattr(shutdown, step), "stop", _raises)
    shutdown.stop()  # returns: the tracer's teardown below it still runs
    finals = {row["source"]: row for row in _finals(ledger)}
    assert sorted(finals) == sorted({"controller", "broker"} - {step}), "every other step still ran"
    assert [finals[source]["unknown"] for source in later] == [pool._STOP_RAISED] * len(later)
    assert all(finals[source]["vault"] is None for source in later), "no count claimed after it"
    with open(ledger, encoding="utf-8") as handle:
        errors = [row for row in map(json.loads, handle) if row.get("event") == "error"]
    assert [row["error"] for row in errors] == ["RuntimeError: injected"]
    shutdown.close(vault)
    with pytest.raises(OSError):
        os.fstat(vault)


def test_run_traced_build_stops_the_pool_only_through_the_shutdown():
    tree = ast.parse(inspect.getsource(tracer.run_traced_build))
    built = [
        ast.unparse(node)
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and ast.unparse(node.func) == "PoolShutdown"
    ]
    assert built == ["PoolShutdown(pool_controller, broker, admission_broker)"]
    stops = [
        ast.unparse(node.func)
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "stop"
    ]
    assert stops == ["shutdown.stop"], "no worker stopped out of order"
