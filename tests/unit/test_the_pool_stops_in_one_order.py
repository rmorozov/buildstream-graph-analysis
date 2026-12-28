"""UX-1462 review 4: the tracer stops the pool through one `PoolShutdown`, in one order - controller,
broker - so the last final row is read after every mutator of the shared vault has stopped. A
return deferred to stop lands before it, one the vault refuses is owed in it, a thread past its
join makes it unknown; a grant no client read goes home; a stop that raises makes each later row unknown and the rest still run. Real FIFOs, the production objects.
That the tracer stops it once, through `Pool`, is held by `test_the_pool_owns_its_fds_from_open_to_close.py`.
"""

import contextlib
import errno
import json
import os
import threading

import pytest

from tests import jobserver_harness
from tools.jobserver import _io
from tools.jobserver import broker as broker_mod
from tools.jobserver import controller as controller_mod
from tools.jobserver import shutdown as shutdown_mod

CEILING = 4  # the vault holds CEILING - 1


def _finals(ledger):
    with open(ledger, encoding="utf-8") as handle:
        return [row for row in map(json.loads, filter(str.strip, handle)) if row.get("event") == "final"]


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
    """`run_traced_build`'s two under a plan: a controller deferring to a broker (none under
    `--jobserver-pool fixed`) and that broker, on one vault."""
    _, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    opened += [vault, *(proxies or {}).values()]
    ledger = tmp_path / "ledger.jsonl"
    psi = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem"), "broker_owns_audit": True}
    pc = controller_mod.PoolController(vault, CEILING, CEILING, str(ledger), psi) if controller else None
    broker = broker_mod.Broker(vault, proxies or {}, dict.fromkeys(proxies or {}, 0), ledger_path=str(ledger))
    for element in proxies or {}:
        broker.note_running(element, max_jobs=2)  # room for one token
    return shutdown_mod.PoolShutdown(pc, broker), broker, vault, ledger


def _vault_writes(monkeypatch, vault, answer):
    real, calls = os.write, []

    def write(fd, data):
        if fd != vault:
            return real(fd, data)
        calls.append(fd)
        return answer(len(calls), real, fd, data)

    monkeypatch.setattr(_io.os, "write", write)


def _two_then_eio(call, real, fd, data):
    if call == 1:
        return real(fd, bytes(data[:2]))
    raise OSError(errno.EIO, "refused")


def _eio(_call, _real, _fd, _data):
    raise OSError(errno.EIO, "refused")


def test_a_return_deferred_to_stop_lands_before_the_books(tmp_path, monkeypatch, opened):
    shutdown, broker, vault, ledger = _production(tmp_path, opened)
    _vault_writes(monkeypatch, vault, _two_then_eio)
    broker.tick()  # drains all three with no element to lend them; the vault takes two back
    monkeypatch.undo()
    assert (_io._readable_tokens(vault), broker.unsent) == (CEILING - 2, 1), "one return deferred"
    shutdown.stop()
    final = _final(ledger)
    assert (final["source"], final["vault"], final["debt"], final["balanced"]) == ("broker", CEILING - 1, 0, True)


def test_a_return_refused_through_stop_is_owed(tmp_path, monkeypatch, opened):
    shutdown, broker, vault, ledger = _production(tmp_path, opened)
    _vault_writes(monkeypatch, vault, _eio)
    broker.tick()
    shutdown.stop()
    final = _final(ledger)
    assert (final["vault"], final["debt"], final["balanced"]) == (0, CEILING - 1, False), "held by the broker, owed"


def test_a_controller_past_its_join_is_passed_on_without_its_final_row(tmp_path, monkeypatch, opened):
    """UX-1462 review 5: its tick held past the join, its final append refused - the broker still knows."""
    shutdown, _broker, _vault, ledger = _production(tmp_path, opened)
    pc = shutdown.controller
    jobserver_harness.patch_actors(monkeypatch, "_STOP_GRACE_S", 0.05)
    entered, release = threading.Event(), threading.Event()

    def tick(*_args):
        entered.set()
        release.wait(10)

    real = _io._append_row

    def append(path, row):
        if (row.get("event"), row.get("source")) == ("final", "controller"):
            return False  # the disk refused it
        return real(path, row)

    monkeypatch.setattr(pc, "tick", tick)
    jobserver_harness.patch_actors(monkeypatch, "_append_row", append)
    pc.interval_s = 0.01
    pc.start()
    assert entered.wait(5)
    shutdown.stop()
    release.set()
    pc._thread.join(5)
    assert pc.stopped is False
    finals = [(row["source"], row["vault"], row["balanced"], row["unknown"]) for row in _finals(ledger)]
    assert finals == [("broker", None, None, _io._OUTLIVED)], "no count while the controller may move tokens"


@pytest.mark.parametrize("controller", [True, False], ids=["dynamic", "fixed"])
def test_a_broker_thread_past_its_join_leaves_its_row_unknown(tmp_path, monkeypatch, opened, controller):
    """No row claims a count while the broker may still move tokens."""
    shutdown, broker, _vault, ledger = _production(tmp_path, opened, controller)
    jobserver_harness.patch_actors(monkeypatch, "_STOP_GRACE_S", 0.05)
    entered, release = threading.Event(), threading.Event()

    def tick(*_args):
        entered.set()
        release.wait(10)

    monkeypatch.setattr(broker, "tick", tick)
    broker.interval_s = 0.01
    broker.start()
    assert entered.wait(5)
    shutdown.stop()
    finals = _finals(ledger)
    release.set()
    broker._thread.join(5)
    assert broker.stopped is False
    assert [row["source"] for row in finals] == ["controller", "broker"][not controller :]
    assert (finals[-1]["balanced"], finals[-1]["vault"], finals[-1]["unknown"]) == (None, None, _io._OUTLIVED)


@pytest.mark.parametrize("refused", [False, True], ids=["home", "refused"])
def test_a_grant_no_client_read_is_classified(tmp_path, monkeypatch, opened, refused):
    """Granted into a.bst's proxy, never read: the broker drains it back at stop, or owes it."""
    proxies = _io.create_jobserver_proxies(str(tmp_path / "px"), {"a.bst": "make"})
    shutdown, broker, vault, ledger = _production(tmp_path, opened, proxies=proxies)
    broker.tick()
    assert (broker.granted["a.bst"], _io._readable_tokens(proxies["a.bst"])) == (1, 1), "one grant, unread"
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
    [("controller", ["broker"]), ("broker", [])],
)
def test_a_stop_that_raises_leaves_every_later_row_unknown_and_the_rest_run(tmp_path, monkeypatch, opened, step, later):
    shutdown, _broker, vault, ledger = _production(tmp_path, opened)
    monkeypatch.setattr(getattr(shutdown, step), "stop", _raises)
    shutdown.stop()  # returns: the tracer's teardown below it still runs
    finals = {row["source"]: row for row in _finals(ledger)}
    assert sorted(finals) == ["broker", "controller"], "every other step still ran; UX-1558: one that raised too"
    later = [*later, *({"controller": ["controller"], "broker": ["broker"]}[step])]
    assert [finals[source]["unknown"] for source in later] == [shutdown_mod._STOP_RAISED] * len(later)
    assert all(finals[source]["vault"] is None for source in later), "no count claimed after it"
    with open(ledger, encoding="utf-8") as handle:
        errors = [row for row in map(json.loads, filter(str.strip, handle)) if row.get("event") == "error"]
    assert [row["error"] for row in errors] == ["RuntimeError: injected"]
    shutdown.close(vault)
    with pytest.raises(OSError):
        os.fstat(vault)
