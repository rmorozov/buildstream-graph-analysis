"""UX-1643: a dead holder's acquire erased by a rotate before any tail read it leaves the final row's books
unknown, naming the cut, never `balanced: false` with a shortfall nothing explains. The controller's tail reads the
ledger it creates, and the broker's row carries a cut the controller's tail saw. A truncate to the size the tail
read is not seen (the `mtime` check is gone, UX-1642 review 4): UX-1643 stays open for it.
"""

import os
import subprocess

import pytest

from tools.jobserver import _io
from tools.jobserver import broker as broker_mod
from tools.jobserver import controller as controller_mod
from tools.jobserver._jsonl import iter_jsonl_rows

WIDTH = 5


@pytest.mark.parametrize("owner", ["controller", "broker"])
def test_an_acquire_erased_before_any_read_leaves_the_books_unknown(tmp_path, owner):
    _fifo, vault, _ = _io.open_jobserver(WIDTH, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    paths = {
        "cpu": str(tmp_path / "no-psi"),
        "memory": str(tmp_path / "no-mem"),
        "broker_owns_audit": owner == "broker",
    }
    controller = controller_mod.PoolController(vault, WIDTH, None, str(ledger), paths)
    broker = broker_mod.Broker(vault, {}, {}, ledger_path=str(ledger)) if owner == "broker" else None
    wrapper = subprocess.Popen(["true"])
    wrapper.wait()
    assert len(_io._read_tokens(vault, 2)) == 2
    assert _io._append_row(str(ledger), {"event": "acquire", "tool": "cc", "pid": wrapper.pid, "tokens": 2, "t": 1.0})
    (tmp_path / "next").write_bytes(b"")
    os.replace(tmp_path / "next", ledger)  # rotated to an empty file
    controller.stop()
    if broker:
        broker.stop()
    final = [row for row in iter_jsonl_rows(str(ledger)) if row.get("event") == "final"][-1]
    assert final["source"] == owner and final["vault"] == WIDTH - 3, final
    assert (final["balanced"], final["unknown"]) == (None, _io._FORGOTTEN), final
