"""UX-2570: few cores busy beside a longer wait for a core reads as a full host; beside none it reads as waiting."""

import json
from types import SimpleNamespace

import pytest

from bga import correlate
from bga.findings import _plane2_findings

US = 1_000_000


def _report(**runq):
    return {
        "per_element_parallelism": [{"element": "e.bst", "requested_jobs": 4, "resolved_jobs": 4}],
        "cpu_time": {
            "per_element": {"e.bst": {"cpu_per_wall_second": 0.9, "wall_span_s": 60.0, "coverage": 1.0, **runq}}
        },
    }


STARVED = {"runq_us": 190 * US, "runq_cpu_us": 54 * US, "runq_measured": 194, "runq_unmeasured": 0}
IDLE = {**STARVED, "runq_us": 1 * US}
#: A capture whose hook predates the wait, and one that measured few of its processes.
OLD = {}
PARTIAL = {**STARVED, "runq_measured": 2, "runq_unmeasured": 100}


NO_SERIAL = {"known": True, "share": 0.0, "wall_us": 0}


def _analysis():
    return {
        "total_duration_us": 100 * US,
        "critical_path_detail": [
            {"element_uid": "e.bst", "duration_us": 60 * US, "share_of_path": 0.6, "realizable_saving_us": 30 * US}
        ],
        "elements": {"e.bst": {}},
    }


@pytest.mark.parametrize(
    ("runq", "finding", "verdict"),
    [
        (STARVED, "jobs-starved", "waiting for a free core, not idle"),
        (IDLE, "jobs-waiting", "waiting, not computing"),
        (OLD, "jobs-waiting", "waiting, not computing"),
        (PARTIAL, "jobs-waiting", "waiting, not computing"),
    ],
    ids=["starved", "idle", "old", "partial"],
)
def test_analyze_tells_the_two_apart(runq, finding, verdict):
    found = _plane2_findings(SimpleNamespace(plane2_report=_report(**runq)))
    assert [f["id"] for f in found if f["id"].startswith("jobs-")] == [finding]
    text = json.dumps(found, ensure_ascii=False)
    assert verdict in text
    assert ("not at these recipes" in text) is (finding == "jobs-starved")
    assert ("was not measured" in text) is (runq in (OLD, PARTIAL))


def _join(runq, **fields):
    row = correlate._plane2_view(_report(**runq))["e.bst"]
    known = {k: v for k, v in row.items() if k in correlate.ElementJoin.__dataclass_fields__}
    return correlate.ElementJoin(
        element="e.bst", on_critical_path=True, critical_path_share=0.6, potential_saving_us=30 * US, saving_share=0.3,
        **{**known, **fields},
    )  # fmt: skip


@pytest.mark.parametrize(
    ("runq", "starved"), [(STARVED, True), (IDLE, False), (OLD, False), (PARTIAL, False)], ids=["starved", "idle", "old", "partial"]
)  # fmt: skip
def test_correlate_tells_the_two_apart(runq, starved):
    text = " ".join(str(step) for step in correlate._recommend(_join(runq)))
    assert ("for a free core" in text) is starved, text
    assert ("look at how it is built" in text or "not achieving the parallelism" in text) is not starved, text


@pytest.mark.parametrize("granted", [2, 8])
@pytest.mark.parametrize(
    ("runq", "starved"), [(STARVED, True), (IDLE, False), (OLD, False)], ids=["starved", "idle", "old"]
)
def test_a_wide_element_that_waited_is_not_called_compute_bound(runq, starved, granted):
    text = " ".join(
        map(str, correlate._recommend(_join(runq, cores_busy=2.0, resolved_jobs=granted, serial_stretch=NO_SERIAL)))
    )
    assert ("for a free core" in text) is starved, text
    assert ("already compute-bound" in text) is (not starved and granted == 2), text


UNKNOWN = {"known": False, "reason": "too little free-core time"}
UNDER = {"known": True, "span_us": 100 * US, "wall_us": 0, "lost_us": 0}
OVER = {"known": True, "span_us": 100 * US, "wall_us": 90 * US, "lost_us": 40 * US}
BESIDE = {"span_us": 100 * US, "overlap_us": 90 * US, "elements": [{"element": "s.bst"}]}


@pytest.mark.parametrize("siblings", [None, BESIDE], ids=["alone", "beside"])
@pytest.mark.parametrize(
    ("sampled", "reading"),
    [(UNKNOWN, "starved-for-a-core"), (UNDER, "starved-for-a-core"), (OVER, "starved-cause-not-attributed")],
    ids=["unknown", "under-the-line", "over-the-line"],
)
def test_a_sampling_gap_does_not_hide_the_measured_wait(sampled, reading, siblings):
    joined = _join(
        STARVED, cores_busy=2.0, resolved_jobs=2, serial_stretch=NO_SERIAL, starved=sampled, siblings=siblings
    )
    assert [step[1] for step in correlate._compute_bound_step(joined, "", True)] == [reading]


def test_the_row_carries_the_wait_and_says_when_it_was_not_measured():
    assert _join(STARVED).runq_us == 190 * US and _join(STARVED).runq_measured == 194
    assert _join(OLD).runq_us is None
    assert correlate.core_starved({"runq_us": 0, "runq_cpu_us": 0, "runq_measured": 3}) is False
