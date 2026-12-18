"""UX-1462: at stop the pool writes one `final` ledger row - the ceiling,
the vault's readable count, what is lent to proxies, the outstanding
wrapper holders, refills by cause - and whether vault + lent +
outstanding equals the pool it tracks; the report carries it as
`jobserver_pool.conservation` and `jobserver_pool.leaks_by_cause`.
"""

import builtins
import errno
import json
import os
import signal
import subprocess

import pytest

from tools.jobserver import _io, controller, report_block
from tools.jobserver import broker as broker_mod

CEILING = 6


def _rows(ledger, event):
    return [
        row for row in map(json.loads, filter(str.strip, ledger.read_text().splitlines())) if row.get("event") == event
    ]


def _controller(tmp_path, broker_owns_audit=False):
    _, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem")}
    paths["broker_owns_audit"] = broker_owns_audit
    pc = controller.PoolController(vault, CEILING, capacity=CEILING, ledger_path=str(ledger), psi_paths=paths)
    return pc, vault, ledger


def _pool_block(ledger):
    capture = {
        "jobserver": CEILING,
        "jobserver_seed": CEILING - 1,
        "jobserver_auth": "fd",
        "jobserver_pool_mode": "dynamic",
        "capacity": CEILING,
        "jobserver_ledger_path": str(ledger),
        "jobserver_status_path": None,
        "plan_path": None,
        "broker_status_path": None,
        "element_kinds_present": True,
        "jobserver_decisions_path": None,
        "jobserver_wrappers": [],
    }
    return report_block(capture)["jobserver_pool"]


def _append(ledger, row):
    with open(ledger, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(row) + "\n")


def test_an_honest_run_writes_one_balanced_final_row(tmp_path):
    pc, vault, ledger = _controller(tmp_path)
    pc.tick(busy_cores=CEILING - 0.5)
    os.read(vault, 2)
    _append(ledger, {"event": "acquire", "tool": "ninja", "pid": os.getpid(), "tokens": 2, "t": 1.0})
    pc.tick(busy_cores=CEILING - 0.5)
    os.write(vault, b"++")
    _append(ledger, {"event": "release", "tool": "ninja", "pid": os.getpid(), "tokens": 2, "t": 2.0})
    pc.stop()
    (final,) = _rows(ledger, "final")
    assert (final["ceiling"], final["pool"], final["vault"], final["outstanding"]) == (CEILING, 5, 5, 0)
    assert final["balanced"] is True
    conservation = _pool_block(ledger)["conservation"]
    assert conservation["balanced"] is True and conservation["vault"] == 5


def test_a_holder_still_out_at_stop_is_counted_not_lost(tmp_path):
    pc, vault, ledger = _controller(tmp_path)
    os.read(vault, 2)
    _append(ledger, {"event": "acquire", "tool": "ninja", "pid": os.getpid(), "tokens": 2, "t": 1.0})
    pc.stop()
    (final,) = _rows(ledger, "final")
    assert (final["vault"], final["holders"], final["outstanding"], final["balanced"]) == (3, 1, 2, True)


def _dead_holder(ledger, vault, tokens=2):
    """A wrapper that took `tokens` from the vault, logged its acquire and was SIGKILLed; no audit has run."""
    child = subprocess.Popen(["sleep", "30"])
    os.read(vault, tokens)
    _append(ledger, {"event": "acquire", "tool": "ninja", "pid": child.pid, "tokens": tokens, "t": 1.0})
    child.send_signal(signal.SIGKILL)
    child.wait()


def test_a_holder_killed_after_the_last_audit_is_refilled_at_stop(tmp_path):
    pc, vault, ledger = _controller(tmp_path)
    _dead_holder(ledger, vault)
    pc.stop()
    (final,) = _rows(ledger, "final")
    assert (final["vault"], final["outstanding"], final["refills"]["wrapper_audit"]) == (5, 0, 2)
    assert final["balanced"] is True


def test_the_broker_refills_a_holder_killed_after_its_last_tick(tmp_path):
    pc, vault, ledger = _controller(tmp_path, broker_owns_audit=True)
    broker = broker_mod.Broker(vault, {}, {}, ledger_path=str(ledger))
    _dead_holder(ledger, vault)
    pc.stop()
    broker.stop()
    final = _rows(ledger, "final")[-1]
    assert (final["vault"], final["outstanding"], final["refills"]["wrapper_audit"]) == (5, 0, 2)
    assert final["balanced"] is True


def _refuse_next_append(monkeypatch, ledger):
    """ENOSPC on the next append to `ledger` only: the `leaked` row is lost, the `final` row after it lands."""
    real, refused = builtins.open, []

    def once(file, mode="r", *args, **kwargs):
        if str(file) == str(ledger) and "a" in mode and not refused:
            refused.append(file)
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(file, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", once)
    return refused


@pytest.mark.parametrize("auditor", ["controller", "broker"])
def test_a_refill_whose_leaked_row_the_disk_refused_is_not_outstanding(tmp_path, monkeypatch, auditor):
    pc, vault, ledger = _controller(tmp_path, broker_owns_audit=auditor == "broker")
    broker = broker_mod.Broker(vault, {}, {}, ledger_path=str(ledger)) if auditor == "broker" else None
    _dead_holder(ledger, vault)
    if broker is not None:
        pc.stop()
    refused = _refuse_next_append(monkeypatch, ledger)
    (broker or pc).stop()
    assert refused, "the leaked row's append was refused"
    final = _rows(ledger, "final")[-1]
    assert _rows(ledger, "leaked") == []
    assert (final["vault"], final["outstanding"], final["balanced"]) == (5, 0, True)


def test_a_minted_token_unbalances_the_books_in_the_report(tmp_path):
    pc, vault, ledger = _controller(tmp_path)
    os.write(vault, b"+")
    pc.tick(busy_cores=CEILING - 0.5)
    pc.stop()
    conservation = _pool_block(ledger)["conservation"]
    assert (conservation["vault"], conservation["pool"], conservation["balanced"]) == (6, 5, False)
    assert conservation["surplus"] == 1


def test_a_minted_token_since_taken_still_unbalances_the_books(tmp_path):
    """UX-1462 review 3: the vault reads the pool again, but a token was minted on the way: surplus 1."""
    pc, vault, ledger = _controller(tmp_path)
    os.write(vault, b"+")
    pc.tick(busy_cores=CEILING - 0.5)
    os.read(vault, 1)
    pc.stop()
    row = _rows(ledger, "final")[-1]
    assert (row["vault"], row["pool"], row["surplus"], row["balanced"]) == (5, 5, 1, False)


def test_a_byte_minted_into_a_proxy_unbalances_the_books(tmp_path):
    """UX-1462 review 3: drained at exit as surplus and kept out of the vault - still a minted token."""
    pc, vault, ledger = _controller(tmp_path, broker_owns_audit=True)
    proxies = _io.create_jobserver_proxies(str(tmp_path / "px"), {"a.bst": "make"})
    broker = broker_mod.Broker(vault, proxies, {"a.bst": 0}, ledger_path=str(ledger))
    broker.note_running("a.bst", max_jobs=4)
    broker.tick()
    os.write(proxies["a.bst"], b"+")  # a client returned a token it never took
    pc.stop()
    broker.stop()
    row = _rows(ledger, "final")[-1]
    assert (row["pool"], row["vault"], row["lent"], row["surplus"], row["balanced"]) == (5, 5, 0, 1, False)


def test_a_token_an_unlogged_client_kept_unbalances_the_books(tmp_path):
    pc, vault, ledger = _controller(tmp_path)
    os.read(vault, 1)
    pc.stop()
    assert _pool_block(ledger)["conservation"]["balanced"] is False


def test_refills_are_summed_by_cause(tmp_path):
    pc, _vault, ledger = _controller(tmp_path)
    _append(ledger, {"event": "leaked", "element": "a.bst", "pid": None, "tokens": 3, "t": 1.0})
    _append(ledger, {"event": "leaked", "tool": "make", "pid": 4242, "tokens": 2, "t": 2.0})
    _append(ledger, {"event": "leaked", "element": "b.bst", "pid": 4343, "tokens": 4, "t": 3.0})
    _append(ledger, {"event": "drain", "element": "a.bst", "tokens": 4, "t": 4.0})
    _append(ledger, {"event": "surplus", "element": "a.bst", "tokens": 7, "t": 5.0})
    pc.stop()
    expected = {"sandbox_exit": 3, "wrapper_audit": 6, "drain_back": 4}
    assert _rows(ledger, "final")[0]["refills"] == expected
    assert _pool_block(ledger)["leaks_by_cause"] == expected


def test_the_broker_balances_what_it_lent_after_the_controller_stops(tmp_path):
    pc, vault, ledger = _controller(tmp_path, broker_owns_audit=True)
    proxies = _io.create_jobserver_proxies(str(tmp_path / "px"), {"a.bst": "make"})
    broker = broker_mod.Broker(vault, proxies, {"a.bst": 0}, ledger_path=str(ledger))
    broker.note_running("a.bst", max_jobs=4)
    broker.tick()
    os.read(proxies["a.bst"], 1)  # the element's make holds one of its three
    pc.stop()
    broker.stop()
    controller_row, broker_row = _rows(ledger, "final")
    assert controller_row["balanced"] is None, "a broker holds the lent count"
    books = (broker_row["vault"], broker_row["lent"], broker_row["pool"], broker_row["balanced"])
    assert books == (5, 0, 5, True), "stop drains a proxy still lent (UX-1462 review 2): 2 drained, 1 refilled"
    assert _pool_block(ledger)["conservation"]["balanced"] is True


def test_a_vault_the_broker_finds_inflated_is_unbalanced(tmp_path):
    pc, vault, ledger = _controller(tmp_path, broker_owns_audit=True)
    broker = broker_mod.Broker(vault, {}, {}, ledger_path=str(ledger))
    pc.stop()
    os.write(vault, b"++")
    broker.stop()
    assert _rows(ledger, "final")[-1]["balanced"] is False


def test_no_final_row_reads_as_unknown_not_balanced(tmp_path):
    _pc, _vault, ledger = _controller(tmp_path)
    block = _pool_block(ledger)
    assert block["conservation"] is None and block["leaks_by_cause"] is None


def test_a_broker_with_no_controller_row_names_why_it_reads_null(tmp_path):
    """UX-1462 review 3: a null verdict always says why."""
    _, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    broker_mod.Broker(vault, {}, {}, ledger_path=str(ledger)).stop()
    conservation = _pool_block(ledger)["conservation"]
    assert conservation["balanced"] is None
    assert "controller" in (conservation["unknown"] or ""), "no pool to read the vault against"


def test_a_controller_leaving_the_verdict_to_a_broker_names_why(tmp_path):
    pc, _vault, ledger = _controller(tmp_path, broker_owns_audit=True)
    pc.stop()
    conservation = _pool_block(ledger)["conservation"]
    assert conservation["balanced"] is None
    assert "broker" in (conservation["unknown"] or ""), "the verdict is the broker's row, and none was written"
