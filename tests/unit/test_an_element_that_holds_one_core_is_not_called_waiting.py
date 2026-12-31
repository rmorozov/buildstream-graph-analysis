"""UX-4161: an element that keeps about one core busy computes serially; "waiting" is for one that uses less."""

import json
from types import SimpleNamespace

import pytest

from bga import correlate
from bga.findings import _plane2_findings

US = 1_000_000
WALL = 10 * US
#: `(binary, processes, share of the CPU)`, most first.
ONE_LOOP = [("sh", 1, 1.0)]
#: A serial step, then a wide make: the mean is one core, and no one process holds it.
WIDE_BEHIND = [("cc1plus", 40, 0.6), ("autoreconf", 1, 0.4)]
NO_MAJORITY = [("cc1plus", 9, 0.4), ("sh", 9, 0.35), ("ld", 1, 0.25)]


def _report(*elements, jobs=4, pinned=False, **row):
    """A Plane 2 report of `(uid, cores_busy, binaries)`, ten seconds of wall each."""
    findings = ["pinned_to_one_job"] if pinned else []
    return {
        "per_element_parallelism": [
            {"element": uid, "requested_jobs": jobs, "resolved_jobs": 4, "findings": findings, **row}
            for uid, _cores, _binaries in elements
        ],
        "cpu_time": {
            "per_element": {
                uid: {"cpu_per_wall_second": cores, "wall_span_s": 10.0, "cpu_us": round(cores * WALL), "coverage": 1.0}
                for uid, cores, _binaries in elements
            }
        },
        "binary_cost": {
            uid: {
                "available": True,
                "by_cpu": [
                    {"binary": name, "count": n, "cpu_us": round(share * cores * WALL), "wall_s": 9.0, "cpu_share": share}
                    for name, n, share in binaries
                ],
            }
            for uid, cores, binaries in elements
        },
    }  # fmt: skip


def _joined(report):
    names = [row["element"] for row in report["per_element_parallelism"]]
    path = [
        {"element_uid": uid, "duration_us": WALL, "share_of_path": 0.4, "realizable_saving_us": 5 * US} for uid in names
    ]
    return correlate.correlate(
        {"total_duration_us": 25 * US, "critical_path_detail": path, "elements": {uid: {} for uid in names}}, report
    )


def _parallelism_step(report):
    (row,) = _joined(report)["actionable"]
    return next(s for s in row["recommendations"] if s["id"] in correlate._FEW_CORES_IDS)


@pytest.mark.parametrize("cores", [0.8, 1.0, 1.13, 1.24])
@pytest.mark.parametrize(
    ("binaries", "held"),
    [
        (ONE_LOOP, "100.0% of its CPU in `sh`"),
        (WIDE_BEHIND, "60.0% of its CPU in `cc1plus`"),
        (NO_MAJORITY, None),
    ],
    ids=["one loop", "wide behind serial", "no majority"],
)
@pytest.mark.parametrize(
    ("asked", "step_id"),
    [
        ({"jobs": 4}, "underachieved-requested-jobs"),
        ({"jobs": 1, "pinned": True}, "pinned-to-one-job"),
        ({"jobs": None}, "computing-serially"),
    ],
    ids=["-j4", "-j1", "none"],
)
def test_one_core_busy_is_serial_and_names_who_held_it(asked, step_id, binaries, held, cores):
    step = _parallelism_step(_report(("e.bst", cores, binaries), **asked))
    assert step["id"] == step_id
    assert "it computes serially, about one core on average" in step["text"] and "waiting" not in step["text"], step
    assert (held in step["text"]) if held else ("of its CPU in" not in step["text"]), step


@pytest.mark.parametrize("cores", [0.05, 0.5, 0.79])
def test_less_than_a_core_is_waiting(cores):
    step = _parallelism_step(_report(("e.bst", cores, ONE_LOOP)))
    assert "it is waiting, not computing" in step["text"] and "serially" not in step["text"], step
    step = _parallelism_step(_report(("e.bst", cores, ONE_LOOP), jobs=None))
    assert step["id"] == "waiting-not-computing"


def _found(report):
    found = _plane2_findings(SimpleNamespace(plane2_report=report))
    return {f["id"]: f for f in found if f["id"].startswith("jobs-")}


def test_analyze_counts_the_two_apart():
    report = _report(("loop.bst", 1.13, ONE_LOOP), ("wide.bst", 0.9, WIDE_BEHIND), ("sleep.bst", 0.1, ONE_LOOP))
    found = _found(report)
    assert {name: f["evidence"]["element_count"] for name, f in found.items()} == {"jobs-serial": 2, "jobs-waiting": 1}
    serial = found["jobs-serial"]
    assert serial["title"].endswith("cores busy: computing serially, not waiting"), serial["title"]
    assert "sh first: it took the most of their CPU" in serial["step"]["text"], serial["step"]
    assert "2 of them: the wait for a free core was not measured" in serial["detail"][0]


def test_an_element_that_lacked_cores_by_the_samples_is_not_called_serial():
    lacked = {"starved_wall_s": 8.0, "starved_lost_s": 4.0, "uncontended_cores": 3.0, "element_span_s": 10.0}
    assert list(_found(_report(("e.bst", 1.0, ONE_LOOP), **lacked))) == ["jobs-waiting"]


def test_a_step_without_the_binaries_names_none():
    report = _report(("e.bst", 1.0, ONE_LOOP))
    del report["binary_cost"]
    assert _found(report)["jobs-serial"]["step"]["text"].startswith("Find what these elements run one at a time before")


@pytest.mark.parametrize(
    ("cores", "said"),
    [
        ((1.0, 1.1), "computing serially, about one core each on average"),
        ((0.1, 0.2), "waiting, not computing;"),
        ((0.1, 1.1), "waiting, not computing: a.bst; the others compute serially"),
    ],
    ids=["serial", "waiting", "both"],
)
def test_a_group_says_which_of_its_elements_wait(cores, said):
    text = correlate.format_correlation(
        _joined(_report(*((uid, c, NO_MAJORITY) for uid, c in zip(("a.bst", "b.bst"), cores))))
    )
    assert said in text, text


def test_the_published_report_carries_the_rule():
    from bga.provenance import _CLAIMS

    assert "_ONE_CORE_BUSY" in json.dumps(_CLAIMS["jobs-serial"], default=str)


#: bison in UX-4460's build of 389 elements: its span, what its processes said, and what they stood ready to run with no core free.
BISON = {"cpu_us": 188 * US, "cpu_per_wall_second": 188 / 367, "wall_span_s": 367.0, "coverage": 1.0}
QUEUE = {"runq_us": 133 * US, "runq_cpu_us": 188 * US, "runq_measured": 900, "runq_unmeasured": 10}


def _queued(jobs=4, **row):
    report = _report(("e.bst", 0.5, NO_MAJORITY), jobs=jobs)
    report["cpu_time"]["per_element"]["e.bst"] = {**BISON, **QUEUE, "kernel_cpu_us": 263 * US, **row}
    return report


def _both(report):
    """Whether each report calls it serial; one that says neither raises."""
    step = _parallelism_step(report)
    return "waiting, not computing" not in step["text"], {"jobs-serial": True, "jobs-waiting": False}[
        next(iter(_found(report)))
    ]


@pytest.mark.parametrize(
    ("row", "serial"),
    [
        ({}, True),
        ({"runq_us": 0}, False),
        ({"runq_us": 80 * US}, True),
        ({"runq_us": 80 * US, "kernel_cpu_us": None}, False),
        ({"kernel_cpu_us": 300 * US, "runq_us": None, "runq_measured": 0}, True),
        ({"runq_us": None, "runq_measured": 0, "runq_unmeasured": 910}, False),
        ({"runq_measured": 10, "runq_unmeasured": 900}, False),
        ({"cpu_us": 19 * US, "cpu_per_wall_second": 0.05, "kernel_cpu_us": 20 * US}, False),
    ],
    ids=[
        "as bison",
        "nothing queued",
        "a shorter queue",
        "that with no kernel's count",
        "by the kernel's count alone",
        "a capture without the queue",
        "a queue mostly unmeasured",
        "a sleeper on the same host",
    ],
)
def test_one_that_ran_or_queued_for_a_core_all_along_is_not_called_waiting(row, serial):
    assert _both(_queued(**row)) == (serial, serial)


def test_both_reports_say_that_it_queued():
    step, found = _parallelism_step(_queued()), _found(_queued())["jobs-serial"]
    assert (
        "it computes serially, with one process on average running or in the" in step["text"]
        and "of wait for a free core" in step["text"]
    )
    assert "1 of them kept under 0.8 cores busy, for they waited for a free core too" in "".join(found["detail"])
    assert "for they waited" not in "".join(_found(_report(("e.bst", 1.0, ONE_LOOP)))["jobs-serial"]["detail"])


def test_a_queue_is_no_work():
    """The cores busy that the advice on builders reads hold what ran alone."""
    (row,) = [r for r in _joined(_queued())["elements"] if r["element"] == "e.bst"]
    assert (row["cores_busy"], row["cpu_us"]) == (pytest.approx(263 / 367), 263 * US)


@pytest.mark.parametrize(("contended", "serial"), [(342.0, True), (180.0, True), (179.0, False), (0.0, False)])
def test_a_short_crowd_before_a_long_sleep_is_waiting(contended, serial):
    """Three that queue at once for 4 s and a sleep of 10 s add up as one that queued all along: the host's samples tell."""
    report = _queued()
    report["per_element_parallelism"][0].update(cpu_sampled_s=360.0, cpu_contended_s=contended)
    assert _both(report) == (serial, serial)


def test_a_group_reads_the_queue_too():
    report = _report(("a.bst", 0.1, NO_MAJORITY), ("b.bst", 0.5, NO_MAJORITY))
    report["cpu_time"]["per_element"]["b.bst"] = {**BISON, **QUEUE, "kernel_cpu_us": 263 * US}
    text = correlate.format_correlation(_joined(report))
    assert "waiting, not computing: a.bst; the others compute serially" in text, text
    report["cpu_time"]["per_element"]["a.bst"] = report["cpu_time"]["per_element"]["b.bst"]
    text = correlate.format_correlation(_joined(report))
    assert "about one core each on average, with the wait of 2 for a free core counted in" in text, text
