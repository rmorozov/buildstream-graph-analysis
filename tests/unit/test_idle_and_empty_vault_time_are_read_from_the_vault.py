"""UX-1463: idle token-seconds and empty-vault seconds are estimated from
the vault's own readable count (`FIONREAD`) sampled each tick, never from
the controller's `pool` counter: idle is the tokens unread at both ends of
an interval times its length, `vault_empty_s` an interval with none
readable at either end. UX-1463 review: endpoint estimates - what happens
between two samples is unobserved, so neither is a bound, and no page that
describes them may say so. The `final` row and
`jobserver_pool.token_seconds` carry them.
"""

import json
import os
import pathlib
import re

from tools.jobserver import pool, report_block

REPO = pathlib.Path(__file__).resolve().parents[2]

CEILING = 6
BAND = CEILING - 0.5  # within band: the controller never moves


def _controller(tmp_path, times):
    _, vault, _ = pool.open_jobserver(CEILING, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem")}
    pc = pool.PoolController(vault, CEILING, capacity=CEILING, ledger_path=str(ledger), psi_paths=paths)
    clock = iter(times)
    pc.clock = lambda: next(clock)
    return pc, vault, ledger


def _final(ledger):
    (row,) = [row for row in map(json.loads, ledger.read_text().splitlines()) if row.get("event") == "final"]
    return row


def test_a_full_vault_nobody_reads_is_idle_for_every_token_second(tmp_path):
    pc, _vault, ledger = _controller(tmp_path, [0, 1, 2, 3])
    for _ in range(3):
        pc.tick(busy_cores=BAND)
    pc.stop()
    final = _final(ledger)
    assert (final["idle_token_s"], final["vault_empty_s"], final["sampled_s"]) == (15, 0, 3)


def test_tokens_out_with_clients_empty_the_vault_though_the_pool_counts_five(tmp_path):
    pc, vault, ledger = _controller(tmp_path, [0, 1, 2, 3])
    os.read(vault, 5)
    for _ in range(3):
        pc.tick(busy_cores=BAND)
    pc.stop()
    final = _final(ledger)
    assert final["pool"] == 5
    assert (final["idle_token_s"], final["vault_empty_s"], final["sampled_s"]) == (0, 3, 3)


def test_an_interval_counts_only_what_both_ends_saw(tmp_path):
    pc, vault, ledger = _controller(tmp_path, [0, 1, 2, 3, 4, 5])
    pc.tick(busy_cores=BAND)  # 5 readable
    os.read(vault, 2)
    pc.tick(busy_cores=BAND)  # 3: min(5, 3) x 1
    pc.tick(busy_cores=BAND)  # 3: 3 x 1
    os.read(vault, 3)
    pc.tick(busy_cores=BAND)  # 0: min(3, 0), neither idle nor empty
    pc.tick(busy_cores=BAND)  # 0: empty 1
    pc.stop()  # 0: empty 1 more
    final = _final(ledger)
    assert (final["idle_token_s"], final["vault_empty_s"], final["sampled_s"]) == (6, 2, 5)


def test_stop_samples_the_interval_since_the_last_tick(tmp_path):
    pc, _vault, ledger = _controller(tmp_path, [0, 1, 3])
    pc.tick(busy_cores=BAND)
    pc.tick(busy_cores=BAND)
    pc.stop()
    final = _final(ledger)
    assert (final["idle_token_s"], final["sampled_s"]) == (15, 3)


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


def test_the_report_carries_both_next_to_conservation(tmp_path):
    pc, vault, ledger = _controller(tmp_path, [0, 2, 4])
    pc.tick(busy_cores=BAND)
    os.read(vault, 5)
    pc.tick(busy_cores=BAND)
    pc.stop()
    os.write(vault, b"+++++")
    block = _pool_block(ledger)
    assert block["token_seconds"] == {"idle_token_s": 0, "vault_empty_s": 2, "sampled_s": 4}
    assert block["conservation"] is not None


def test_no_final_row_reads_as_unmeasured_not_zero(tmp_path):
    pc, _vault, ledger = _controller(tmp_path, [0, 1])
    pc.tick(busy_cores=BAND)
    pc.tick(busy_cores=BAND)
    assert _pool_block(ledger)["token_seconds"] is None


def test_activity_entirely_between_two_ticks_is_unobserved(tmp_path):
    """Every token borrowed just after one tick and back just before the next:
    the vault was nearly empty all second, and the endpoints read it full."""
    pc, vault, ledger = _controller(tmp_path, [0, 1, 1])
    pc.tick(busy_cores=BAND)  # 5 readable
    taken = os.read(vault, 5)  # at 0.01 s
    os.write(vault, taken)  # at 0.99 s
    pc.tick(busy_cores=BAND)  # 5 readable
    pc.stop()
    final = _final(ledger)
    assert (final["idle_token_s"], final["vault_empty_s"], final["sampled_s"]) == (5, 0, 1), "an endpoint estimate"


def _described(text, start, end):
    return text[text.index(start) : text.index(end, text.index(start))]


def test_no_page_claims_a_bound_the_endpoint_samples_cannot_hold():
    cli = (REPO / "docs/guides/cli.md").read_text(encoding="utf-8")
    task = next((REPO / "docs/backlog/scenarios").glob("UX-1463-*.md")).read_text(encoding="utf-8")
    pages = {"cli.md": _described(cli, "`jobserver_pool.token_seconds`", "(`UX-1463`)"), "UX-1463": task}
    for name, text in pages.items():
        assert not re.search(r"(lower|upper) bound", text), f"{name} claims a bound"
    assert "unobserved" in pages["cli.md"], "cli.md says the time between samples is unobserved"
