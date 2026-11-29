"""UX-1405: the builders replay at fewer builders takes Plane 2's starved time off each element, and says so.

fdsdk at builders 4 replayed builders 1 at 1.8 h against 1.04 h measured: it replayed contended durations
serially. Without starved fields the line says the replay assumes durations do not change with builders.
"""

import json
import subprocess
import sys

from bga.analyzer import BuildEfficiencyAnalyzer
from bga.cli import _STARVED_SWEEP_NOTE, _contention_note, _own_sweep, _starved_calibration
from bga.report import SWEEP_CAPACITY_MODEL_CAVEAT
from tests.fixtures.topologies import _build, _element, _span, write_run_dir
from tools.bst_native_build_tracer import compute_per_element_parallelism

S = 1_000_000
TWO_WIDE = (("a.bst", 0, 100), ("b.bst", 0, 100))
LOST_S = {"a.bst": 40.0, "b.bst": 30.0}


def _run(spans=TWO_WIDE, builders=4):
    """`(uid, start s, dur s[, kind, attempt])` spans on 4 cores at max-jobs 4."""
    uids = list(dict.fromkeys(span[0] for span in spans))
    elements = [dict(_element(uid, requested_target=True), max_jobs=4) for uid in uids]
    trace_spans = [
        _span(
            uid,
            start * S,
            dur * S,
            kind=rest[0] if rest else "BUILD",
            phase=rest[0] if rest else "BUILD",
            attempt=rest[1] if len(rest) > 1 else 0,
        )
        for uid, start, dur, *rest in spans
    ]
    wall = max((start + dur) * S for _, start, dur, *_ in spans)
    run_context, graph, trace = _build(elements, [], trace_spans, wall_end_us=wall, max_jobs=builders)
    return dict(run_context, host_cpu_count=4, native_max_jobs=4), graph, trace


def _row(uid, lost, unknown=None, sibling="all") -> dict:
    """`sibling`: the starved seconds beside a sibling build - all of `lost`, a number, or `None` (aggregates only)."""
    starved = {"uncontended_cores": 3.5, "starved_wall_s": 2 * lost, "starved_lost_s": lost, "starved_unknown": unknown}
    if sibling is not None:
        sibling_lost = lost if sibling == "all" else sibling
        starved |= {"starved_sibling_wall_s": 2 * sibling_lost, "starved_sibling_lost_s": sibling_lost}
        starved["starved_siblings"] = [{"element": "other.bst", "wall_s": 2 * sibling_lost}] if sibling_lost else []
    return {"element": uid, "requested_jobs": 4, "resolved_jobs": 4, **starved}


def _report(lost=LOST_S, starved=True, unknown=(), sibling=None) -> dict:
    sibling = sibling or {}
    rows = [
        _row(uid, s, "no CPU samples for this element" if uid in unknown else None, sibling.get(uid, "all"))
        for uid, s in lost.items()
    ]
    if not starved:
        rows = [{"element": row["element"], "requested_jobs": 4, "resolved_jobs": 4} for row in rows]
    return {"per_element_parallelism": rows}


def _bga(tmp_path, *args, report=None, name="run", run=None):
    run_dir = write_run_dir(tmp_path, run or _run(), name=name)
    extra = []
    if report is not None:
        path = tmp_path / f"{name}-native-report.json"
        path.write_text(json.dumps(report))
        extra = ["--plane2", str(path)]
    command = [sys.executable, "-m", "bga.cli", *args, str(run_dir), *extra]
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout


def _builders_line(out: str) -> str:
    return next(line for line in out.splitlines() if line.startswith("Builders"))


def _sweep(tmp_path, report, spans=TWO_WIDE, builders=4):
    analyzer = BuildEfficiencyAnalyzer()
    analyzer.load(write_run_dir(tmp_path, _run(spans, builders)))
    analyzer.normalize()
    calibration, contention = _starved_calibration(analyzer.replay_scheduler, report, builders)
    walls, _knee = _own_sweep(analyzer.replay_scheduler, None, builders, 4, calibration) or (None, None)
    return walls, calibration, contention


def test_the_replay_interpolates_durations_less_lost_from_1_up_to_the_measured_builders(tmp_path):
    walls, calibration, contention = _sweep(tmp_path, _report())
    # a: 100 - 40 (4 - c) / 3, b: 100 - 30 (4 - c) / 3, side by side from 2 builders up.
    assert walls[:4] == [130 * S, 80 * S, 90 * S, 100 * S], walls
    assert contention == {
        "known": True,
        "lost_us": 70 * S,
        "starved_us": 70 * S,
        "outside_us": 0,
        "unattributed_us": 0,
        "task_us": 200 * S,
        "builders": 4,
        "attributed": 2,
        "measured": 2,
        "elements": 2,
    }
    assert set(calibration) == {("a.bst", "BUILD", "BUILD", 0), ("b.bst", "BUILD", "BUILD", 0)}


def test_lost_is_capped_at_the_tasks_own_duration(tmp_path):
    walls, _calibration, contention = _sweep(tmp_path, _report({"a.bst": 150.0, "b.bst": 30.0}))
    assert walls[0] == 70 * S and contention["lost_us"] == 130 * S, (walls, contention)


def test_a_non_build_task_is_never_calibrated(tmp_path):
    spans = (("a.bst", 0, 10, "FETCH"), ("a.bst", 10, 100), ("b.bst", 0, 100))
    _walls, calibration, contention = _sweep(tmp_path, _report(), spans)
    assert set(calibration) == {("a.bst", "BUILD", "BUILD", 0), ("b.bst", "BUILD", "BUILD", 0)}, calibration
    assert contention["lost_us"] == 70 * S, contention


def test_a_retried_build_splits_its_lost_over_its_attempts_and_counts_it_once(tmp_path):
    walls, _calibration, contention = _sweep(
        tmp_path, _report({"a.bst": 40.0}), (("a.bst", 0, 100), ("a.bst", 100, 100, "BUILD", 1))
    )
    assert walls[0] == 160 * S, walls
    assert (contention["lost_us"], contention["task_us"]) == (40 * S, 200 * S), contention
    assert (
        "(20.0% of task time measured contended at 4: 40.0 s starved beside sibling builds, taken off each element"
        in _contention_note(contention)
    )


def test_each_attempt_keeps_its_own_points(tmp_path):
    spans = (("a.bst", 0, 100), ("a.bst", 100, 50, "BUILD", 1))
    walls, _calibration, _contention = _sweep(tmp_path, _report({"a.bst": 30.0}), spans)
    assert walls[0] == (100 - 20 + 50 - 10) * S, walls


def test_at_builders_1_there_is_nothing_to_interpolate(tmp_path):
    spans = (("a.bst", 0, 100), ("b.bst", 100, 100))
    _walls, calibration, contention = _sweep(tmp_path, _report(), spans, builders=1)
    assert calibration is None and contention["known"], (calibration, contention)


def test_the_line_names_the_contended_share_and_replays_builders_one_less_it(tmp_path):
    out = _bga(tmp_path, "analyze", report=_report())
    line = _builders_line(out)
    assert "against 2.2 min at 1 (35.0% of task time measured contended at 4: 70.0 s starved beside sibling " in line
    assert "builds, taken off each element below 4 builders)" in line, line
    assert "  Approaches sized for 4 cores (replay wall, durations less sibling-starved time below 4 builders):" in out


def test_with_one_element_unmeasured_the_line_names_the_count(tmp_path):
    line = _builders_line(_bga(tmp_path, "analyze", report=_report(unknown=("b.bst",))))
    assert (
        "against 2.7 min at 1 (1 of 2 elements measured contended at 4, 20.0% of task time: 40.0 s starved beside "
        "sibling builds, taken off 1 of 2 elements below 4 builders; the rest replay unchanged)"
    ) in line, line
    assert "each element" not in line, line


def test_at_builders_1_the_line_holds_durations_above_it(tmp_path):
    run = _run((("a.bst", 0, 100), ("b.bst", 100, 100)), builders=1)
    out = _bga(tmp_path, "analyze", report=_report(), run=run)
    line = _builders_line(out)
    assert "(35.0% of task time measured contended at 1: 70.0 s starved, durations held above 1 builder)" in line
    assert "  Approaches sized for 4 cores (replay wall, durations held fixed):" in out


def test_with_no_five_percent_step_the_walls_and_the_share_still_print(tmp_path):
    run = _run((("a.bst", 0, 100), ("b.bst", 0, 50)))
    out = _bga(tmp_path, "analyze", report=_report({"a.bst": 60.0, "b.bst": 30.0}), run=run)
    assert (
        "  No builders count proposed: no step gains 5% - this run's replay puts 4 at 1.7 min "
        "against 60.0 s at 1 (60.0% of task time measured contended at 4: 1.5 min starved beside sibling builds, "
        "taken off each element below 4 builders)"
    ) in out.splitlines(), out


def test_without_plane2_the_line_says_it_assumes_the_durations_hold(tmp_path):
    out = _bga(tmp_path, "analyze")
    line = _builders_line(out)
    assert "against 3.3 min at 1 (contention unmeasured: no Plane 2 report, so it assumes durations do not " in line
    assert "change with builders)" in line, line
    assert "  Approaches sized for 4 cores (replay wall, durations held fixed):" in out


def test_a_report_without_starved_fields_says_contention_is_unmeasured(tmp_path):
    line = _builders_line(_bga(tmp_path, "analyze", report=_report(starved=False)))
    assert "against 3.3 min at 1 (contention unmeasured: the Plane 2 report carries no starved time," in line, line


def test_bga_sweep_without_calibration_runs_uses_the_same_points(tmp_path):
    document = json.loads(_bga(tmp_path, "sweep", "--max-capacity", "4", "--format", "json", report=_report()))
    assert [entry["makespan_us"] for entry in document["sweeps"]] == [130 * S, 80 * S, 90 * S, 100 * S], document
    assert document["capacity_model_caveat"] == _STARVED_SWEEP_NOTE.format(builders=4)
    assert document["monotonicity_violations"] == [] and "contention_model" not in document["sweeps"][0]
    plain = json.loads(_bga(tmp_path, "sweep", "--format", "json", report=_report(starved=False), name="plain"))
    assert (
        plain["sweeps"][0]["makespan_us"] == 200 * S and plain["capacity_model_caveat"] == SWEEP_CAPACITY_MODEL_CAVEAT
    )


def test_bga_sweep_text_says_its_durations_less_starved_time_and_not_the_fixed_caveat(tmp_path):
    out = _bga(tmp_path, "sweep", "--max-capacity", "4", report=_report())
    assert f"Note: {_STARVED_SWEEP_NOTE.format(builders=4)}" in out.splitlines(), out
    assert "Below 4 builders each task starved beside a sibling build (Plane 2) replays its measured duration" in out
    assert SWEEP_CAPACITY_MODEL_CAVEAT not in out and "Calibrated" not in out, out
    assert "Monotonicity violations" not in out, out


def test_bga_sweep_of_another_resource_never_applies_starved_points(tmp_path):
    document = json.loads(_bga(tmp_path, "sweep", "--resource", "DOWNLOAD", "--format", "json", report=_report()))
    assert document["sweeps"][0]["makespan_us"] == 100 * S, document["sweeps"][0]
    assert document["capacity_model_caveat"] == SWEEP_CAPACITY_MODEL_CAVEAT


def test_review_354_outside_load_on_a_lone_build_is_never_subtracted(tmp_path):
    lone = (("a.bst", 0, 100),)
    report = _report({"a.bst": 30.0}, sibling={"a.bst": 0.0})
    _walls, calibration, contention = _sweep(tmp_path, report, lone)
    assert calibration is None and (contention["lost_us"], contention["outside_us"]) == (0, 30 * S), contention
    assert _contention_note(contention) == (
        " (30.0% of task time measured contended at 4: none of it beside sibling builds, so the replay holds "
        "durations as measured; 30.0 s lost to outside load, not recoverable by builders)"
    )
    run = _run(lone)
    document = json.loads(_bga(tmp_path, "sweep", "--format", "json", report=report, name="lone", run=run))
    assert document["sweeps"][0]["makespan_us"] == 100 * S, document["sweeps"]
    assert document["capacity_model_caveat"] == SWEEP_CAPACITY_MODEL_CAVEAT


def test_only_the_sibling_part_is_taken_off_and_the_rest_is_named(tmp_path):
    report = _report(sibling={"a.bst": 30.0, "b.bst": None})
    walls, _calibration, _contention = _sweep(tmp_path, report)
    assert walls[0] == (100 - 30 + 100) * S, walls
    line = _builders_line(_bga(tmp_path, "analyze", report=report, name="mixed"))
    assert (
        "against 2.8 min at 1 (35.0% of task time measured contended at 4: 30.0 s starved beside sibling builds, "
        "taken off 1 of 2 elements below 4 builders; 10.0 s lost to outside load, not recoverable by builders; "
        "30.0 s with no cause attributed, replayed unchanged)"
    ) in line, line


def test_a_report_with_only_aggregates_replays_unchanged_and_says_the_cause_is_not_attributed(tmp_path):
    out = _bga(tmp_path, "analyze", report=_report(sibling={"a.bst": None, "b.bst": None}))
    assert (
        "against 3.3 min at 1 (contention measured, cause not attributed: 35.0% of task time at 4, 70.0 s starved; "
        "the replay holds durations as measured)"
    ) in _builders_line(out), out
    assert "  Approaches sized for 4 cores (replay wall, durations held fixed):" in out


def _produced(beside, uid="a.bst"):
    """The tracer's own row for `uid`: 0-100 s, free to 40 s, starved 40-90 s at 1.75 of 3.5 cores, free after."""
    records = [
        {"open": False, "element": element, "start_ts": lo, "end_ts": hi, "cmd": "make -j4", "pid": i, "ppid": 0}
        for i, (element, lo, hi) in enumerate([(uid, 0.0, 100.0), *beside])
    ]
    stretches = [(40.0, 3.5, 1.5), (50.0, 1.75, 0.0), (10.0, 3.5, 1.5)]
    windows, at = [], 0.0
    for seconds, cores, idle in stretches:
        windows.append((at, at + seconds, cores, idle))
        at += seconds
    rows = compute_per_element_parallelism(records, {uid: windows})
    return {"per_element_parallelism": [next(row for row in rows if row["element"] == uid)]}


def test_review_354_a_gap_between_two_builds_of_a_sibling_is_not_what_starved_the_other(tmp_path):
    # A 0-100 s starved 40-90 s; B builds 0-10 s and 90-100 s and is absent for all 50 s of it.
    disjoint = (("b.bst", 0.0, 10.0), ("b.bst", 90.0, 100.0))
    spans = (("a.bst", 0, 100), ("b.bst", 0, 10), ("b.bst", 90, 10, "BUILD", 1))
    report = _produced(disjoint)
    (row,) = report["per_element_parallelism"]
    assert row["starved_wall_s"] == 50.0 and row["starved_lost_s"] == 25.0, row
    assert row["starved_sibling_wall_s"] == 0.0 and row["starved_siblings"] == [], row
    walls, calibration, contention = _sweep(tmp_path, report, spans)
    assert calibration is None and (contention["lost_us"], contention["outside_us"]) == (0, 25 * S), contention
    assert walls[0] == (100 + 10 + 10) * S, walls
    # B alive through the gap is the sibling it was named as: A's 50 starved seconds, 25 lost, A at 75 s at one builder.
    report = _produced((("b.bst", 0.0, 100.0),))
    assert report["per_element_parallelism"][0]["starved_siblings"] == [{"element": "b.bst", "wall_s": 50.0}]
    walls, calibration, contention = _sweep(tmp_path, report, (("a.bst", 0, 100), ("b.bst", 0, 100)))
    assert contention["lost_us"] == 25 * S and walls[0] == (75 + 100) * S, (walls, contention)


def test_a_sibling_building_with_no_recorded_process_leaves_the_replay_unchanged_and_the_cause_unattributed(tmp_path):
    records = [
        {"open": False, "element": "a.bst", "start_ts": 0.0, "end_ts": 100.0, "cmd": "make -j4", "pid": 1, "ppid": 0}
    ]
    windows = [(0.0, 40.0, 3.5, 1.5), (40.0, 90.0, 1.75, 0.0), (90.0, 100.0, 3.5, 1.5)]
    rows = compute_per_element_parallelism(records, {"a.bst": windows, "b.bst": [(30.0, 60.0, 1.0, 0.5)]})
    report = {"per_element_parallelism": rows}
    assert rows[0]["starved_sibling_wall_s"] is None and rows[0]["starved_lost_s"] == 25.0, rows
    walls, calibration, contention = _sweep(tmp_path, report, (("a.bst", 0, 100), ("b.bst", 30, 30)))
    assert calibration is None and walls[0] == 130 * S, (walls, calibration)
    assert (contention["lost_us"], contention["unattributed_us"]) == (0, 25 * S), contention
