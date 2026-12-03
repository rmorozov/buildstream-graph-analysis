"""UX-1462 review 4: a holder the audit verified dead, whose refund the vault refused through stop, is
`debt` - owed, never a live holder's `outstanding` - so the books never read balanced on it. Real
FIFO; the vault (or the running element's proxy) refuses every write from the dead holder's audit on.
A killed holder not yet reaped (state `Z`) is dead too.
"""

import errno
import json
import os
import subprocess

import pytest

from tools.jobserver import _io, controller
from tools.jobserver import broker as broker_mod

CEILING = 4  # the vault holds CEILING - 1


@pytest.fixture
def vault(tmp_path):
    _, fd, _ = _io.open_jobserver(CEILING, str(tmp_path))
    yield fd
    os.close(fd)


def _final(ledger):
    with open(ledger, encoding="utf-8") as handle:
        return [row for row in map(json.loads, filter(str.strip, handle)) if row.get("event") == "final"][-1]


def _holder(ledger, vault, pid, element=""):
    """A wrapper took all three tokens: its `acquire` is open."""
    assert len(os.read(vault, CEILING - 1)) == CEILING - 1
    row = {"event": "acquire", "tool": "ld.lld", "pid": pid, "tokens": CEILING - 1, "t": 1.0}
    with open(ledger, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(row | {"inv": "", "pidns": "", "element": element}) + "\n")


def _dead_holder(ledger, vault, element=""):
    """... and was killed: its pid gone."""
    proc = subprocess.Popen(["true"])
    proc.wait()
    _holder(ledger, vault, proc.pid, element)


def _refused(monkeypatch, refusing):
    real = os.write

    def write(fd, data):
        if fd == refusing:
            raise OSError(errno.EIO, "refused")
        return real(fd, data)

    monkeypatch.setattr(_io.os, "write", write)


def _psi(tmp_path, **extra):
    return {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem")} | extra


def test_a_controllers_refund_refused_through_stop_is_debt(tmp_path, monkeypatch, vault):
    ledger = tmp_path / "ledger.jsonl"
    pc = controller.PoolController(vault, CEILING, CEILING, str(ledger), _psi(tmp_path))
    _dead_holder(ledger, vault)
    _refused(monkeypatch, vault)
    pc.stop()
    final = _final(ledger)
    books = (final["vault"], final["outstanding"], final["debt"], final["balanced"])
    assert books == (0, 0, CEILING - 1, False), "verified dead and unpaid: owed, not a live holder"


def test_a_brokers_refund_refused_through_stop_is_debt(tmp_path, monkeypatch, vault):
    ledger = tmp_path / "ledger.jsonl"
    pc = controller.PoolController(vault, CEILING, CEILING, str(ledger), _psi(tmp_path, broker_owns_audit=True))
    broker = broker_mod.Broker(vault, {}, {}, ledger_path=str(ledger))
    _dead_holder(ledger, vault)
    _refused(monkeypatch, vault)
    pc.stop()
    broker.stop()
    final = _final(ledger)
    books = (final["source"], final["vault"], final["outstanding"], final["debt"], final["balanced"])
    assert books == ("broker", 0, 0, CEILING - 1, False)


def test_a_running_elements_proxy_refusing_the_refund_is_debt(tmp_path, monkeypatch, vault):
    """The audit's other branch: a dead holder of a running element is refunded into its proxy."""
    ledger = tmp_path / "ledger.jsonl"
    proxies = _io.create_jobserver_proxies(str(tmp_path / "px"), {"a.bst": "make"})
    pc = controller.PoolController(vault, CEILING, CEILING, str(ledger), _psi(tmp_path, broker_owns_audit=True))
    broker = broker_mod.Broker(vault, proxies, {"a.bst": 0}, ledger_path=str(ledger))
    broker.note_running("a.bst", max_jobs=CEILING)
    _dead_holder(ledger, vault, "a.bst")
    _refused(monkeypatch, proxies["a.bst"])
    pc.stop()
    broker.stop()
    os.close(proxies["a.bst"])
    final = _final(ledger)
    assert (final["vault"], final["outstanding"], final["debt"], final["balanced"]) == (0, 0, CEILING - 1, False)


def test_a_killed_holder_not_yet_reaped_is_refunded(tmp_path, vault):
    """State `Z` still answers `kill(pid, 0)`: the audit reads `/proc/<pid>/stat`, not the signal alone."""
    ledger = tmp_path / "ledger.jsonl"
    pc = controller.PoolController(vault, CEILING, CEILING, str(ledger), _psi(tmp_path))
    proc = subprocess.Popen(["true"])
    os.waitid(os.P_PID, proc.pid, os.WEXITED | os.WNOWAIT)  # exited, unreaped
    _holder(ledger, vault, proc.pid)
    try:
        pc.stop()
    finally:
        proc.wait()
    final = _final(ledger)
    assert (final["vault"], final["outstanding"], final["debt"], final["balanced"]) == (CEILING - 1, 0, 0, True)


def test_a_live_holder_at_stop_is_still_outstanding(tmp_path, vault):
    """The other side of the line: a holder still alive is lent out, and balances."""
    ledger = tmp_path / "ledger.jsonl"
    pc = controller.PoolController(vault, CEILING, CEILING, str(ledger), _psi(tmp_path))
    _holder(ledger, vault, os.getpid())
    pc.stop()
    final = _final(ledger)
    assert (final["vault"], final["outstanding"], final["debt"], final["balanced"]) == (0, CEILING - 1, 0, True)
