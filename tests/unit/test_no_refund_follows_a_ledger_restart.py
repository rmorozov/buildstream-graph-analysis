"""UX-1642 review 3: once the holder tail has started over on a cut ledger, neither audit refunds anything more for
the run - a truncate that cuts a release the tail had read must not refund a holder who already gave back.
"""

import json
import os
import subprocess
import time

import pytest

from tools.jobserver import _io
from tools.jobserver import broker as broker_mod
from tools.jobserver import controller as controller_mod

WIDTH = 8
POOL = WIDTH - 1


def _row(event: str, pid: int) -> str:
    return json.dumps({"event": event, "tool": "make", "pid": pid, "tokens": 2, "t": time.time()}) + "\n"


@pytest.mark.parametrize("auditor", ["controller", "broker"])
def test_a_release_cut_away_after_it_was_read_is_never_refunded(tmp_path, auditor):
    _fifo, vault, _ = _io.open_jobserver(WIDTH, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem")}
    paths["broker_owns_audit"] = auditor == "broker"
    controller = controller_mod.PoolController(vault, WIDTH, None, str(ledger), paths)
    broker = broker_mod.Broker(vault, {}, {}, ledger_path=str(ledger)) if auditor == "broker" else None

    def audit() -> None:
        if broker:
            broker._audit_wrapper_leaks({})
        else:
            controller.audit_leaks()

    holder = subprocess.Popen(["true"])
    holder.wait()  # gone: had it not released, the audit would refund it
    assert len(_io._read_tokens(vault, 2)) == 2
    with open(ledger, "a", encoding="utf-8") as handle:
        handle.write(_row("acquire", holder.pid))
        cut = handle.tell()
    assert _io._put_tokens(vault, 2).landed == 2  # it gave its 2 back
    with open(ledger, "a", encoding="utf-8") as handle:
        handle.write(_row("release", holder.pid))
    audit()
    assert _io._readable_tokens(vault) == POOL
    os.truncate(ledger, cut)  # the release cut away; the acquire left
    audit()
    assert _io._readable_tokens(vault) == POOL, "a holder who gave back was refunded again"
