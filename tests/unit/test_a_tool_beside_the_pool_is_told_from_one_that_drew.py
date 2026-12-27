"""UX-3943: an element that ran wider than its `max-jobs` with no client that held a slot is outside the pool where the
slots no one named cannot be its own, and not known where they can.

`tests/fixtures/ninja_beside_the_pool/report.json` is the freedesktop-sdk capture of run 52081362811, cut to what the verdict
reads: `components/ninja.bst` builds itself with `./ninja.bootstrap`, a name no wrapper and no counter knows.
"""

import copy
import json
import pathlib

import pytest

from bga.correlate import compute_jobserver_block, jobserver_undrawn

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
    assert sorted(told.values()) == ["drew"] * 12 + ["offered, not drawn"] * 10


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


def _no_cpu(report):
    report["binary_cost"][NINJA] = {"available": False}


def _no_ceiling(report):
    report["jobserver_pool"]["ceiling"] = None


def _brief(report):
    """Two seconds at four cores: less than the ticks may miss."""
    next(row for row in report["per_element_parallelism"] if row["element"] == NINJA)["element_span_s"] = 2.0
    report["binary_cost"][NINJA]["measured_cpu_us"] = 8_000_000


@pytest.mark.parametrize("lacks", [_uncounted, _no_ticks, _no_gap_told, _no_cpu, _no_ceiling, _brief])
def test_what_the_capture_cannot_rule_out_is_not_known(report, lacks):
    lacks(report)
    assert _verdicts(report)[NINJA] is None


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
