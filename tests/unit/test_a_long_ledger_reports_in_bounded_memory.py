"""UX-1524 part B: `report_block` over a long ledger - its tracemalloc peak and the plane2 block it publishes
do not grow with the controller's and the shim's rows, a hold-dominated ledger's peak grows by at most
`BYTES_PER_HOLD` a hold, and a reader given a `plane2/v3` report (the raw `jobserver_ledger`) derives the same
reductions `plane2/v4` publishes, malformed rows rejected alike.
"""

import json
import pathlib
import random
import subprocess
import sys
import tracemalloc

import pytest

from bga.correlate import compute_jobserver_block
from bga.plane2 import JOBSERVER_REDUCTIONS, SCHEMA, _reduce_ledger, jobserver_reductions
from tools.bga_timeline import jobserver_pool_series
from tools.bst_native_build_tracer import read_jobserver_escapes
from tools.jobserver import report_block
from tools.jobserver._jsonl import jsonl_rows
from tools.jobserver.ledger import (
    JOBSERVER_SERIES_CAP,
    _width_series,
    ledger_reductions,
    summarize_jobserver_holds,
    summarize_jobserver_tokens_by_element,
    tokens_by_element,
)

ROOT = pathlib.Path(__file__).resolve().parents[2]
ELEMENTS = 1000
MOVES = 40  # the pool's changes over the whole run, at every scale
CAPACITY = 8
SMALL, LARGE = 10_000, 50_000
T0_US = 1_790_000_000_000_000
HOLD_ELEMENTS = 40  # few enough that each element's width series is at its cap at both scales
HOLD_SMALL, HOLD_LARGE = 10_000, 50_000
BYTES_PER_HOLD = 20  # a completed duration under its tool and its element, 8 B each, and a byte saying so
#: Rows `bga.plane2.jobserver_reductions`' rule rejects, beside one good row of each kind.
MALFORMED = [
    {"event": "admission_wait", "element": "bad.bst", "wait_us": 2.5},
    {"event": "admission_wait", "element": "bad.bst", "wait_us": True},
    {"event": "admission_wait", "element": 7, "wait_us": 10},
    {"t_us": T0_US + 2 * 10**9, "busy_cores": True, "pool": 1, "action": "hold"},
    {"t_us": T0_US + 2 * 10**9, "busy_cores": 1.0, "pool": "3", "action": "hold"},
    {"t_us": T0_US + 2 * 10**9, "busy_cores": 1.0, "pool": False, "action": "hold"},
    {"t_us": float(T0_US), "busy_cores": 1.0, "pool": 1, "action": "hold"},
    {"t_us": T0_US + 2 * 10**9, "busy_cores": "1.0", "pool": 1, "action": "hold"},
]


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


def _write_holds(path, rows):
    """`rows` rows of acquire/release pairs over `HOLD_ELEMENTS` elements, four holds open at a time."""
    holds = rows // 2
    with open(path, "w", encoding="utf-8") as out:
        for i in range(holds + 3):
            for n, event in ((i, "acquire"), (i - 3, "release")):
                if 0 <= n < holds:
                    row = {"tool": "ninja", "pid": 10_000 + n, "inv": "i", "pidns": "p", "tokens": 1 + n % 4}
                    t = 1.79e9 + n * 0.01 + (0.025 + n % 7 * 0.001 if event == "release" else 0)
                    if event == "acquire":  # UX-1517: waits stream in a pass of their own, after the holds
                        row.update(want=4, got=row["tokens"], wait_s=n % 50 * 0.001)
                    out.write(json.dumps({"event": event, **row, "element": f"e{n % HOLD_ELEMENTS}.bst", "t": t}))
                    out.write("\n")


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


def _peak_here(ledger):
    tracemalloc.start()
    try:
        block = report_block(_capture(ledger))
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    return peak, block


def _measured(tmp_path, rows, write=_write_ledger):
    ledger = tmp_path / f"ledger-{rows}.jsonl"
    write(ledger, rows)
    # a fresh interpreter: inside push-check this file read 26 B a hold, alone 17 (tracemalloc sees the whole process)
    code = f"import json, sys; from tests.unit.{pathlib.Path(__file__).stem} import _peak_here; json.dump(_peak_here(sys.argv[1]), sys.stdout)"
    out = subprocess.run(
        [sys.executable, "-c", code, str(ledger)], cwd=ROOT, capture_output=True, check=True, text=True
    )
    peak, block = json.loads(out.stdout)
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
def hold_scales(tmp_path_factory):
    root = tmp_path_factory.mktemp("holds")
    return {rows: _measured(root, rows, _write_holds) for rows in (HOLD_SMALL, HOLD_LARGE)}


def test_a_hold_costs_its_durations_not_its_rows(hold_scales):
    (small, _, block), (large, _, _) = hold_scales[HOLD_SMALL], hold_scales[HOLD_LARGE]
    holds = (HOLD_LARGE - HOLD_SMALL) // 2
    assert large - small <= BYTES_PER_HOLD * holds, f"peak {small} B at {HOLD_SMALL} rows, {large} B at {HOLD_LARGE}"
    assert block["jobserver_holds"]["by_tool"]["ninja"]["holds"] == HOLD_SMALL // 2
    assert all(record["tokens_series_truncated"] for record in block["jobserver_tokens_by_element"].values())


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
        out.write("".join(json.dumps(row) + "\n" for row in MALFORMED))
    v4 = {"schema": SCHEMA, **report_block(_capture(ledger))}
    v3 = {**v4, "schema": "plane2/v3", "jobserver_ledger": jsonl_rows(str(ledger))}
    for key in JOBSERVER_REDUCTIONS:
        del v3[key]
    return v4, v3, jsonl_rows(str(ledger))


def test_correlate_reads_the_same_block_from_either_shape(two_shapes):
    v4, v3, _rows = two_shapes
    elements = [f"e{n:04d}.bst" for n in range(ELEMENTS)] + ["late.bst"]
    new, old = compute_jobserver_block(v4, elements), compute_jobserver_block(v3, elements)
    assert new == old
    assert new["tokens_idle_share"] > 0 and new["tokens_starved_share"] > 0
    assert new["per_element"]["late.bst"]["admission_wait_us"] == 5


def test_both_shapes_reject_the_same_malformed_rows(two_shapes):
    v4, v3 = (json.loads(json.dumps(report)) for report in two_shapes[:2])
    assert jobserver_reductions(v4) == jobserver_reductions(v3)
    assert v4["jobserver_rows_rejected"] == {"admission_wait": 3, "tick": 5}
    waits = v4["jobserver_admission_wait_by_element"]
    assert len(waits) == ELEMENTS + 1 and "bad.bst" not in waits
    assert waits["e0000.bst"] == 1000 * 3 + 0 + 6 + 5  # rows 0, 1000, 2000: i % 7


def test_the_timeline_draws_the_same_pool_from_either_shape(two_shapes, tmp_path):
    v4, v3, rows = two_shapes
    drawn = {}
    for name, report in (("v4", v4), ("v3", v3)):
        (tmp_path / name).mkdir()
        (tmp_path / name / "plane2.json").write_text(json.dumps(report), encoding="utf-8")
        drawn[name] = jobserver_pool_series(str(tmp_path / name))
    assert drawn["v4"] == drawn["v3"]
    ticks = [(row["t_us"], row["pool"]) for row in rows if "action" in row and row not in MALFORMED]
    assert len(drawn["v4"]) < len(ticks)
    assert drawn["v4"][-1] == ticks[-1], "the counter ends at the last tick"
    at = 0
    for t_us, pool in ticks:  # a step function: each tick reads the pool of the last point at or before it
        while at + 1 < len(drawn["v4"]) and drawn["v4"][at + 1] == (t_us, pool):
            at += 1
        assert drawn["v4"][at][1] == pool, (t_us, pool, drawn["v4"][at])


def _wrapper(event, pid, t, element="w.bst", tokens=1):
    return {
        "event": event,
        "tool": "make",
        "pid": pid,
        "inv": "i",
        "pidns": "p",
        "tokens": tokens,
        "element": element,
        "t": t,
    }


def test_a_release_and_an_acquire_at_one_instant_are_never_open_together():
    """The streamed peak sweeps ends before starts at an equal `t`, whichever row the file holds first."""
    rows = [_wrapper("acquire", 1, 5.0), _wrapper("acquire", 2, 10.0), _wrapper("release", 1, 10.0)]
    holds = summarize_jobserver_holds([*rows, _wrapper("release", 2, 12.0)])
    assert holds["by_tool"]["make"]["peak_holders"] == 1


def test_a_row_far_out_of_order_still_draws_the_series_in_t_order():
    """A row written more than the streaming window late rebuilds its element's series from every row."""
    rows = [
        _wrapper(event, n, 100.0 + n + (event == "release") * 0.5)
        for n in range(40)
        for event in ("acquire", "release")
    ]
    rows.append(_wrapper("acquire", 99, 50.0, tokens=3))
    record = summarize_jobserver_tokens_by_element(rows, {})[0]["w.bst"]
    whole, open_intervals = _width_series(tokens_by_element(rows, {})[0]["w.bst"])
    assert (
        record["tokens_held_series"] == whole[:JOBSERVER_SERIES_CAP] and record["tokens_series_open"] == open_intervals
    )
    assert record["tokens_held_series"][0] == [50_000_000, 3]


def _relay(event, t, pid=7, element="w.bst"):
    """UX-1543: a relay's row - one token each, its key's rows adding, as `pool._HolderTail` reads them."""
    return {**_wrapper(event, pid, t, element), "tool": "make-relay", "subpool": "15:9", "width": 8}


@pytest.mark.parametrize("late", [False, True])
def test_a_relays_rows_add_in_the_width_series(late):
    """Breaker, round 184: three 1-token acquires under one key are 3 held, not 1 - streamed and rebuilt alike."""
    rows = [_relay("acquire", 10.0 + n) for n in range(3)] + [_relay("release", 20.0 + n) for n in range(3)]
    rows += [_wrapper("acquire", 1, 11.5, tokens=2), _wrapper("release", 1, 12.5, tokens=2)]
    if late:  # written behind 40 later rows: the element's series is rebuilt by `_width_series`
        rows = [_wrapper("acquire", 100 + n, 300.0 + n) for n in range(40)] + rows
    series = summarize_jobserver_tokens_by_element(rows, {})[0]["w.bst"]["tokens_held_series"]
    widths = [width for t, width in series if t < 100_000_000]
    assert widths == [1, 2, 4, 5, 3, 2, 1, 0], series
    assert [w for t, w in _width_series(tokens_by_element(rows, {})[0]["w.bst"])[0] if t < 100_000_000] == widths


@pytest.mark.parametrize("event", ["leaked", "closed"])
def test_one_audit_row_closes_every_hold_its_tokens_cover(event):
    """Breaker, round 184: a relay's three 1-token holds, refunded by one row of 3 - audited 3, open 0; a
    shortfall leaves the rest open, and a wrapper's one 2-token hold is closed by its row of 2 alone."""
    rows = [_relay("acquire", 10.0 + n) for n in range(3)] + [_wrapper("acquire", 1, 11.0, tokens=2)]
    audit = {key: _relay(event, 30.0)[key] for key in ("event", "pid", "inv", "pidns", "t")}
    held = summarize_jobserver_holds([*rows, {**audit, "tokens": 3}])["by_tool"]
    assert (held["make-relay"]["audited"], held["make-relay"]["open"]) == (3, 0)
    held = summarize_jobserver_holds([*rows, {**audit, "tokens": 2, "shortfall": 1}])["by_tool"]
    assert (held["make-relay"]["audited"], held["make-relay"]["open"]) == (2, 1)
    held = summarize_jobserver_holds([*rows, {**audit, "pid": 1, "tokens": 2}])["by_tool"]
    assert (held["make"]["audited"], held["make"]["open"], held["make-relay"]["open"]) == (1, 0, 3)


def test_late_rows_are_counted_one_by_one():
    """Breaker, round 184: three releases written behind the pairing window are three rows out of order, not
    one - a late row taken first must not lower the mark the next is read against."""
    rows = [
        _relay(event, 100.0 + n + (event == "release") * 0.5, pid=n)
        for n in range(600)
        for event in ("acquire", "release")
    ]
    late = [_relay("release", 50.0 + n, pid=9000 + n) for n in range(3)]
    assert summarize_jobserver_holds([*rows, *late])["out_of_order"] == 3


def test_a_ledger_grown_between_the_two_passes_is_read_without_raising():
    """A suspect the breaker named, real: the second pass met a hold the first never booked (IndexError)."""

    class Growing:
        read = False  # a pass read to its end: the next one finds a hold appended since

        def __iter__(self):
            extra = [_wrapper("acquire", 50, 40.0), _wrapper("release", 50, 41.0)] if self.read else []
            yield from [_wrapper("acquire", 1, 10.0), _wrapper("release", 1, 11.0), *extra]
            self.read = True

    assert summarize_jobserver_holds(Growing())["by_tool"]["make"]["holds"] == 1


def test_a_row_appended_with_an_earlier_t_books_no_peak_to_another_hold():
    """Breaker 184b #4: a hold's index followed heap pop order, so a row appended between the passes with an earlier
    `t` shifted every later index and an open hold read another's completion. Each tool reads as the snapshot does."""
    first = [
        _wrapper("acquire", 1, 1.0, "never"),
        _wrapper("acquire", 2, 2.0, "done"),
        _wrapper("release", 2, 3.0, "done"),
    ]
    late = [_wrapper("acquire", 3, 0.5, "late")]  # another writer's row, stamped before the first pass's

    class Growing:
        read = False

        def __iter__(self):
            yield from [*first, *late] if self.read else first
            self.read = True

    def peaks(rows):
        return {name: held["peak_holders"] for name, held in summarize_jobserver_holds(rows)["by_element"].items()}

    assert peaks(Growing()) == {"never": 0, "done": 1} == peaks(first), peaks(Growing())


class _TicksThenHolds:
    """`ticks` controller rows, then `ELEMENTS` holds: re-iterable, generated, so a million rows cost no file."""

    def __init__(self, ticks):
        self.ticks = ticks

    def __iter__(self):
        tick = {"t_us": T0_US, "busy_cores": 1.0, "psi_some10": None, "pool": 4, "action": "hold"}
        yield from (tick for _ in range(self.ticks))
        for n in range(ELEMENTS):
            yield _wrapper("acquire", 10_000 + n, 1.0 + n, f"e{n:04d}.bst")
            yield _wrapper("release", 10_000 + n, 2.0 + n, f"e{n:04d}.bst")


def _holds_peak(ticks):
    tracemalloc.start()
    try:
        assert summarize_jobserver_holds(_TicksThenHolds(ticks))["by_tool"]["make"]["holds"] == ELEMENTS
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def _holds_peak_fresh(ticks):
    # a fresh interpreter: inside push-check on the merged round this read 1.149x, alone 1.0x
    code = f"import sys; from tests.unit.{pathlib.Path(__file__).stem} import _holds_peak; print(_holds_peak(int(sys.argv[1])))"
    out = subprocess.run([sys.executable, "-c", code, str(ticks)], cwd=ROOT, capture_output=True, check=True, text=True)
    return int(out.stdout)


def test_a_million_rows_before_the_holds_cost_the_pairing_nothing():
    """Breaker 184c #4: a hold keyed by its row's file position kept a byte per row up to the last acquire, 1.51x
    `report_block`'s peak at 1M ticks; keyed by its acquire's count it keeps a byte per hold."""
    small, large = _holds_peak_fresh(SMALL), _holds_peak_fresh(1_000_000)
    assert large <= 1.1 * small, f"peak {small} B at {SMALL} ticks, {large} B at 1,000,000"


def _escape_peak(tmp_path, rows):
    """`read_jobserver_escapes`' tracemalloc peak over a ledger of `rows` relay rows across 50 sub-pools."""
    ledger, log = tmp_path / f"relays-{rows}.jsonl", tmp_path / "plane2.log"
    with open(ledger, "w", encoding="utf-8") as out:
        for n in range(rows):
            row = {**_relay("acquire" if n % 2 else "release", 1.0 + n, pid=n % 50), "subpool": f"15:{n % 50}"}
            out.write(json.dumps(row) + "\n")
    log.write_text("START pid=2 ppid=1 ts=1.0 element=e.bst inv=i jsauth=3,3@15:999 cmd=sh -c make\n")
    tracemalloc.start()
    try:
        assert read_jobserver_escapes(str(log), str(ledger)) == {}
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def test_the_escape_reader_streams_the_ledger(tmp_path):
    """Breaker, round 184: the reader listed the whole ledger, 1,037 MB RSS at 1M rows; its peak is now the
    sub-pools it keeps, flat from 10k rows to 50k."""
    small, large = _escape_peak(tmp_path, SMALL), _escape_peak(tmp_path, LARGE)
    assert large <= 1.1 * small, f"peak {small} B at {SMALL} relay rows, {large} B at {LARGE}"


_VALUES = [None, True, False, 0, 1, 3, -2, 2.5, float("nan"), float("inf"), "3", "e.bst", 7, [1], {"x": 1}]
#: `10**400`, `-10**400`: ints no float holds (breaker, round 184: `math.isfinite` raised on one); `2**1023` does.
_VALUES += [10**400, -(10**400), 2**1023]


def _random_row(rng):
    """A tick or an admission wait whose every field may be malformed, or a row of neither kind."""
    kind = rng.random()
    if kind < 0.45:
        row = {"action": "hold", "busy_cores": rng.choice([*_VALUES, 1.0, 6.5, 7.0, 8.0])}
        row.update(pool=rng.choice([*_VALUES, 0, 0, 2, 2]), t_us=rng.choice([*_VALUES, T0_US, T0_US + 1000]))
    elif kind < 0.9:
        row = {"event": "admission_wait", "element": rng.choice([*_VALUES, "a.bst"]), "wait_us": rng.choice(_VALUES)}
    else:
        row = rng.choice(["x", 3, {"event": "acquire", "pid": 1, "tokens": 1, "t": 1.0}])
    for key in [key for key in row if rng.random() < 0.05] if isinstance(row, dict) else []:
        del row[key]
    return row


def test_a_busy_count_no_float_holds_is_a_rejected_row_not_a_raise(tmp_path):
    """Breaker, round 184: one tick with a 400-digit `busy_cores` raised OverflowError out of `report_block`."""
    ledger = tmp_path / "ledger.jsonl"
    ledger.write_text(json.dumps({"t_us": T0_US, "busy_cores": 10**400, "pool": 2, "action": "hold"}) + "\n")
    assert report_block(_capture(ledger))["jobserver_rows_rejected"] == {"admission_wait": 0, "tick": 1}


@pytest.mark.parametrize("seed", range(40))
def test_the_two_reducers_agree_on_any_ledger(seed):
    """`tools` stands alone (UX-1466) and `bga` never imports it, so the reduction is written twice; same input,
    same four outputs, malformed rows included."""
    rng = random.Random(seed)
    rows = [_random_row(rng) for _ in range(rng.randint(0, 200))]
    capacity = rng.choice([None, 0, 4, 8])
    assert ledger_reductions(rows, capacity) == _reduce_ledger(rows, capacity)


def test_a_row_written_behind_the_pairing_window_is_counted():
    rows = [
        _wrapper(event, n, 100.0 + n + (event == "release") * 0.5)
        for n in range(600)
        for event in ("acquire", "release")
    ]
    assert summarize_jobserver_holds([*rows[:-2], rows[-1], rows[-2]]) == summarize_jobserver_holds(rows)
    late = _wrapper("release", 999, 99.0)
    holds = summarize_jobserver_holds([*rows, late, _wrapper("acquire", 999, 98.0)])
    assert holds["out_of_order"] == 2 and holds["unpaired"] == 1


if __name__ == "__main__":  # the hand measurement: `python3 -m tests.unit.<this module> ticks|holds ROWS ...`
    import tempfile

    with tempfile.TemporaryDirectory() as root:
        for count in map(int, sys.argv[2:]):
            write = _write_holds if sys.argv[1] == "holds" else _write_ledger
            peak, size, _ = _measured(pathlib.Path(root), count, write)
            print(f"{sys.argv[1]} rows {count:>8} peak {peak:>12,} B  plane2 block {size:>9,} B")
