"""UX-1655: `Pool.stop` on the main thread ends in the broker's error row and a final row under three real SIGINTs -
one as the teardown guard is built, one in `Broker.stop`, one at the error row's append - and a raise that cuts
the rows short leaves them to the next stop, as `Pool.__exit__` runs it."""

import contextlib
import json
import os
import pathlib
import signal
import subprocess
import sys
import threading

import pytest

from tools.jobserver import shutdown

ROOT = pathlib.Path(__file__).resolve().parents[2]

_STORM = """
import json, os, signal, sys, time
from tools.jobserver import broker, shutdown
from tools.jobserver.lifecycle import Pool, PoolSpec
real_init, real_stop, real_append = shutdown._Interrupts.__init__, broker.Broker.stop, shutdown._append_row
fired = []
def init(self):
    real_init(self)
    if not fired:
        fired.append(1)
        os.kill(os.getpid(), signal.SIGINT)  # as the guard is built
def stop(self, *a, **k):
    os.kill(os.getpid(), signal.SIGINT)
    return real_stop(self, *a, **k)
def append(path, row):
    if row.get("loop") == "broker-stop":
        os.kill(os.getpid(), signal.SIGINT)
    return real_append(path, row)
shutdown._Interrupts.__init__, broker.Broker.stop, shutdown._append_row = init, stop, append
scratch = sys.argv[1]
ledger = os.path.join(scratch, "ledger.jsonl")
elements = {f"e{i}.bst": "cmake" for i in range(3)}
pool = Pool(PoolSpec(4, scratch, ledger_path=ledger, elements=elements, plan={e: i for i, e in enumerate(elements)}, admission=True))
pool.__enter__()
time.sleep(0.2)
try:
    pool.stop()
except KeyboardInterrupt:
    pass
try:
    pool.__exit__(None, None, None)
except KeyboardInterrupt:
    pass
"""


def _broker_rows(ledger):
    rows = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [
        (row["event"], row.get("source") or row.get("loop"))
        for row in rows
        if (row.get("event"), row.get("source") or row.get("loop")) in {("error", "broker-stop"), ("final", "broker")}
    ]


def test_three_real_sigints_still_leave_the_brokers_error_and_final_rows(tmp_path):
    done = subprocess.run(
        [sys.executable, "-c", _STORM, str(tmp_path)],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT)},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert _broker_rows(tmp_path / "ledger.jsonl") == [("error", "broker-stop"), ("final", "broker")], done.stderr


class _Worker:
    def __init__(self, ledger):
        self.ledger_path, self.stopped, self.unknown = str(ledger), False, None
        self._stop = threading.Event()

    def stop(self, **_peers):
        raise KeyboardInterrupt


def test_a_raise_at_the_error_rows_append_leaves_the_rows_to_the_next_stop(tmp_path, monkeypatch):
    ledger = tmp_path / "ledger.jsonl"
    ledger.touch()
    real, cut = shutdown._append_row, []

    def cut_at_the_error_row(path, row):
        if row.get("event") == "error" and len(cut) < shutdown._TRIES:
            cut.append(row)
            raise KeyboardInterrupt  # each retry inside the step is cut too
        return real(path, row)

    monkeypatch.setattr(shutdown, "_append_row", cut_at_the_error_row)
    teardown = shutdown.PoolShutdown(None, _Worker(ledger), None)
    for _ in range(2):  # the stop, then the one `Pool.__exit__` runs
        with contextlib.suppress(KeyboardInterrupt):
            teardown.stop()
    assert _broker_rows(ledger) == [("error", "broker-stop"), ("final", "broker")]
    teardown.stop()
    assert len(_broker_rows(ledger)) == 2  # written once


def test_an_interrupt_as_the_guard_is_built_still_guards_the_block(monkeypatch):
    before = signal.signal(signal.SIGINT, signal.default_int_handler)
    real, fired, inside = shutdown._Interrupts.__init__, [], []

    def interrupted(self):
        real(self)
        if not fired:
            fired.append(True)
            signal.raise_signal(signal.SIGINT)  # its handler raises here, before the swap

    monkeypatch.setattr(shutdown._Interrupts, "__init__", interrupted)
    try:
        with pytest.raises(KeyboardInterrupt), shutdown._teardown_signals() as guard:
            signal.raise_signal(signal.SIGINT)  # deferred: the block runs guarded all the same
            inside.append(list(guard.pending))
        assert inside == [[signal.SIGINT]]
        assert signal.getsignal(signal.SIGINT) is signal.default_int_handler
    finally:
        signal.signal(signal.SIGINT, before)


def test_the_interrupt_as_the_guard_is_built_is_raised_once_the_block_ends(monkeypatch):
    before = signal.signal(signal.SIGINT, signal.default_int_handler)
    real, fired, ran = shutdown._Interrupts.__init__, [], []

    def interrupted(self):
        real(self)
        if not fired:
            fired.append(True)
            signal.raise_signal(signal.SIGINT)

    monkeypatch.setattr(shutdown._Interrupts, "__init__", interrupted)
    try:
        with pytest.raises(KeyboardInterrupt), shutdown._teardown_signals():
            ran.append(True)  # the only interrupt is the entry's: it is the caller's, never swallowed
        assert ran == [True]
    finally:
        signal.signal(signal.SIGINT, before)
