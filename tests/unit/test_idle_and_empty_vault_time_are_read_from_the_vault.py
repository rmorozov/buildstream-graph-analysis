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

from tools.jobserver import _io, report_block
from tools.jobserver import controller as controller_mod

REPO = pathlib.Path(__file__).resolve().parents[2]

CEILING = 6
BAND = CEILING - 0.5  # within band: the controller never moves


def _controller(tmp_path, times):
    _, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem")}
    pc = controller_mod.PoolController(vault, CEILING, capacity=CEILING, ledger_path=str(ledger), psi_paths=paths)
    clock = iter(times)
    pc.clock = lambda: next(clock)
    return pc, vault, ledger


def _final(ledger):
    (row,) = [
        row
        for row in map(json.loads, filter(str.strip, ledger.read_text().splitlines()))
        if row.get("event") == "final"
    ]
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
    assert block["token_seconds"] == {"idle_token_s": 0, "vault_empty_s": 2, "sampled_s": 4, "proxy_empty_s": None}
    assert block["conservation"] is not None


def test_no_final_row_reads_as_unmeasured_not_zero(tmp_path):
    pc, _vault, ledger = _controller(tmp_path, [0, 1])
    pc.tick(busy_cores=BAND)
    pc.tick(busy_cores=BAND)
    assert _pool_block(ledger)["token_seconds"] is None


def _true_seconds(timeline):
    """`(unread token-seconds, empty seconds)` of a piecewise-constant `[(t, readable), ...]`."""
    idle = empty = 0.0
    for (t0, readable), (t1, _next) in zip(timeline, timeline[1:]):
        idle += readable * (t1 - t0)
        empty += (t1 - t0) if readable == 0 else 0.0
    return round(idle, 6), round(empty, 6)


def test_activity_entirely_between_two_ticks_is_unobserved(tmp_path):
    """Every token borrowed just after one tick and back just before the next: the
    vault was empty 0.98 s of the second, and the endpoints read it full all second."""
    pc, vault, ledger = _controller(tmp_path, [0, 1, 1])
    pc.tick(busy_cores=BAND)
    timeline = [(0.0, _io._readable_tokens(vault))]
    taken = os.read(vault, 5)
    timeline.append((0.01, _io._readable_tokens(vault)))
    os.write(vault, taken)
    timeline.append((0.99, _io._readable_tokens(vault)))
    pc.tick(busy_cores=BAND)
    timeline.append((1.0, _io._readable_tokens(vault)))
    pc.stop()
    assert [readable for _t, readable in timeline] == [5, 0, 5, 5], "read off the FIFO, not assumed"
    true_idle, true_empty = _true_seconds(timeline)
    assert (true_idle, true_empty) == (0.1, 0.98)
    final = _final(ledger)
    assert (final["idle_token_s"], final["vault_empty_s"], final["sampled_s"]) == (5, 0, 1), "an endpoint estimate"
    assert final["idle_token_s"] > true_idle, "idle read 50x the token-seconds really unread"
    assert final["vault_empty_s"] < true_empty, "0.98 s of empty vault read as none"


def _described(text, start, end):
    return text[text.index(start) : text.index(end, text.index(start))]


#: UX-1463 review: no bound, however phrased.
BOUND_CLAIM = re.compile(r"(lower|upper) bound|\bat (least|most)\b|\bno (more|less) than\b", re.I)


def test_no_page_claims_a_bound_the_endpoint_samples_cannot_hold():
    cli = (REPO / "docs/guides/cli.md").read_text(encoding="utf-8")
    task = next((REPO / "docs/backlog/scenarios").glob("UX-1463-*.md")).read_text(encoding="utf-8")
    audit = (REPO / "docs/audits/round-180.md").read_text(encoding="utf-8").splitlines()
    named = [line for line in audit if re.search(r"idle_token_s|vault_empty_s|token_seconds", line)]
    assert named, "round-180.md names the figures"
    pages = {
        "cli.md": _described(cli, "`jobserver_pool.token_seconds`", "(`UX-1463`)"),
        "UX-1463": task,
        "round-180.md": "\n".join(named),
    }
    for name, text in pages.items():
        assert not BOUND_CLAIM.search(text), f"{name} claims a bound: {BOUND_CLAIM.search(text).group(0)!r}"
    assert "unobserved" in pages["cli.md"], "cli.md says the time between samples is unobserved"
