"""UX-1405: an element with no known starved time replays at 1 builder less its processes' wait for a core."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from bga.analyzer import BuildEfficiencyAnalyzer
from bga.cli import _contention_note, _durations_held, _own_sweep, _starved_calibration
from bga.ingest.models import NormalizedTask, TaskKey, TaskKind
from bga.replay.core_wait import outside_cores, waited_us
from tests.fixtures.topologies import _build, _element, _span, write_run_dir

S = 1_000_000


def _run_and_report(tmp_path, spans, waits, builders=4, starved=()):
    """`waits`: `{uid: (cpu s, wait s, CPU s of the processes read)}` on 4 cores."""
    elements = [dict(_element(uid, requested_target=True), max_jobs=4) for uid in dict.fromkeys(s[0] for s in spans)]
    trace = [_span(uid, at * S, dur * S, attempt=rest[0] if rest else 0) for uid, at, dur, *rest in spans]
    context, graph, trace = _build(
        elements, [], trace, wall_end_us=max(at + dur for _, at, dur, *_ in spans) * S, max_jobs=builders
    )
    run_dir = write_run_dir(tmp_path, (dict(context, host_cpu_count=4, native_max_jobs=4), graph, trace))
    rows = {
        uid: {"cpu_us": cpu * S, "runq_us": None if wait is None else wait * S, "runq_cpu_us": read * S}
        for uid, (cpu, wait, read) in waits.items()
    }
    cpu = {"per_element": rows, "total_cpu_us": sum(row["cpu_us"] for row in rows.values())}
    return run_dir, {"cpu_time": cpu, "per_element_parallelism": list(starved)}


def _sweep(tmp_path, spans, waits, builders=4, starved=(), outside=0.0):
    run_dir, report = _run_and_report(tmp_path, spans, waits, builders, starved)
    analyzer = BuildEfficiencyAnalyzer()
    analyzer.load(run_dir)
    analyzer.normalize()
    calibration, contention = _starved_calibration(analyzer.replay_scheduler, report, builders, (4, outside))
    walls, _knee = _own_sweep(analyzer.replay_scheduler, None, builders, 4, calibration) or (None, None)
    return walls, contention


PAIR = (("a.bst", 0, 100), ("b.bst", 0, 100))


def test_each_element_replays_as_if_no_process_had_waited(tmp_path):
    # a waited as long as it ran: 100 s is 50 s alone. b waited a quarter of that: 80 s.
    walls, contention = _sweep(tmp_path, PAIR, {"a.bst": (100, 100, 100), "b.bst": (100, 25, 100)})
    assert (walls[0], walls[3]) == (130 * S, 100 * S), walls
    assert _contention_note(contention) == (
        " (35.0% of task time, 70.0 s, went to waiting for a core at 4, taken off each element below 4 builders)"
    )
    assert _durations_held({"sweep_contention": contention}) == "durations less the wait for a core below 4 builders"


def test_never_under_the_elements_cpu_over_the_cores(tmp_path):
    # a's own processes crowd the cores: 360 s of CPU on 4 cores is 90 s, whatever they waited.
    walls, _ = _sweep(tmp_path, PAIR, {"a.bst": (360, 720, 360), "b.bst": (100, 0, 100)})
    assert walls[0] == 190 * S, walls


def test_the_time_it_built_alone_stays(tmp_path):
    # b is beside a for 20 of a's 100 s, so a loses 20 s at most.
    spans = (("a.bst", 0, 100), ("b.bst", 80, 20))
    walls, _ = _sweep(tmp_path, spans, {"a.bst": (100, 100, 100), "b.bst": (20, 0, 20)})
    assert walls[0] == 100 * S, walls


def test_a_lone_build_is_never_shortened(tmp_path):
    _walls, contention = _sweep(tmp_path, (("a.bst", 0, 100),), {"a.bst": (100, 100, 100)})
    assert "waited" not in contention, contention


def test_a_wait_read_for_a_sliver_of_the_cpu_takes_the_runs_ratio(tmp_path):
    # b's wait is read for 2 of its 100 s of CPU and says none; the run read 100 s of wait beside 102 s of CPU.
    walls, _ = _sweep(tmp_path, PAIR, {"a.bst": (100, 100, 100), "b.bst": (100, 0, 2)})
    assert abs(walls[0] - (50 + 100 / (1 + 100 / 102)) * S) < S / 10, walls


def test_a_shells_forks_hide_no_wait_that_was_read(tmp_path):
    """UX-4463: a fork's CPU is in `cpu_us` and its wait in none, so it is no process whose wait went unread."""
    tasks = [_task(uid, 0, 100 * S, 0) for uid in ("a.bst", "b.bst")]
    _run_dir, report = _run_and_report(tmp_path, PAIR, {"a.bst": (100, 80, 40), "b.bst": (100, 10, 100)})
    unread = waited_us(tasks, report, 4)
    report["cpu_time"]["per_element"]["a.bst"]["forks_cpu_us"] = 60 * S
    assert waited_us(tasks, report, 4)[tasks[0].task_key] > unread[tasks[0].task_key]


def test_an_element_of_forks_alone_takes_the_runs_ratio(tmp_path):
    """UX-4463: its shell's END is lost and another process read 0 s of CPU, so its own ratio would divide by 0."""
    tasks = [_task(uid, 0, 100 * S, 0) for uid in ("a.bst", "b.bst")]
    _run_dir, report = _run_and_report(tmp_path, PAIR, {"a.bst": (100, 0, 0), "b.bst": (100, 100, 100)})
    report["cpu_time"]["per_element"]["a.bst"]["forks_cpu_us"] = 100 * S
    lost = waited_us(tasks, report, 4)
    assert lost[tasks[0].task_key] == lost[tasks[1].task_key]


def test_an_element_with_known_starved_time_keeps_that_reading(tmp_path):
    row = {"element": "a.bst", "starved_lost_s": 10.0, "starved_unknown": None, "starved_sibling_lost_s": 10.0}
    walls, contention = _sweep(tmp_path, PAIR, {"a.bst": (100, 100, 100), "b.bst": (100, 100, 100)}, starved=[row])
    assert walls[0] == (90 + 50) * S, walls
    note = _contention_note(contention)
    assert "10.0 s starved beside sibling builds, taken off 1 of 2 elements below 4 builders" in note, note
    assert "25.0% of task time, 50.0 s, went to waiting for a core at 4, taken off 1 of 2 elements" in note, note
    assert "the rest replay unchanged" not in note, note


def test_a_retried_build_splits_its_cpu_over_its_attempts(tmp_path):
    spans = (("a.bst", 0, 100), ("a.bst", 100, 100, 1), ("b.bst", 0, 200))
    walls, _ = _sweep(tmp_path, spans, {"a.bst": (640, 2000, 640), "b.bst": (100, 0, 100)})
    assert walls[0] == (80 + 80 + 200) * S, walls


def test_at_1_builder_or_with_no_wait_read_nothing_is_taken_off(tmp_path):
    # A context that names no builders reads as 1, whatever the spans say.
    _walls, contention = _sweep(tmp_path, PAIR, {"a.bst": (100, 100, 100)}, builders=1)
    assert "waited" not in contention, contention
    walls, contention = _sweep(tmp_path, PAIR, {"a.bst": (100, None, 0), "b.bst": (100, None, 0)})
    assert walls[0] == 200 * S and "waited" not in contention, (walls, contention)


def test_load_outside_the_build_keeps_its_share_of_the_wait(tmp_path):
    # Review of PR 606: two builds of half a core each cannot fill 4 cores, so not all of their wait is each other's.
    half = {"a.bst": (50, 50, 50), "b.bst": (50, 50, 50)}
    # 3 cores of outside load beside a sibling's half core: a seventh of the wait goes, 100 / (1 + 1/7) = 87.5 s each.
    walls, _ = _sweep(tmp_path, PAIR, half, outside=3.0)
    assert abs(walls[0] - 175 * S) < 10, walls
    # Not sampled: the 3 cores the build left are taken as such load.
    walls, _ = _sweep(tmp_path, PAIR, half, outside=None)
    assert abs(walls[0] - 175 * S) < 10, walls
    # Load on more cores than the build left while the element ran was not there then.
    walls, _ = _sweep(tmp_path, PAIR, {"a.bst": (100, 100, 100), "b.bst": (300, 0, 300)}, outside=2.0)
    assert abs(walls[0] - 150 * S) < 10, walls


def test_the_load_outside_is_the_hosts_busy_cores_less_the_builds():
    def sample(at, busy, total):
        return {"t": at, "affine_busy_jiffies": busy, "affine_total_jiffies": total, "affine_cores": 4}

    # 100 s at 3.5 of 4 busy cores; the build's own figures hold 2.1, and a tenth of the cores is its overhead.
    host = {"samples": [sample(0.0, 0, 0), sample(50.0, 9000, 20000), sample(100.0, 35000, 40000)]}
    rows = {"a.bst": {"missed_cpu_us": 10 * S}, "b.bst": {"missed_cpu_us": None}}
    cpu = {"total_cpu_us": 180 * S, "per_element": rows, "sandbox_daemons": {"cpu_us": 20 * S}}
    assert abs(outside_cores(host, {"cpu_time": cpu}) - 1.0) < 1e-9
    assert outside_cores(host, {"cpu_time": dict(cpu, total_cpu_us=350 * S)}) == 0.0
    assert outside_cores(None, {"cpu_time": cpu}) is None and outside_cores(host, None) is None
    assert outside_cores({"samples": [sample(0.0, 0, 0)]}, {"cpu_time": cpu}) is None


@pytest.mark.parametrize("busy, wall_s", [(10000, 100.0), (40000, 2 * 100 / (1 + 0.5 / 3.1))])
def test_bga_sweep_reads_that_load_from_the_captures_host_samples(tmp_path, busy, wall_s):
    # The build used 1 of 4 cores for 100 s; the host was busy with that alone, or on all four: 2.6 cores outside.
    run_dir, report = _run_and_report(tmp_path, PAIR, {"a.bst": (50, 50, 50), "b.bst": (50, 50, 50)})
    plane2 = tmp_path / "plane2.json"
    plane2.write_text(json.dumps(report))
    ends = [
        {"t": 100.0 * i, "affine_busy_jiffies": busy * i, "affine_total_jiffies": 40000 * i, "affine_cores": 4}
        for i in range(2)
    ]
    lines = [{"schema": "host-samples/v1", "interval_s": 2.0, "available": True}, *ends]
    (Path(run_dir).parent / "host-samples.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines))
    command = [sys.executable, "-m", "bga.cli", "sweep", str(run_dir), "--format", "json", "--plane2", str(plane2)]
    swept = json.loads(subprocess.run(command, capture_output=True, text=True, check=True).stdout)["sweeps"]
    assert abs(swept[0]["makespan_us"] / S - wall_s) < 0.01, swept[0]


def test_the_pages_curve_and_the_builders_line_say_one_time(tmp_path):
    run_dir, report = _run_and_report(tmp_path, PAIR, {"a.bst": (100, 100, 100), "b.bst": (100, 100, 100)})
    report["cpu_time"]["available"] = True
    report["wall_span_s"] = 100.0
    plane2 = tmp_path / "plane2.json"
    plane2.write_text(json.dumps(report))
    command = [sys.executable, "-m", "bga.cli", "analyze", str(run_dir), "--plane2", str(plane2)]
    published = json.loads(
        subprocess.run([*command, "--format", "json"], capture_output=True, text=True, check=True).stdout
    )["capacity_recommendation"]
    # Not sampled: a sibling's 1 core beside the 2 cores nobody accounts for, so a third of each wait goes: 75 s each.
    assert abs(published["sweep"][0] / S - 150) < 0.01, published["sweep"][:4]
    assert "less its processes' wait for a core" in published["caveat"], published["caveat"]
    said = subprocess.run(command, capture_output=True, text=True, check=True).stdout
    assert "at 2.5 min" in said or "against 2.5 min at 1" in said, said


def test_the_real_pairs_read_within_15_percent_of_the_clock():
    # freedesktop-sdk commits built with 1 and with 4 builders, one after another on one free runner (round 358).
    document = json.loads((Path(__file__).parents[1] / "fixtures/builders_1_and_4_on_one_runner.json").read_text())
    read = 0
    for name, pair in document["pairs"].items():
        measured = sum(pair["walls_s"]["1"]) / len(pair["walls_s"]["1"])
        for capture in pair["crowded"]:
            builds = [_task(uid, start, dur, i) for i, (uid, start, dur) in enumerate(capture["spans"])]
            summed = sum(task.dur_us for task in builds) / S
            lost = (
                sum(
                    waited_us(
                        builds, {"cpu_time": {"per_element": capture["cpu"]}}, document["cores"], capture["outside"]
                    ).values()
                )
                / S
            )
            assert summed > 1.45 * measured, (name, summed, measured)
            assert abs(summed - lost - measured) <= 0.15 * measured, (name, summed - lost, measured)
            read += 1
    assert read == 8, read


def _task(uid, start, dur, attempt):
    key = TaskKey(uid, TaskKind.BUILD, "BUILD", attempt)
    return NormalizedTask(task_key=key, ready_us=start, start_us=start, finish_us=start + dur)
