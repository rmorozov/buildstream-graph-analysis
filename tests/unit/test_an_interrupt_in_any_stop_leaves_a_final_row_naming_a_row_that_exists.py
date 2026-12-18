"""UX-1558: an interrupt in any pool actor's `stop` - before its work or after its final row, raised or a real
SIGINT - still leaves a last final row, and each reason a final row gives for `balanced=None` names a row the
ledger holds: `_STOP_RAISED` that actor's `<loop>-stop` error row, the controller's deferral a broker final."""

import json
import os
import signal
import time

import pytest

from tools.jobserver import admission, broker, controller, shutdown
from tools.jobserver.ledger import summarize_jobserver_books
from tools.jobserver.lifecycle import Pool, PoolSpec

ELEMENTS = {f"e{i}.bst": "cmake" for i in range(3)}
ACTORS = {"admission": admission.AdmissionBroker, "pool": controller.PoolController, "broker": broker.Broker}


def _interrupt(how):
    if how == "signal":
        os.kill(os.getpid(), signal.SIGINT)  # delivered at the next bytecode, through Python's own handler
    raise KeyboardInterrupt


def _rows(ledger):
    with open(ledger, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


@pytest.mark.parametrize("how", ["raise", "signal"])
@pytest.mark.parametrize("when", ["before", "after"])
@pytest.mark.parametrize("loop", sorted(ACTORS))
def test_an_interrupted_stop_leaves_a_verdict_naming_a_row_that_exists(tmp_path, monkeypatch, loop, when, how):
    real = ACTORS[loop].stop

    def stop(self, *args, **kwargs):
        if when == "before":
            _interrupt(how)
        real(self, *args, **kwargs)
        _interrupt(how)

    monkeypatch.setattr(ACTORS[loop], "stop", stop)
    ledger = str(tmp_path / "ledger.jsonl")
    plan = {element: 10 * i for i, element in enumerate(ELEMENTS)}
    spec = PoolSpec(4, str(tmp_path), ledger_path=ledger, elements=ELEMENTS, plan=plan, admission=True)
    with pytest.raises(KeyboardInterrupt), Pool(spec):
        pass
    rows = _rows(ledger)
    assert [row["loop"] for row in rows if row.get("event") == "error"] == [f"{loop}-stop"], "the actor's own row"
    finals = [(at, row) for at, row in enumerate(rows) if row.get("event") == "final"]
    later = {"admission": ["controller", "broker"], "pool": ["broker"], "broker": []}[loop]
    assert all(row["unknown"] == shutdown._STOP_RAISED for _, row in finals if row["source"] in later), (
        "every row after an interrupted stop is unknown"
    )
    assert finals[-1][1]["source"] == "broker", "the broker's row, real or standing in, is the last word"
    assert summarize_jobserver_books(ledger)["conservation"] is not None
    for at, row in finals:
        if row["balanced"] is not None:
            continue
        if row["unknown"] == shutdown._STOP_RAISED:
            errors = {r["loop"] for r in rows if r.get("event") == "error"}
            assert errors & {"admission-stop", "pool-stop", "broker-stop"}, f"{row['source']}'s reason names no row"
        if row["unknown"] == controller._BROKERS_VERDICT:
            later = [r for r in rows[at:] if r.get("event") == "final" and r.get("source") == "broker"]
            assert later, "the controller defers to a broker final row that never came"
    if when == "after" and loop != "admission":
        source = {"pool": "controller", "broker": "broker"}[loop]
        assert [row["source"] for _, row in finals].count(source) == 1, "a final row written is not stood in for"


def test_a_real_sigint_still_cuts_a_workers_own_stop_short(tmp_path, monkeypatch):
    finished = []

    def stop(*_args, **_kw):
        os.kill(os.getpid(), signal.SIGINT)
        for _ in range(100):  # a stop blocked in its join: the interrupt lands here, not after the teardown
            time.sleep(0.01)
        finished.append(True)

    monkeypatch.setattr(broker.Broker, "stop", stop)
    ledger = str(tmp_path / "ledger.jsonl")
    spec = PoolSpec(4, str(tmp_path), ledger_path=ledger, elements=ELEMENTS, plan=dict.fromkeys(ELEMENTS, 0))
    with pytest.raises(KeyboardInterrupt), Pool(spec):
        pass
    assert not finished, "the signal raised inside the broker's stop"
    assert [row["loop"] for row in _rows(ledger) if row.get("event") == "error"] == ["broker-stop"]
