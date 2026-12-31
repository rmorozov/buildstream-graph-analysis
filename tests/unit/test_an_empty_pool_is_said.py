"""UX-4521, UX-4522: an element that waited for a slot and got none is told from one that never asked, and the report says when
the pool had none to give.

`tests/fixtures/pool_with_no_slot/report.json` is round 360's build of 383 elements with 4 builders on 4 cores, cut to twelve.
"""

import json
import pathlib

import pytest

from bga.correlate import compute_jobserver_block
from bga.report.text import _format_jobserver_table

FIXTURE = pathlib.Path(__file__).parents[1] / "fixtures" / "pool_with_no_slot" / "report.json"


def _read(**changed):
    report = {**json.loads(FIXTURE.read_text()), **changed}
    block = compute_jobserver_block(report, [row["element"] for row in report["per_element_parallelism"]])
    return block, "\n".join(_format_jobserver_table(block))


def test_a_wait_with_no_slot_is_not_an_offer():
    rows = _read()[0]["per_element"]
    assert rows["components/libvpx.bst"]["wait_us"] == 992_583_414
    assert rows["components/libvpx.bst"]["verdict"] == "waited, got none"
    offered = [row for row in rows.values() if row["verdict"] == "offered, not drawn"]
    assert len(offered) == 3 and not any(row["wait_us"] for row in offered)
    assert rows["components/git.bst"]["verdict"] == "drew", "it waited too, and held one"
    slots = json.loads(FIXTURE.read_text())["jobserver_slots"]
    slots["by_element"]["components/libvpx.bst"]["wait_us"] = 0
    asked = _read(jobserver_slots=slots)[0]["per_element"]["components/libvpx.bst"]
    assert (asked["slots_peak"], asked["verdict"]) == (0, "offered, not drawn"), "a make that never had a job more"


@pytest.mark.parametrize(
    "bound, told",
    [
        ("cores", "with none: the builders are no fewer than the CPUs, and each one's own job takes one."),
        ("max_jobs", "with none: the project's own max-jobs is 1."),
        ("cgroup", "with none: the build's memory limit leaves room for one job an element."),
        ("typed", "with none, as --jobserver-seed asked."),
        (None, "with none."),
    ],
)
def test_the_reason_is_the_one_the_capture_recorded(bound, told):
    assert f"84% of the build. It opened {told}\n" in _read(jobserver_seed_bound=bound)[1]


def test_the_empty_pool_is_said():
    block, text = _read()
    assert block["pool_empty_share"] == pytest.approx(0.84, abs=0.001) and block["pool_opened_with"] == 0
    assert "had no slot, free or lent, for 84% of the build. It opened with none: the builders" in text
    assert "opened with none" not in _read(jobserver_seed=2)[1]


@pytest.mark.parametrize(
    "series, share",
    [
        ([], None),
        ([[5, 0]], None),
        ([[0, 0], [100, 0]], 1.0),
        ([[0, 3], [100, 3]], 0.0),
        ([[0, 0], [49, 1], [100, 1]], 0.49),
        ([[0, 1], [60, 0], [100, 2]], 0.4),
    ],
)
def test_the_share_is_of_time_and_a_pool_that_lent_for_half_of_it_has_no_line(series, share):
    block, text = _read(jobserver_pool_series=series)
    assert block["pool_empty_share"] == share
    assert ("had no slot, free or lent" in text) is bool(share and share >= 0.5)
