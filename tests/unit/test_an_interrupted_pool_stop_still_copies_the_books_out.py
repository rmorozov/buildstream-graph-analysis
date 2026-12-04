"""UX-1537: an interrupt escaping the tracer's `pool.stop()` - at its exit, or in a worker's stop inside it -
still leaves the copied ledger, with its final rows, and the pool's status files in the output, then raises."""

import json

import pytest

from tests.unit.test_the_pool_owns_its_fds_from_open_to_close import STATUS, STEPS, _Build, _capture
from tools.jobserver import lifecycle


def _interrupted_at_exit(monkeypatch):
    real = lifecycle.Pool.stop

    def stop(pool):
        real(pool)
        raise KeyboardInterrupt

    monkeypatch.setattr(lifecycle.Pool, "stop", stop)


def _interrupted_in_broker(monkeypatch):
    def stop(*_args, **_kw):
        raise KeyboardInterrupt

    monkeypatch.setattr(STEPS["broker"], "stop", stop)


@pytest.mark.parametrize("inject", [_interrupted_at_exit, _interrupted_in_broker])
def test_an_interrupted_pool_stop_leaves_the_ledger_and_the_status_out(tmp_path, monkeypatch, inject):
    inject(monkeypatch)
    out = {name: str(tmp_path / f"{name}.json") for name in STATUS}
    ledger = tmp_path / "ledger.jsonl"
    with pytest.raises(KeyboardInterrupt):
        _capture(tmp_path, monkeypatch, _Build(), jobserver_ledger_path=str(ledger), **out)
    rows = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert [row for row in rows if row.get("event") == "final"], "the books closed in the copy, not the scratch"
    assert all((tmp_path / f"{name}.json").exists() for name in STATUS)
