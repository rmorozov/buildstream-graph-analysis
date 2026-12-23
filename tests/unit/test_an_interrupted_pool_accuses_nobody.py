"""UX-2654: an unpatched build a signal ended, its clients' tokens still out, reads `balanced: null` with the count in
`unseen`; one that ended by itself, or came back with too many, still reads false. The real `run_traced_build`,
`Pool` and FIFOs under a stand-in build."""

import json
import os

import pytest

from tests.unit.test_a_killed_trees_unseen_loss_reads_null import Books
from tests.unit.test_the_pool_owns_its_fds_from_open_to_close import _Build, _capture
from tools import bst_native_build_tracer as tracer
from tools.jobserver import _io


class _Client(_Build):
    """A build whose make holds `takes` tokens (gives back that many it never had, below 0) when it `ends`: with a
    status, or in the signal bga itself gets."""

    def __init__(self, takes, ends):
        super().__init__()
        self.takes, self.ends = takes, ends

    def __call__(self, cmd, cwd=None, env=None, **_kw):
        self.vault = env["BST_TRACE_JOBSERVER"]
        return self

    def wait(self):
        fd = os.open(self.vault, os.O_RDWR)
        for _ in range(self.takes):
            assert os.read(fd, 1)
        os.write(fd, b"+" * -self.takes)
        os.close(fd)
        if self.ends == "signal":
            raise KeyboardInterrupt
        return self.ends


def _verdict(tmp_path, monkeypatch, takes, ends, plan, **kwargs):
    if not plan:
        real = tracer.run_traced_build
        monkeypatch.setattr(tracer, "run_traced_build", lambda *a, plan_path, **kw: real(*a, **kw))
    monkeypatch.setattr(tracer, "shutdown_build_group", lambda *_a, **_kw: None)  # no process behind the stand-in
    ledger = tmp_path / "ledger.jsonl"
    try:
        _capture(tmp_path, monkeypatch, _Client(takes, ends), jobserver_ledger_path=str(ledger), **kwargs)
    except tracer.CaptureInterrupted:
        assert ends == "signal" or kwargs
    rows = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines() if line.strip()]
    final = [row for row in rows if row.get("event") == "final"][-1]
    assert final["source"] == ("broker" if plan else "controller")
    return final["balanced"], final["unknown"], final.get("unseen")


@pytest.mark.parametrize("plan", [False, True], ids=["pool", "plan"])
@pytest.mark.parametrize(
    ("takes", "ends", "want"),
    [
        (1, "signal", (None, _io._CUT_SHORT, 1)),
        (1, -15, (None, _io._CUT_SHORT, 1)),
        (1, 1, (False, None, None)),
        (1, 0, (False, None, None)),
        (0, "signal", (True, None, None)),
        (-3, "signal", (False, None, None)),
    ],
    ids=["bga-interrupted", "bst-killed", "failed", "succeeded", "nothing-out", "too-many"],
)
def test_the_verdict_of_a_build_a_signal_ended(tmp_path, monkeypatch, takes, ends, want, plan):
    assert _verdict(tmp_path, monkeypatch, takes, ends, plan) == want


def test_a_signal_after_the_build_ended_excuses_nothing(tmp_path, monkeypatch):
    """The breaker's `tr.py lateint`: bst exits 0 with a token out, then SIGINT meets the wait for `bst show`."""

    class Beside:
        def start(self, _tmp):
            return {}

        def stop(self, _interrupted, _asked):
            return True

    monkeypatch.setattr(tracer, "beside_products", lambda *_a: ({}, {}, None, {}))
    assert _verdict(tmp_path, monkeypatch, 1, 0, False, show_beside=Beside())[0] is False


@pytest.mark.parametrize("named", ["surplus", "debt", "lent"])
def test_a_shortfall_beside_the_pools_own_fault_stays_false(named):
    row = {"balanced": False, "pool": 3, "vault": 1, "outstanding": 0, "surplus": 0, "debt": 0, "lent": 0}
    assert _io._cut_short(row)["unseen"] == 2
    assert _io._cut_short(row | {named: 1}) == {}


def test_a_patched_run_keeps_its_latches_verdict(tmp_path):
    """Its tree ended clean (`D`): a token short is lost, whatever ended bga (UX-2236)."""
    books = Books(tmp_path, 2)
    books.controller.cut_short = True
    assert books.final(b"D")["balanced"] is False
