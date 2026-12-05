"""UX-1657: a dead holder whose last row is `acquire tokens:0` is closed by one audit pass, the controller's or the
broker's, with a zero-token `closed` row - no refund, no `leaked` row - so it never stays among a final row's
`holders`."""

import json
import subprocess
import time

import pytest

from tools.jobserver import _io
from tools.jobserver import broker as broker_mod
from tools.jobserver import controller as controller_mod

WIDTH = 4


def _rows(ledger, event):
    with open(ledger, encoding="utf-8") as handle:
        return [row for line in handle if line.strip() for row in [json.loads(line)] if row.get("event") == event]


@pytest.mark.parametrize("auditor", ["controller", "broker"])
def test_a_dead_zero_token_holder_leaves_no_holder_after_one_pass(tmp_path, auditor):
    _fifo, vault, _ = _io.open_jobserver(WIDTH, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    paths = {
        "cpu": str(tmp_path / "no-psi"),
        "memory": str(tmp_path / "no-mem"),
        "broker_owns_audit": auditor == "broker",
    }
    controller = controller_mod.PoolController(vault, WIDTH, None, str(ledger), paths)  # truncates: built first
    broker = broker_mod.Broker(vault, {}, {}, ledger_path=str(ledger)) if auditor == "broker" else None
    owner = broker or controller

    def audit() -> None:
        if broker:
            broker._audit_wrapper_leaks({})
        else:
            controller.audit_leaks()

    holder = subprocess.Popen(["true"])
    holder.wait()
    row = {"event": "acquire", "tool": "bga-token", "pid": holder.pid, "tokens": 0, "t": time.time()}
    with open(ledger, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(row) + "\n")
    before = _io._readable_tokens(vault)
    audit()
    assert owner._holders.outstanding == {}
    assert [(row["tokens"], row["cause"]) for row in _rows(ledger, "closed")] == [(0, "dead_holder")]
    assert _rows(ledger, "leaked") == [] and _io._readable_tokens(vault) == before  # nothing was owed
    audit()
    assert len(_rows(ledger, "closed")) == 1  # closed once, not re-tested every pass
