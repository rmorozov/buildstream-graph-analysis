"""UX-3742, UX-3923: which element held the job pool's slots longest, which waited longest for one, what rested, and which
makes lost the pool.

`tests/fixtures/two_makes_one_pool/ledger.jsonl` is a real run: two makes on one pool of 4, h.bst with eight jobs of 7 s,
w.bst with four of 1 s that starts beside it. The live cells run real makes (4.2.1, 4.3, 4.4.1) and ninja 1.13 under this
tree's gate, on a pool of three tokens.
"""

import json
import os
import pathlib
import random
import signal
import subprocess
import sys
import time

import pytest

from bga.correlate import compute_jobserver_block
from bga.report.text import _format_jobserver_table
from tests import jobserver_peak
from tests.unit.test_a_wrapped_make_ends_as_it_does_with_no_pool import (  # noqa: F401
    cell,
    make_dir,
    tools_built,
)
from tools.jobserver import ledger, slots

pytestmark = pytest.mark.timeout(120)
FIXTURE = pathlib.Path(__file__).parents[1] / "fixtures" / "two_makes_one_pool" / "ledger.jsonl"
WALL = 1_000_000.0  # the wall clock's lead over the monotonic one


def _tick(at, free, pool=3):
    """A tick's row, with the sample that the tick before it took at `at`."""
    out = None if free is None else pool - free
    return {"action": "hold", "t_us": round((WALL + at + 1) * 1e6), "mono_s": at, "vault": free, "out": out}


def _make(inv, at, end, held, wait=0, pid=10, most=1, element="", **more):
    row = {"tool": "make", "inv": inv, "make": f"{pid}:7:{pid}99", "element": element}
    yield {"event": "client", **row, "at_ns": int(at * 1e9)}
    if end is not None:
        figures = {"at_ns": int(at * 1e9), "end_ns": int(end * 1e9), "held_ns": int(held * 1e9), "held_max": most}
        yield {"event": "client_end", **row, **figures, "wait_ns": wait if wait is None else int(wait * 1e9), **more}


def _booked(event, inv, at, tokens, pid=5, tool="lld", **more):
    return {
        "event": event,
        "tool": tool,
        "pid": pid,
        "inv": inv,
        "t": WALL + at,
        "tokens": tokens,
        "element": "",
        **more,
    }


def _row(rows, name="a.bst", named=None):
    return slots.summarize_jobserver_slots(rows, named or {"7": "a.bst"})["by_element"][name]


def test_an_element_is_the_sum_of_its_clients():
    rows = [*_make("7", 1, 5, 6.0, 0.5, most=2), *_make("7", 2, 9, 1.5, 0.25, pid=11), *_make("8", 1, 2, 9.0)]
    row = _row(rows)
    assert (row["clients"], row["slots_peak"], row["slot_time_us"], row["wait_us"]) == (2, 2, 7_500_000, 750_000)
    assert (row["unread"], row["wait_unread"], row["lone_makes"]) == (0, 0, 0)
    assert slots.summarize_jobserver_slots(rows, {"7": "a.bst"})["unnamed"] == 1, "sandbox 8 has no name"


def test_a_client_is_named_by_its_sandbox_before_the_shims_name():
    rows = [*_make("7", 1, 2, 1.0, element="shared"), *_make("8", 1, 2, 2.0, element="shared")]
    read = slots.summarize_jobserver_slots(rows, {"7": "a.bst"})["by_element"]
    assert {name: row["slot_time_us"] for name, row in read.items()} == {"a.bst": 1_000_000, "shared": 2_000_000}


def test_a_client_that_never_wrote_its_end_is_unread_and_never_zero():
    row = _row([*_make("7", 1, None, 0)])
    assert (row["unread"], row["clients"], row["slot_time_us"], row["wait_us"]) == (1, 0, None, None)
    bad = [
        *_make("7", 5, 1, 1.0),
        *_make("7", 1, 5, 1.0, pid=11, held_ns="x"),
        *_make("7", 1, 5, 1.0, pid=12, held_max=-1),
    ]
    assert _row(bad)["unread"] == 3
    row = _row([*_make("7", 1, 5, 1.0, None)])  # a make with no pselect
    assert (row["wait_us"], row["wait_unread"], row["slot_time_us"]) == (None, 1, 1_000_000)


def test_a_wrapped_tools_tokens_count_and_a_relays_refill_is_no_wait():
    lone = [_booked("acquire", "7", 1, 3, wait_s=2.0), _booked("release", "7", 5, 3)]
    row = _row(lone)
    assert (row["slots_peak"], row["slot_time_us"], row["wait_us"]) == (3, 12_000_000, 2_000_000)
    relay = [_booked("acquire", "7", at, 1, wait_s=1.0, subpool="1:2") for at in (1, 2)]
    relay += [_booked("release", "7", at, 1, subpool="1:2") for at in (4, 6)]
    row = _row(relay)
    assert (row["slots_peak"], row["slot_time_us"], row["wait_us"], row["wait_unread"]) == (2, 7_000_000, None, 1)
    assert _row(lone[:1])["unread"] == 1 and _row([*lone[:1], _booked("leaked", "7", 9, 3)])["unread"] == 1
    held = [_booked("acquire", "7", 1, 1, tool="bst-scheduler"), *_make("7", 1, 2, 0)]
    assert _row(held)["slot_time_us"] == 0, "the scheduler's token is the element's own slot"


def test_the_unused_slots_are_split_by_whether_a_client_was_alive():
    ticks = [_tick(float(at), 0 if 2 <= at <= 6 else 3) for at in range(12)]
    idle = slots.summarize_jobserver_slots([*ticks, *_make("7", 0, 7.5, 9)])["idle"]
    assert idle == {
        "unused_us": 18_000_000,
        "beside_client_us": 7_500_000,
        "no_client_us": 10_500_000,
        "held_us": 15_000_000,
        "counted_us": 11_000_000,
        "gap_us": 0,
        "tick_us": 1_000_000,
        "held_error_us": 3_000_000,
    }
    wrapped = [_booked("acquire", "7", 0, 3), _booked("release", "7", 7.5, 3)]
    assert slots.summarize_jobserver_slots([*ticks, *wrapped])["idle"] == idle, "its rows are on the wall clock"
    mine = [_booked("acquire", "7", 1, 1, tool="bst-scheduler"), _booked("release", "7", 6, 1, tool="bst-scheduler")]
    assert slots.summarize_jobserver_slots([*ticks, *mine])["idle"]["held_us"] == 10_000_000


def test_a_relay_that_gives_back_in_other_lots_than_it_took_is_counted_whole():
    rows = [_booked("acquire", "7", at, 1, subpool="1:2") for at in (1, 2, 3)]
    row = _row([*rows, _booked("release", "7", 4, 3, subpool="1:2")])
    assert (row["unread"], row["slots_peak"], row["slot_time_us"]) == (0, 3, 6_000_000)
    rows = [_booked("acquire", "7", 1, 3), *(_booked("release", "7", at, 1) for at in (2, 3, 4))]
    assert _row(rows)["slot_time_us"] == 6_000_000
    assert _row(rows[:3])["unread"] == 1


def test_a_farms_loans_are_held_and_a_plans_dealt_tokens_are_not():
    lent = [_tick(at, 0, pool=6) for at in (1.0, 2.0)]
    assert slots.summarize_jobserver_slots(lent)["idle"]["held_us"] == 6_000_000
    for event in ({"event": "grant"}, {"event": "final", "source": "broker"}):
        assert slots.summarize_jobserver_slots([*lent, event])["idle"] is None
    held = [_booked(event, "7", 1, 1, tool="bst-scheduler") for event in ("acquire", "leaked")]
    assert slots.summarize_jobserver_slots([*lent, held[0]])["idle"]["held_us"] == 5_000_000, "open to the end"
    assert slots.summarize_jobserver_slots([*lent, *held])["idle"]["held_us"] == 6_000_000


def test_what_was_held_while_no_tick_counted_is_left_out_of_both_sides():
    ticks = [_tick(at, 0, pool=2) for at in (0.0, 1.0, 10.0, 11.0)]
    mine = [_booked("acquire", "7", 0, 1, tool="bst-scheduler"), _booked("release", "7", 11, 1, tool="bst-scheduler")]
    read = slots.summarize_jobserver_slots([*ticks, *mine])
    assert (read["idle"]["held_us"], read["idle"]["gap_us"]) == (2_000_000, 9_000_000)
    assert _capture(read)[0]["slot_time_unnamed_us"] == 2_000_000
    read = slots.summarize_jobserver_slots([*ticks, *mine, *_make("7", 0, 11, 9.0)], {"7": "h.bst"})
    assert _capture(read)[0]["slot_time_unnamed_us"] is None, "what it held in the gap may hide another's"


def test_a_client_with_no_end_leaves_the_split_unknown_and_the_whole_known():
    ticks = [_tick(1.0, 3), _tick(2.0, 3)]
    for rows in (_make("7", 1, None, 0), [_booked("acquire", "7", 1, 1)]):
        idle = slots.summarize_jobserver_slots([*ticks, *rows])["idle"]
        assert (idle["beside_client_us"], idle["no_client_us"], idle["unused_us"]) == (None, None, 3_000_000)


def test_spans_that_come_in_any_order_are_one_union():
    rng = random.Random(3742)
    for _ in range(200):
        spans = [(a, a + rng.randrange(0, 9)) for a in (rng.randrange(40) for _ in range(rng.randrange(1, 12)))]
        union, (a, b) = slots._Spans(spans), sorted(rng.sample(range(50), 2))
        covered = sum(any(s <= at and at + 1 <= e for s, e in spans) for at in range(a, b))
        assert union.within(a, b) == covered, (spans, a, b)
        assert list(union.starts) == sorted(union.starts) and all(s <= e for s, e in union.shifted(0))


def test_a_holder_of_many_open_tokens_costs_one_step_a_row():
    rows, steps = [_booked("acquire", "7", n, 1) for n in range(3000)], 0

    def count(_frame, _event, _arg):
        nonlocal steps
        steps += 1

    sys.setprofile(count)
    try:
        slots.summarize_jobserver_slots(rows)
    finally:
        sys.setprofile(None)
    assert steps < 100 * len(rows)
    assert not any(isinstance(getattr(h, name), list) for h in _taken(rows).holders.values() for name in h.__slots__)


def _taken(rows):
    taken = slots.Slots()
    for row in rows:
        taken.take(row)
    return taken


def test_a_vault_no_one_counted_is_unread_and_never_zero():
    for ticks in ([], [_tick(1.0, None), _tick(2.0, None)], [_tick(1.0, 0)], [_tick(1.0, 0), _tick(9.0, 0)]):
        read = slots.summarize_jobserver_slots([*_make("7", 1, 8, 1.0), *ticks], {"7": "a.bst"})
        assert read["idle"] is None and read["by_element"]["a.bst"]["slot_time_us"] == 1_000_000
    assert slots.summarize_jobserver_slots([{"action": "hold", "t_us": 1}, None, []]) is None


@pytest.mark.parametrize(
    "at, free", [(float("nan"), 0), ("1", 0), (True, 0), (1e300, 0), (10**400, 0), (1.0, "x"), (1.0, -1)]
)
def test_a_row_that_is_no_tick_is_passed_over(at, free):
    good = [_tick(1.5, 3), _tick(2.0, 3)]
    want = slots.summarize_jobserver_slots(good)
    assert slots.summarize_jobserver_slots([{**_tick(1.0, 0), "mono_s": at, "vault": free}, *good]) == want


def test_makes_that_lost_the_pool_are_counted_on_their_element():
    rows = [{"event": "alone", "inv": inv, "make": make, "element": ""} for inv, make in
            (("7", "10:10:1"), ("7", "10:10:1:3,4"), ("7", "11:12:3"), ("9", "5:5:5"))]  # fmt: skip
    assert _row(rows)["lone_makes"] == 2, "one make's two rows are one"


def _capture(read, names=("h.bst", "w.bst", "z.bst")):
    parallel = [{"element": name, "peak_work_concurrency": 0} for name in names]
    rows = [{"element": name, "build_root": name, "decision": "joined", "max_jobs": 4} for name in names[:2]]
    report = {"jobserver": 4, "per_element_parallelism": parallel, "jobserver_decisions": rows, "jobserver_slots": read}
    block = compute_jobserver_block(report, list(names))
    return block, "\n".join(_format_jobserver_table(block))


def test_the_report_names_the_holder_and_the_waiter_of_a_real_run():
    rows = [json.loads(line) for line in FIXTURE.read_text().splitlines()]
    read = slots.summarize_jobserver_slots(rows)
    held, waited = read["by_element"]["h.bst"], read["by_element"]["w.bst"]
    assert (held["slot_time_us"], waited["slot_time_us"]) == (42_034_020, 0)
    assert (held["wait_us"], waited["wait_us"]) == (7_004_657, 3_012_485)
    assert read["idle"]["held_us"] == pytest.approx(held["slot_time_us"] + waited["slot_time_us"], rel=0.05)
    block, text = _capture(read)
    assert [row["verdict"] for row in block["per_element"].values()] == [
        "drew",
        "offered, not drawn",
        "unknown_kind",
    ], "a held token is drawn, on a pool no wider than max-jobs too"
    assert "Held slots longest: h.bst 42.03 slot-s\n" in text
    assert "Waited longest for one: h.bst 7.00s, w.bst 3.01s" in text
    assert (
        "Slots unused: 42.55 slot-s, 0.37 of it while a tool that uses the pool ran and 42.19 while none did\n" in text
        and "no count" not in text
    )
    assert not any(row["at_least"] for row in block["longest_holders"] + block["longest_waits"]) and "≥" not in text
    read["by_element"]["w.bst"]["wait_us"] = 9_000
    assert "Waited longest for one: h.bst 7.00s\n" in _capture(read)[1], "9 ms is no wait"
    text = _capture(None)[1]  # a capture from before
    assert "slot" not in text.lower() and "wait" not in text


def test_the_report_says_what_no_element_accounts_for_and_who_lost_the_pool():
    rows = [_tick(float(at), 0) for at in range(6)] + [*_make("7", 0, 5, 2.0), *_make("7", 0, None, 0, pid=12)]
    rows += [{"event": "alone", "inv": "8", "make": f"{pid}:7:9"} for pid in (3, 4)]
    block, text = _capture(slots.summarize_jobserver_slots(rows, {"7": "h.bst", "8": "w.bst"}))
    assert block["slot_time_unnamed_us"] == 13_000_000
    assert "no element's name (cargo, rustc, a killed one): 13.00 slot-s" in text
    assert "Lost the pool and ran one job at a time: w.bst (2 makes)" in text
    assert "Not counted, as they wrote no end (killed, or no room to write it): h.bst (1 tool)" in text


def test_slot_time_under_a_name_that_is_no_element_is_not_accounted_for():
    rows = [_tick(float(at), 0) for at in range(6)] + [*_make("7", 0, 5, 15.0)]
    block, text = _capture(slots.summarize_jobserver_slots(rows, {"7": "shared"}))
    assert (block["longest_holders"], block["slot_time_unnamed_us"]) == ([], 15_000_000)
    assert "a killed one): 15.00 slot-s" in text


def test_a_sum_that_lacks_a_killed_tool_is_the_least_it_can_be():
    dead = [*_make("7", 0, None, 0, pid=12)]
    block, text = _capture(slots.summarize_jobserver_slots([*_make("7", 0, 5, 3.0, wait=1), *dead], {"7": "h.bst"}))
    assert "h.bst at least 3.00 slot-s" in text and "h.bst at least 1.00s" in text and "≥3.00" in text
    assert [block[key][0]["at_least"] for key in ("longest_holders", "longest_waits")] == [True, True]
    row = _capture(slots.summarize_jobserver_slots([*_make("7", 0, 5, 0, most=0), *dead], {"7": "h.bst"}))[0]
    row = row["per_element"]["h.bst"]
    assert (row["slots_peak"], row["slot_time_us"], row["wait_us"]) == (None, None, None), "no zero beside an unknown"


def test_unused_slots_over_a_gap_are_the_least_they_can_be():
    ticks = [_tick(at, 3) for at in (0.0, 1.0, 61.0, 62.0)]
    text = _capture(slots.summarize_jobserver_slots([*ticks, *_make("7", 0, 62, 0, most=0)], {"7": "h.bst"}))[1]
    assert "Slots unused: at least 6.00 slot-s" in text and "The pool was not counted for 60.00s" in text


def test_a_long_time_between_two_ticks_weighs_by_its_length():
    """What the ticks may miss grows with it: three short ones do not hide it."""
    idle = slots.summarize_jobserver_slots([_tick(at, 3) for at in (0.0, 1.0, 2.0, 3.0, 6.0)])["idle"]
    assert (idle["counted_us"], idle["tick_us"]) == (6_000_000, 2_000_000)


def test_a_token_that_moves_is_unused_or_held_and_never_neither():
    ticks = [_tick(float(at), 2 * (at % 2)) for at in range(11)]
    idle = slots.summarize_jobserver_slots(ticks)["idle"]
    assert (idle["unused_us"], idle["held_us"]) == (10_000_000, 20_000_000), "a pool of 3 for 10 s"


def test_a_lost_row_does_not_move_the_wall_clock():
    ticks = [_tick(float(at), 0) for at in range(60, 72)]
    ticks[0]["t_us"] -= 60_000_000
    mine = [_booked("acquire", "7", 60, 3, tool="bst-scheduler"), _booked("release", "7", 71, 3, tool="bst-scheduler")]
    assert slots.summarize_jobserver_slots([*ticks, *mine])["idle"]["held_us"] == 0


@pytest.mark.parametrize("wait, told, said", [(0, None, None), (2.0, 2_000_000, "h.bst at least 2.00s")])
def test_a_wait_that_is_known_in_part_is_not_the_whole(wait, told, said):
    rows = [*_make("7", 0, 5, 1.0, wait=wait), *_make("7", 0, 5, 1.0, wait=None, pid=12)]
    block, text = _capture(slots.summarize_jobserver_slots(rows, {"7": "h.bst"}))
    row = block["per_element"]["h.bst"]
    assert (row["wait_us"], row["waits_unread"]) == (told, 1)
    assert (said in text and "≥2.00s" in text) if said else "0.00s" not in text


def test_clients_that_held_none_leave_the_peak_to_answer():
    read = slots.summarize_jobserver_slots([*_make("7", 0, 5, 0, most=0)], {"7": "h.bst"})
    report = {"jobserver": 4, "jobserver_slots": read, "per_element_parallelism": []}
    report["jobserver_decisions"] = [{"element": "h.bst", "build_root": "r", "decision": "joined", "max_jobs": 4}]
    unread = slots.summarize_jobserver_slots([*_make("7", 0, None, 0)], {"7": "h.bst"})
    assert _verdict({**report, "jobserver_slots": unread}) is None, "it may have held some before it was killed"
    narrow = {**report, "per_element_parallelism": [{"element": "h.bst", "peak_work_concurrency": 2}]}
    assert _verdict({**narrow, "jobserver_slots": unread}) is None
    for peak, verdict in (
        (None, "offered, not drawn"),
        (2, "offered, not drawn"),
        (9, None),
    ):  # UX-3943: no tick counted
        if peak is not None:
            report["per_element_parallelism"] = [{"element": "h.bst", "peak_work_concurrency": peak}]
        assert _verdict(report) == verdict
    assert _verdict({**report, "jobserver_slots": unread}) is None, "UX-3943: nor does a wide peak tell"


def _verdict(report):
    return compute_jobserver_block(report, ["h.bst"])["per_element"]["h.bst"]["verdict"]


def test_a_shim_pid_two_sandboxes_had_names_neither():
    rows = [{"pid": 7, "element": "a.bst"}, {"pid": 8, "element": "b.bst"}, {"pid": 7, "element": "c.bst"}, {"pid": 9}]
    assert ledger._names_of(rows) == {"8": "b.bst"}


JOBS = """\
long: l1 l2 l3 l4 l5
tail: long ; @sleep 3
l%: ; @sleep 1
two: ; @sleep 0.3; $(MAKE) -f Makefile q1 q2 q3 QUICK=1
q%: ; @sleep 1
dies: d1 d2
d1: ; @sleep 0.5; kill -9 $$PPID
d2: ; @sleep 0.6
alone: n1 n2 ; @sleep 5
n%: ; @sleep 0.1
remade: long
ifdef REMAKE
include made.mk
made.mk: ; @echo 'X := 1' > $@
endif
"""


def _live(made, name, step, tmp_path):
    """The `client*` and holder rows of `step` as the sandbox `name`, beside the pool of three."""
    rows = tmp_path / "ledger.jsonl"
    (made.work / "Makefile").write_text(JOBS)
    made.env.update(BST_TRACE_JOBSERVER_LEDGER=str(rows), BST_TRACE_INVOCATION=name, BST_TRACE_ELEMENT=f"{name}.bst")
    path = made.env["PATH"].split(os.pathsep, 1)[1]  # no wrapper: the gate alone
    return subprocess.Popen(["sh", "-c", step], cwd=made.work, env={**made.env, "PATH": path}, pass_fds=made.fds), rows


def _read(rows):
    return slots.summarize_jobserver_slots([json.loads(line) for line in rows.read_text().splitlines() if line.strip()])


def _about(value, want):
    """A sleep never ends early, and a loaded host makes it late."""
    return want * 0.95e6 <= value <= want * 1.0e6 + 2.5e6


def test_a_real_make_writes_what_it_held_and_how_long_it_waited(cell, tools_built, tmp_path):  # noqa: F811
    made = cell(tools_built, "pair")
    make, rows = _live(made, "a", "make tail", tmp_path)  # its last job outlasts the allowance of `_about`
    assert make.wait() == 0 and made.home() == 3
    row = _read(rows)["by_element"]["a.bst"]
    assert (row["clients"], row["unread"], row["slots_peak"]) == (1, 0, 3)
    assert _about(row["slot_time_us"], 3.0), row
    assert _about(row["wait_us"], 1.0), f"four of five jobs up, the fifth waits a second: {row}"


def test_a_real_sub_make_counts_its_own_tokens_and_a_killed_make_is_unread(cell, tools_built, tmp_path):  # noqa: F811
    made = cell(tools_built, "pair")
    make, rows = _live(made, "a", "make two", tmp_path)
    assert make.wait() == 0
    row = _read(rows)["by_element"]["a.bst"]
    assert row["slots_peak"] == 2 and _about(row["slot_time_us"], 2.0), row
    make, rows = _live(made, "b", "make dies; make remade REMAKE=1", tmp_path)
    make.wait()
    row = _read(rows)["by_element"]["b.bst"]
    assert (row["unread"], row["clients"] >= 1) == (1, True), row


@pytest.mark.parametrize("goal", ["long", "two"])
def test_a_make_on_a_pool_of_its_own_is_counted_by_its_relay_alone(cell, tools_built, tmp_path, goal):  # noqa: F811
    made = cell(tools_built, "pair")
    make, rows = _live(made, "a", f"make -j8 {goal}", tmp_path)
    assert make.wait() == 0 and made.home() == 3
    text = rows.read_text()
    assert '"event":"client"' not in text and '"tool":"make-relay"' in text
    row = _read(rows)["by_element"]["a.bst"]
    assert row["slots_peak"] >= 2 and row["wait_us"] is None, row
    assert _about(row["slot_time_us"], 3.0 if goal == "long" else 2.0), row


@pytest.mark.parametrize("goal", ["long", "alone"])
def test_a_make_that_a_signal_ends_writes_what_it_held(cell, tools_built, tmp_path, goal):  # noqa: F811
    made = cell(tools_built, "pair")
    make, rows = _live(made, "a", f"exec make {goal}", tmp_path)
    end = time.monotonic() + 30
    while time.monotonic() < end and not (rows.exists() and '"client"' in rows.read_text()):
        time.sleep(0.01)
    time.sleep(0.7)
    make.send_signal(signal.SIGTERM)
    assert make.wait() == -signal.SIGTERM and made.home() == 3
    row = _read(rows)["by_element"]["a.bst"]
    assert (row["unread"], row["slots_peak"]) == (0, 3 if goal == "long" else 1), row
    assert row["wait_us"] >= (500_000 if goal == "long" else 0), "the wait that the signal ended"
    assert row["slot_time_us"] >= (1_000_000 if goal == "long" else 90_000)


def test_a_make_beside_its_own_pool_policy_is_counted(cell, tools_built, tmp_path):  # noqa: F811
    made = cell(tools_built, "pair")
    made.env["BST_TRACE_JOBSERVER_SUBPOOL"] = "off"
    make, rows = _live(made, "a", "make long", tmp_path)
    assert make.wait() == 0
    row = _read(rows)["by_element"]["a.bst"]
    assert row["slots_peak"] == 3 and _about(row["slot_time_us"], 3.0), row


WIDE = """
#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/select.h>
#include <unistd.h>
int main(void) {
    fd_set *wide = calloc(4, sizeof *wide);
    int ends[2];
    struct timespec none = {0, 0};
    if (pipe(ends) || dup2(ends[0], 1100) < 0 || write(ends[1], "x", 1) != 1) return 2;
    ((unsigned long *)wide)[1100 / 64] |= 1ul << 1100 % 64;
    int seen = pselect(1101, wide, NULL, NULL, &none, NULL);
    int bad = pselect(5, (fd_set *)8, NULL, NULL, &none, NULL);
    printf("%d %d %d\\n", seen, bad, errno == EFAULT);
}
"""


def test_a_strangers_pselect_is_not_looked_into(cell, tools_built, tmp_path):  # noqa: F811
    """A set wider than `fd_set`, which a fortified FD_ISSET aborts on, and one at no address."""
    (tmp_path / "wide.c").write_text(WIDE)
    subprocess.run(["gcc", "-w", "-o", tmp_path / "wide", tmp_path / "wide.c"], check=True)
    env = {**cell(tools_built, "pair").env}
    for more in ({}, {"LD_PRELOAD": ""}):
        done = subprocess.run(
            ["sh", "-c", f"ulimit -n 2048; exec {tmp_path}/wide"], env={**env, **more}, capture_output=True
        )
        assert (done.returncode, done.stdout) == (0, b"1 -1 1\n"), done


def test_a_job_that_prints_does_not_end_ninjas_wait(cell, tools_built, tmp_path):  # noqa: F811
    made = cell(tools_built, "fifo")
    jobs = "".join(f"build o{n}: r\n" for n in range(5))
    (made.work / "build.ninja").write_text(f"rule r\n  command = sleep 0.4; echo said; sleep 0.8\n{jobs}")
    ninja, rows = _live(made, "a", f"exec {jobserver_peak.client('ninja')}", tmp_path)
    assert ninja.wait() == 0
    assert _about(_read(rows)["by_element"]["a.bst"]["wait_us"], 1.2)


def test_a_real_ninja_writes_the_same(cell, tools_built, tmp_path):  # noqa: F811
    made = cell(tools_built, "fifo")
    jobserver_peak.ninja_jobs(made.work, made.work / "log", count=5, sleep=1)
    ninja, rows = _live(made, "a", f"exec {jobserver_peak.client('ninja')}", tmp_path)
    assert ninja.wait() == 0 and made.home() == 3
    row = _read(rows)["by_element"]["a.bst"]
    assert (row["clients"], row["slots_peak"]) == (1, 3)
    assert _about(row["slot_time_us"], 3.0) and _about(row["wait_us"], 1.0), row
