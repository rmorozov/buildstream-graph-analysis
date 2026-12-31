"""UX-3943: an element that ran wider than its `max-jobs` with no client that held a slot is outside the pool where the
slots no one named cannot be its own, and not known where they can.

`tests/fixtures/ninja_beside_the_pool/report.json` is the freedesktop-sdk capture of run 52081362811, cut to what the verdict
reads: `components/ninja.bst` builds itself with `./ninja.bootstrap`, a name no wrapper and no counter knows.
"""

import bisect
import copy
import json
import math
import pathlib
import random

import pytest

from bga.correlate import compute_jobserver_block, jobserver_undrawn
from tools.jobserver.slots import summarize_jobserver_slots

FIXTURE = pathlib.Path(__file__).parents[1] / "fixtures" / "ninja_beside_the_pool" / "report.json"
NINJA = "components/ninja.bst"


@pytest.fixture
def report():
    return json.loads(FIXTURE.read_text())


def _verdicts(report, *less):
    ran = [row["element"] for row in report["per_element_parallelism"] if row["element"] not in less]
    return {uid: row["verdict"] for uid, row in compute_jobserver_block(report, ran)["per_element"].items()}


def test_a_ninja_under_another_name_is_outside_and_the_rest_still_drew(report):
    told = _verdicts(report)
    assert told.pop(NINJA) == "outside the pool"
    assert sorted(told.values()) == ["drew"] * 12 + ["offered, not drawn"] * 9 + ["waited, got none"]


def test_an_element_whose_cargo_may_have_held_the_unnamed_slots_is_not_known(report):
    """What a cargo of `ninja.bst` holding three slots for its run would leave: held, and in no client's row."""
    report["jobserver_slots"]["idle"]["held_us"] += 3 * 99_000_000
    told = _verdicts(report)
    assert told[NINJA] is None and list(told.values()).count("drew") == 12


def test_no_element_that_held_slots_would_be_ruled_out_were_it_uncounted(report):
    """What makes it proof: strike any counted element's row, as if its tool kept no count, and the slots left unnamed cover it."""
    held = report["jobserver_slots"]["by_element"]
    ran = [row["element"] for row in report["per_element_parallelism"]]
    counted = [uid for uid in ran if (held.get(uid) or {}).get("slot_time_us")]
    assert len(counted) == 12
    for uid in counted:
        struck = copy.deepcopy(report)
        del struck["jobserver_slots"]["by_element"][uid]
        assert jobserver_undrawn(struck, ran)[uid] is False, uid


def _uncounted(report):
    report["jobserver_slots"]["idle"]["gap_us"] = 20_000_000  # four slots for 20 s: a cargo could have had them


def _no_ticks(report):
    report["jobserver_slots"]["idle"] = None


def _no_gap_told(report):
    del report["jobserver_slots"]["idle"]["gap_us"]


def _no_tick_told(report):
    del report["jobserver_slots"]["idle"]["tick_us"]


def _no_error_told(report):
    del report["jobserver_slots"]["idle"]["held_error_us"]


def _slow_ticks(report):
    """Two seconds apart: jobs of a cargo that are shorter may lie between them."""
    report["jobserver_slots"]["idle"]["tick_us"] = 2_000_000


def _no_cpu(report):
    report["binary_cost"][NINJA] = {"available": False}


def _no_ceiling(report):
    report["jobserver_pool"]["ceiling"] = None


def _near(report):
    """17.5 s beyond one core: 2.4 slot-s are unnamed, 13.4 may lie between the ticks, 15.4 with the holds that are named."""
    report["binary_cost"][NINJA]["measured_cpu_us"] = 116_904_000


@pytest.mark.parametrize(
    "lacks",
    [_uncounted, _no_ticks, _no_gap_told, _no_tick_told, _no_error_told, _slow_ticks, _no_cpu, _no_ceiling, _near],
)
def test_what_the_capture_cannot_rule_out_is_not_known(report, lacks):
    lacks(report)
    assert _verdicts(report)[NINJA] is None


def _sampled(held, ticks):
    """The figures of a pool of four, looked at at `ticks`, that lent three tokens for each `(from, to)` of `held`."""
    rows = []
    for at in ticks:
        last = bisect.bisect_right(held, (at, math.inf)) - 1
        out = 3 if last >= 0 and at < held[last][1] else 0
        rows.append({"action": "hold", "t_us": round(at * 1e6), "mono_s": at, "vault": 4 - out, "out": out})
    return summarize_jobserver_slots(rows)


def _cargo(seed):
    """Jobs of 0.2 s on three slots at random times of a run of 1,000 s, and the CPU they took beside the free slot's."""
    dice, at, held = random.Random(seed), 0.0, []
    while (at := at + dice.expovariate(0.5)) < 999:
        held.append((at, at + 0.2))
        at += 0.2
    report = {
        "jobserver_pool": {"ceiling": 4},
        "jobserver_slots": _sampled(held, range(1001)),
        "per_element_parallelism": [{"element": "a.bst", "element_span_s": 1000.0}],
    }
    return report | {"binary_cost": {"a.bst": {"measured_cpu_us": 1000e6 + 3e6 * sum(b - a for a, b in held)}}}


def test_a_cargo_whose_jobs_fall_between_the_ticks_is_never_called_outside():
    """The ticks fall on its jobs by chance, so they can count far less than it held; without the deviations some read outside."""
    assert not [seed for seed in range(60) if jobserver_undrawn(_cargo(seed), ["a.bst"])["a.bst"]]


def _beside_short_jobs(seed):
    """A cargo that held a slot for 30 s of an hour, beside another element's jobs of 0.3 s, whose slots are named."""
    dice, at, jobs = random.Random(seed), 0.0, []
    while (at := at + dice.expovariate(1.0)) < 3599:
        jobs.append((at, at + 0.3))
        at += 0.3
    ticks = [tick * 0.283 for tick in range(12700)]
    cargo = 30e6
    idle = _sampled(jobs, ticks)["idle"]
    idle["held_us"] += cargo
    named = {"b.bst": {"clients": 1, "slot_time_us": 3e6 * sum(b - a for a, b in jobs)}}
    return {
        "jobserver_pool": {"ceiling": 4},
        "jobserver_slots": {"by_element": named, "idle": idle},
        "per_element_parallelism": [{"element": "a.bst", "element_span_s": 60.0}],
        "binary_cost": {"a.bst": {"measured_cpu_us": 60e6 + cargo}},
    }


def test_a_cargo_beside_many_short_jobs_of_another_element_is_never_called_outside():
    """The count of those jobs is off by chance too, and by more than this cargo alone could be missed for."""
    assert not [seed for seed in range(40) if jobserver_undrawn(_beside_short_jobs(seed), ["a.bst", "b.bst"])["a.bst"]]


def test_the_same_run_with_nothing_drawn_is_outside():
    """The allowance is no blanket: three cores for as long, and the pool untouched."""
    report = _cargo(0) | {"jobserver_slots": _sampled([], range(1001))}
    assert jobserver_undrawn(report, ["a.bst"])["a.bst"] is True


def test_a_client_of_no_element_of_the_build_may_be_this_ones(report):
    assert _verdicts(report, "components/icu.bst")[NINJA] is None


@pytest.mark.parametrize("slots", [None, "no clients"])
def test_a_capture_that_counts_no_clients_is_read_by_the_peak(report, slots):
    """An older one, or one whose gate was off: every make's slots are unnamed there."""
    if slots:
        slots = {**report["jobserver_slots"], "by_element": {}}
    report["jobserver_slots"] = slots
    assert _verdicts(report)[NINJA] == "drew"


def test_the_element_built_alone_is_outside_too(report):
    """The others cached: nothing counted itself, and nothing was out of the pool that could be this one's."""
    report["jobserver_slots"]["by_element"] = {}
    report["jobserver_slots"]["idle"]["held_us"] = 0
    assert _verdicts(report)[NINJA] == "outside the pool"


def test_a_killed_client_at_a_wide_peak_is_not_known_unless_the_slots_rule_it_out(report):
    row = copy.deepcopy(next(iter(report["jobserver_slots"]["by_element"].values())))
    row.update(clients=0, unread=1, slots_peak=None, slot_time_us=None, wait_us=None)
    report["jobserver_slots"]["by_element"][NINJA] = row
    assert _verdicts(report)[NINJA] == "outside the pool"
    report["jobserver_slots"]["idle"]["held_us"] += 100_000_000
    assert _verdicts(report)[NINJA] is None
