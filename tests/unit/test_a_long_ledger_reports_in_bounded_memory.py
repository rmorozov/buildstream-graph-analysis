"""UX-1524 part B: `report_block` over a long ledger - its tracemalloc peak and the plane2 block it publishes
do not grow with the row count, and a reader given a `plane2/v3` report (the raw `jobserver_ledger`) derives
the same three reductions `plane2/v4` publishes.

The rows that scale are the controller's ticks and the shim's admission waits; the wrapper holds (one per
element) and the pool's moves are fixed, since `jobserver_holds` and the width series are O(holds) by design.
"""

import json
import tracemalloc

import pytest

from bga.correlate import compute_jobserver_block
from bga.plane2 import SCHEMA, jobserver_admission_wait
from tools.bga_timeline import jobserver_pool_series
from tools.jobserver import report_block
from tools.jobserver._jsonl import jsonl_rows

ELEMENTS = 1000
MOVES = 40  # the pool's changes over the whole run, at every scale
CAPACITY = 8
SMALL, LARGE = 10_000, 50_000
T0_US = 1_790_000_000_000_000


def _write_ledger(path, rows):
    """`rows` rows: a tick and an admission wait in turn, then one acquire/release pair per element."""
    ticks = rows // 2
    with open(path, "w", encoding="utf-8") as out:
        for i in range(ticks):
            pool = 2 + (i * MOVES // ticks) % 5
            tick = {"t_us": T0_US + i * 1000, "busy_cores": float(i % 9), "psi_some10": None, "pool": pool}
            out.write(json.dumps({**tick, "action": "hold", "reason": "band"}) + "\n")
            wait = {"event": "admission_wait", "element": f"e{i % ELEMENTS:04d}.bst", "wait_us": 1000 + i % 7}
            out.write(json.dumps(wait) + "\n")
        for n in range(ELEMENTS):
            row = {"tool": "ninja", "pid": 10_000 + n, "tokens": 2, "element": f"e{n:04d}.bst"}
            out.write(json.dumps({"event": "acquire", **row, "t": 1.0 + n}) + "\n")
            out.write(json.dumps({"event": "release", **row, "t": 2.0 + n}) + "\n")


def _capture(ledger):
    return {
        "jobserver": CAPACITY,
        "jobserver_seed": CAPACITY - 1,
        "jobserver_auth": "fd",
        "jobserver_pool_mode": "dynamic",
        "capacity": CAPACITY,
        "jobserver_ledger_path": str(ledger),
        "jobserver_status_path": None,
        "plan_path": None,
        "broker_status_path": None,
        "element_kinds_present": True,
        "jobserver_decisions_path": None,
        "jobserver_wrappers": None,
        "pid_to_element": {},
        "tool_pids": {},
        "element_ends": {},
    }


def _measured(tmp_path, rows):
    ledger = tmp_path / f"ledger-{rows}.jsonl"
    _write_ledger(ledger, rows)
    tracemalloc.start()
    try:
        block = report_block(_capture(ledger))
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    return peak, len(json.dumps(block)), block


@pytest.fixture(scope="module")
def scales(tmp_path_factory):
    root = tmp_path_factory.mktemp("ledger")
    return {rows: _measured(root, rows) for rows in (SMALL, LARGE)}


def test_the_peak_does_not_grow_with_the_rows(scales):
    small, large = scales[SMALL][0], scales[LARGE][0]
    assert large <= 1.1 * small, f"peak {small} B at {SMALL} rows, {large} B at {LARGE}"


def test_the_published_block_does_not_grow_with_the_rows(scales):
    small, large = scales[SMALL][1], scales[LARGE][1]
    assert large <= 1.1 * small, f"plane2 block {small} B at {SMALL} rows, {large} B at {LARGE}"
    assert "jobserver_ledger" not in scales[LARGE][2]
    assert len(scales[LARGE][2]["jobserver_pool_series"]) <= MOVES + 2


@pytest.fixture(scope="module")
def two_shapes(tmp_path_factory):
    """`(v4, v3)`: one ledger as `report_block` publishes it, and as a v3 report carried it raw."""
    root = tmp_path_factory.mktemp("shapes")
    ledger = root / "jobserver_ledger.jsonl"
    _write_ledger(ledger, 6_000)  # three waits per element
    with open(ledger, "a", encoding="utf-8") as out:
        for t_us in (T0_US + 10**9, T0_US + 10**9 + 1000):  # starved twice: the last tick is not a change
            out.write(json.dumps({"t_us": t_us, "busy_cores": 1.0, "pool": 0, "action": "withdraw"}) + "\n")
        out.write('{"event": "admission_wait", "element": "late.bst", "wait_us": 5}\n')
    v4 = {"schema": SCHEMA, **report_block(_capture(ledger))}
    v3 = {**v4, "schema": "plane2/v3", "jobserver_ledger": jsonl_rows(str(ledger))}
    for key in ("jobserver_shares", "jobserver_admission_wait_by_element", "jobserver_pool_series"):
        del v3[key]
    return v4, v3, jsonl_rows(str(ledger))


def test_correlate_reads_the_same_block_from_either_shape(two_shapes):
    v4, v3, _rows = two_shapes
    elements = [f"e{n:04d}.bst" for n in range(ELEMENTS)] + ["late.bst"]
    new, old = compute_jobserver_block(v4, elements), compute_jobserver_block(v3, elements)
    assert new == old
    assert new["tokens_idle_share"] > 0 and new["tokens_starved_share"] > 0
    assert new["per_element"]["late.bst"]["admission_wait_us"] == 5


def test_the_admission_wait_is_the_same_from_either_shape(two_shapes):
    """The CLI and correlate both read it through `jobserver_admission_wait`, off the parsed file."""
    v4, v3 = (json.loads(json.dumps(report)) for report in two_shapes[:2])
    assert jobserver_admission_wait(v4) == jobserver_admission_wait(v3)
    assert len(jobserver_admission_wait(v4)) == ELEMENTS + 1
    assert jobserver_admission_wait(v4)["e0000.bst"] == 1000 * 3 + 0 + 6 + 5  # rows 0, 1000, 2000: i % 7


def test_the_timeline_draws_the_same_pool_from_either_shape(two_shapes, tmp_path):
    v4, v3, rows = two_shapes
    drawn = {}
    for name, report in (("v4", v4), ("v3", v3)):
        (tmp_path / name).mkdir()
        (tmp_path / name / "plane2.json").write_text(json.dumps(report), encoding="utf-8")
        drawn[name] = jobserver_pool_series(str(tmp_path / name))
    assert drawn["v4"] == drawn["v3"]
    ticks = [(row["t_us"], row["pool"]) for row in rows if "action" in row]
    assert len(drawn["v4"]) < len(ticks)
    assert drawn["v4"][-1] == ticks[-1], "the counter ends at the last tick"
    at = 0
    for t_us, pool in ticks:  # a step function: each tick reads the pool of the last point at or before it
        while at + 1 < len(drawn["v4"]) and drawn["v4"][at + 1] == (t_us, pool):
            at += 1
        assert drawn["v4"][at][1] == pool, (t_us, pool, drawn["v4"][at])
