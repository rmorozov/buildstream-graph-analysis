"""UX-3418: what removing `notparallel` is worth to the build stops at the build's time above its CPU floor."""

from types import SimpleNamespace

from bga import findings
from bga.correlate import correlate

S = 1_000_000


def _pinned(cpu_s, cores=4, total_s=20, worth_s=10):
    """The pinned step's text: `engine.bst` worth `worth_s` of a `total_s` build that burned `cpu_s` CPU seconds."""
    analysis = {
        "critical_path_detail": [
            {"element_uid": "engine.bst", "duration_us": worth_s * S, "realizable_saving_us": worth_s * S}
        ],
        "total_duration_us": total_s * S,
    }
    native = {
        "by_element": {"engine.bst": 1},
        "wall_span_s": total_s,
        "per_element_parallelism": [
            {"element": "engine.bst", "requested_jobs": 1, "resolved_jobs": 1, "findings": ["pinned_to_one_job"]}
        ],
        "cpu_time": {
            "total_cpu_us": cpu_s * S,
            "per_element": {
                "engine.bst": {"cpu_us": 8 * S, "cpu_per_wall_second": 0.8, "coverage": 1.0},
                "rest.bst": {"cpu_us": (cpu_s - 8) * S},
            },
        },
    }
    context = SimpleNamespace(host_cpu_count=cores, max_jobs=4)
    joined = correlate(analysis, native, run_context=context)
    (step,) = [r for row in joined["elements"] for r in row["recommendations"] if r["id"] == "pinned-to-one-job"]
    return step


def test_on_a_full_host_the_figure_is_the_time_above_the_floor_and_names_the_busy_cores():
    step = _pinned(cpu_s=64)  # LB_cpu 16 s of 20 s, 3.20 of 4 cores busy
    assert "fixing it is worth at most 4.0 s (20.0% of the build)" in step["text"]
    assert "fixing it is worth 10.0 s" not in step["text"]
    for text in (step["text"], step["note"]):  # the element's card carries the note
        assert "No wider build saves more than 4.0 s: the build took 20.0 s" in text
        assert "its measured CPU alone holds 4 cores for 16.0 s" in text
        assert "engine.bst taking no time would save 10.0 s" in text
        assert "3.20 of 4 busy over this run, so a wider build shares them" in text


def test_a_capped_step_on_a_host_with_cores_to_spare_names_none_busy():
    text = _pinned(cpu_s=48)["text"]  # LB_cpu 12 s, 2.40 of 4 cores busy
    assert "worth at most 8.0 s (40.0% of the build)" in text
    assert "already use the cores" not in text


def test_on_an_idle_host_the_step_is_what_it_was():
    text = _pinned(cpu_s=16)["text"]
    assert "fixing it is worth 10.0 s (50.0% of the build)" in text
    assert text.endswith("at least 2.0 s (8.0 s of measured CPU over the host's 4 cores)")
    assert "at most" not in text and "already use the cores" not in text


def test_with_no_core_count_there_is_no_floor_and_no_cap():
    text = _pinned(cpu_s=64, cores=None)["text"]
    assert "fixing it is worth 10.0 s (50.0% of the build)" in text
    assert text.endswith("That worth is an upper bound, engine.bst taking no time")


def test_a_floor_above_the_build_caps_nothing():
    assert "fixing it is worth 10.0 s (50.0% of the build)" in _pinned(cpu_s=100)["text"]


def _capacity(lb_cpu_us, worth_s=7, total_s=17):
    result = SimpleNamespace(
        capacity_recommendation={"pinned_elements": ["engine.bst"]},
        slot_savings={"pinned": {"saving_us": worth_s * S}},
        total_duration_us=total_s * S,
        floors={} if lb_cpu_us is None else {"lb_cpu_us": lb_cpu_us},
    )
    return [fix["replayed_delta_us"] for fix in findings._capacity_fixes(result) if "notparallel" in fix["step"]]


def test_the_capacity_bound_runs_pin_fix_is_held_at_the_same_floor():
    assert _capacity(12 * S) == [5 * S]
    assert _capacity(None) == [7 * S], "no Plane 2, no floor"
    assert _capacity(1 * S) == [7 * S]
    assert _capacity(17 * S) == [], "a build at its floor has no saving to offer"


def _hint(saturated):
    plane2 = {"cores_busy": 3.4, "host_cpu_count": 4, "saturated": saturated, "pinned_elements": ["engine.bst"]}
    return findings._plane2_capacity_hint(SimpleNamespace(plane2_capacity=plane2), "resource_wait_us")


def test_the_report_calls_the_pin_free_capacity_only_beside_free_cores():
    assert "cannot contend" not in _hint(True) and "a wider build shares them" in _hint(True)
    assert "cannot contend with itself" in _hint(False)
