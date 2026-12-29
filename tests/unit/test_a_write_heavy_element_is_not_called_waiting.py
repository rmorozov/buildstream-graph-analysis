"""UX-2630: few cores busy beside a busy `buildbox-fuse` reads as work on files, and a builder slot is priced with it."""

import json
from types import SimpleNamespace

import pytest

from bga import correlate
from bga.findings import _plane2_findings

US = 1_000_000
#: UX-2440's R1: a write storm's own 1.78 s of CPU and its fuse's 1.70 s over 3.77 s.
STORM = {"cpu_us": 1_780_000, "wall_span_s": 3.77, "cpu_per_wall_second": 0.472, "coverage": 1.0}


def _report(fuse_us=None, own=STORM, jobs=4, findings=(), **parallelism):
    row = {"element": "e.bst", "requested_jobs": jobs, "resolved_jobs": 4, "findings": list(findings), **parallelism}
    cpu = {"per_element": {"e.bst": dict(own)}}
    if fuse_us is not None:
        cpu["sandbox_daemons"] = {"fuse_cpu_us": fuse_us, "per_element": {"e.bst": {"fuse_cpu_us": fuse_us}}}
    return {
        "by_element": {"e.bst": 1},
        "wall_span_s": own["wall_span_s"],
        "per_element_parallelism": [row],
        "cpu_time": cpu,
    }


def _analysis(*names):
    path = [
        {"element_uid": name, "duration_us": 60 * US, "share_of_path": 0.5, "realizable_saving_us": 30 * US}
        for name in names or ("e.bst",)
    ]
    return {"total_duration_us": 100 * US, "critical_path_detail": path, "elements": {}}


def _steps(report):
    return correlate.correlate(_analysis(), report)["elements"][0]["recommendations"]


def _busy(cores):
    return {**STORM, "cpu_per_wall_second": cores, "cpu_us": round(cores * 3.77 * US)}


def _fuse(cores):
    return round(cores * 3.77 * US)


def test_a_storm_names_its_file_view():
    (step,) = _steps(_report(1_700_000))
    assert step["id"] == "file-view-work"
    assert "0.47 cores busy" in step["text"] and "kept 0.45 more busy" in step["text"]
    assert "waiting" not in step["text"]


def test_a_pinned_storm_keeps_its_pin_as_a_fact():
    (step,) = _steps(_report(1_700_000, jobs=1, findings=["pinned_to_one_job"]))
    assert step["id"] == "file-view-work" and "also asked for -j1" in step["text"] and "notparallel" not in step["text"]


@pytest.mark.parametrize(
    ("own", "fuse", "named"),
    [
        (0.47, 0.45, True),
        (0.47, 0.26, False),  # over the floor, under half of what is left
        (0.10, 0.46, True),
        (0.10, 0.44, False),
        (0.90, 0.26, True),
        (0.90, 0.24, False),  # over half of what is left, under the floor
        (1.24, 0.30, True),
        (0.47, 0.00, False),
        (0.47, None, False),
    ],
)
def test_it_is_the_cause_only_where_it_is_large(own, fuse, named):
    report = _report(None if fuse is None else _fuse(fuse), own=_busy(own))
    correlated = [step["id"] for step in _steps(report)]
    analyzed = [f["id"] for f in _plane2_findings(SimpleNamespace(plane2_report=report)) if f["id"].startswith("jobs-")]
    assert correlated == ["file-view-work" if named else "underachieved-requested-jobs"]
    assert analyzed == ["jobs-on-files" if named else "jobs-serial" if own >= 0.8 else "jobs-waiting"]


def test_a_full_host_is_named_before_the_file_view():
    waited = {"runq_us": 9 * US, "runq_cpu_us": 1 * US, "runq_measured": 9, "runq_unmeasured": 0}
    report = _report(1_700_000, own={**STORM, **waited})
    assert [step["id"] for step in _steps(report)] == ["starved-for-a-core"]
    found = _plane2_findings(SimpleNamespace(plane2_report=report))
    assert [f["id"] for f in found if f["id"].startswith("jobs-")] == ["jobs-starved"]


def test_a_sampled_wait_for_a_core_is_named_before_the_file_view():
    """The sampler's reading of a full host, where no run-queue wait was read."""
    report = _report(1_700_000, starved_wall_s=3.0, starved_lost_s=1.0, uncontended_cores=0.9, element_span_s=3.77)
    assert [step["id"] for step in _steps(report)] == ["starved-cause-not-attributed"]
    found = _plane2_findings(SimpleNamespace(plane2_report=report))
    assert [f["id"] for f in found if f["id"].startswith("jobs-")] == ["jobs-waiting"]


def test_a_group_names_each_elements_two_figures():
    report = _report(1_700_000)
    for whole in (report["cpu_time"], report["cpu_time"]["sandbox_daemons"]):
        whole["per_element"]["f.bst"] = dict(whole["per_element"]["e.bst"])
    report["per_element_parallelism"].append({**report["per_element_parallelism"][0], "element": "f.bst"})
    text = correlate.format_correlation(correlate.correlate(_analysis("e.bst", "f.bst"), report))
    assert "(e.bst 0.47 + 0.45, f.bst 0.47 + 0.45)" in text and "waiting" not in text


def _recommended(fuse_us):
    capacity = correlate.summarize_plane2_capacity(_report(fuse_us, own=_busy(2.0)), 4)
    return correlate.compute_capacity_recommendation(capacity, {}, knee=None, builders=2)


def test_a_slot_that_draws_more_than_the_host_still_binds_at_one_builder():
    capacity = {"cores_busy": 3.5, "host_cpu_count": 4, "file_view_cores": 0.6}
    found = correlate.compute_capacity_recommendation(capacity, {}, knee=8, builders=1)
    assert (found["recommended_builders"], found["binding_constraint"]) == (1, "CPU")


def test_a_fuse_reading_that_is_no_number_is_no_reading():
    assert "file_view_cores" not in correlate.summarize_plane2_capacity(_report("12", own=_busy(2.0)), 4)


def test_a_builder_slot_is_priced_with_its_file_view():
    alone, priced = _recommended(None), _recommended(_fuse(1.5))
    assert (alone["recommended_builders"], priced["recommended_builders"]) == (4, 2)
    assert "1.75 cores per concurrent element, 0.75 of them buildbox-fuse" in priced["constraints"][0]["reason"]
    assert "drew 1.75 cores, its buildbox-fuse included" in priced["verdict"]
    assert priced["cores_busy"] == alone["cores_busy"] == pytest.approx(2.0)
    assert "fuse" not in json.dumps(alone)
