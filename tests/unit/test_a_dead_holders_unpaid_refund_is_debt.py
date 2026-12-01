"""UX-1462 review 4: a holder the audit verified dead, whose refund the vault refused through stop, is
`debt` - owed, never a live holder's `outstanding` - so the books never read balanced on it. Real
FIFO; the vault refuses every write from the dead holder's audit on.
"""

import errno
import json
import os
import subprocess

from tools.jobserver import pool

CEILING = 4  # the vault holds CEILING - 1


def _final(ledger):
    with open(ledger, encoding="utf-8") as handle:
        return [row for row in map(json.loads, handle) if row.get("event") == "final"][-1]


def _dead_holder(ledger, vault):
    """A wrapper took all three tokens and was killed: its `acquire` is open, its pid gone."""
    proc = subprocess.Popen(["true"])
    proc.wait()
    assert len(os.read(vault, CEILING - 1)) == CEILING - 1
    row = {"event": "acquire", "tool": "ld.lld", "pid": proc.pid, "tokens": CEILING - 1, "t": 1.0}
    with open(ledger, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(row | {"inv": "", "pidns": "", "element": ""}) + "\n")


def _refused(monkeypatch, vault):
    real = os.write

    def write(fd, data):
        if fd == vault:
            raise OSError(errno.EIO, "refused")
        return real(fd, data)

    monkeypatch.setattr(pool.os, "write", write)


def _psi(tmp_path, **extra):
    return {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem")} | extra


def test_a_controllers_refund_refused_through_stop_is_debt(tmp_path, monkeypatch):
    _, vault, _ = pool.open_jobserver(CEILING, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    pc = pool.PoolController(vault, CEILING, CEILING, str(ledger), _psi(tmp_path))
    _dead_holder(ledger, vault)
    _refused(monkeypatch, vault)
    pc.stop()
    final = _final(ledger)
    books = (final["vault"], final["outstanding"], final["debt"], final["balanced"])
    assert books == (0, 0, CEILING - 1, False), "verified dead and unpaid: owed, not a live holder"


def test_a_brokers_refund_refused_through_stop_is_debt(tmp_path, monkeypatch):
    _, vault, _ = pool.open_jobserver(CEILING, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    pc = pool.PoolController(vault, CEILING, CEILING, str(ledger), _psi(tmp_path, broker_owns_audit=True))
    broker = pool.Broker(vault, {}, {}, ledger_path=str(ledger))
    _dead_holder(ledger, vault)
    _refused(monkeypatch, vault)
    pc.stop()
    broker.stop()
    final = _final(ledger)
    books = (final["source"], final["vault"], final["outstanding"], final["debt"], final["balanced"])
    assert books == ("broker", 0, 0, CEILING - 1, False)


def test_a_live_holder_at_stop_is_still_outstanding(tmp_path):
    """The other side of the line: a holder still alive is lent out, and balances."""
    _, vault, _ = pool.open_jobserver(CEILING, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    pc = pool.PoolController(vault, CEILING, CEILING, str(ledger), _psi(tmp_path))
    assert len(os.read(vault, CEILING - 1)) == CEILING - 1
    row = {"event": "acquire", "tool": "ld.lld", "pid": os.getpid(), "tokens": CEILING - 1, "t": 1.0}
    with open(ledger, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(row | {"inv": "", "pidns": "", "element": ""}) + "\n")
    pc.stop()
    final = _final(ledger)
    assert (final["vault"], final["outstanding"], final["debt"], final["balanced"]) == (0, CEILING - 1, 0, True)
