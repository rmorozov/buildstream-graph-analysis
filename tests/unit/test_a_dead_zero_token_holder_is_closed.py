"""UX-1657: a dead holder whose last row is `acquire tokens:0` is closed by one audit pass with a zero-token
`closed` row - no refund, no `leaked` row - so it never stays among a final row's `holders`."""

import json
import os
import subprocess

from tests.unit.test_a_leaked_token_is_refilled import _controller, _fifo, _readable, _write_acquire


def _dead_pid() -> int:
    child = subprocess.Popen(["true"])
    child.wait()
    return child.pid


def _rows(ledger, event):
    with open(ledger, encoding="utf-8") as handle:
        return [row for line in handle if line.strip() for row in [json.loads(line)] if row.get("event") == event]


def test_a_dead_zero_token_holder_leaves_no_holder_after_one_pass(tmp_path):
    _path, fd = _fifo(tmp_path, 4)
    controller, ledger = _controller(tmp_path, fd)
    try:
        _write_acquire(ledger, "bga-token", _dead_pid(), 0)
        assert controller.audit_leaks() == []
        assert controller._holders.outstanding == {}
        closed = _rows(ledger, "closed")
        assert [(row["tokens"], row["cause"]) for row in closed] == [(0, "dead_holder")]
        assert _rows(ledger, "leaked") == [] and _readable(fd) == 4  # no refund: nothing was owed
        controller.audit_leaks()
        assert len(_rows(ledger, "closed")) == 1  # closed once, not re-tested every pass
    finally:
        os.close(fd)
