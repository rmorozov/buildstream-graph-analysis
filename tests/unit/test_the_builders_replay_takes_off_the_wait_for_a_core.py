"""UX-1405: an element with no known starved time replays at 1 builder less its processes' wait for a core."""

import json
from pathlib import Path

from bga.analyzer import BuildEfficiencyAnalyzer
from bga.cli import _contention_note, _durations_held, _own_sweep, _starved_calibration
from bga.ingest.models import NormalizedTask, TaskKey, TaskKind
from bga.replay.core_wait import waited_us
from tests.fixtures.topologies import _build, _element, _span, write_run_dir

S = 1_000_000


def _sweep(tmp_path, spans, waits, builders=4, starved=()):
    """`waits`: `{uid: (cpu s, wait s, CPU s of the processes read)}` on 4 cores."""
    elements = [dict(_element(uid, requested_target=True), max_jobs=4) for uid in dict.fromkeys(s[0] for s in spans)]
    trace = [_span(uid, at * S, dur * S, attempt=rest[0] if rest else 0) for uid, at, dur, *rest in spans]
    context, graph, trace = _build(
        elements, [], trace, wall_end_us=max(at + dur for _, at, dur, *_ in spans) * S, max_jobs=builders
    )
    analyzer = BuildEfficiencyAnalyzer()
    analyzer.load(write_run_dir(tmp_path, (dict(context, host_cpu_count=4, native_max_jobs=4), graph, trace)))
    analyzer.normalize()
    rows = {
        uid: {"cpu_us": cpu * S, "runq_us": None if wait is None else wait * S, "runq_cpu_us": read * S}
        for uid, (cpu, wait, read) in waits.items()
    }
    report = {"cpu_time": {"per_element": rows}, "per_element_parallelism": list(starved)}
    calibration, contention = _starved_calibration(analyzer.replay_scheduler, report, builders, 4)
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


def test_the_real_pairs_read_within_15_percent_of_the_clock():
    # freedesktop-sdk commits built with 1 and with 4 builders, one after another on one free runner (round 358).
    document = json.loads((Path(__file__).parents[1] / "fixtures/builders_1_and_4_on_one_runner.json").read_text())
    read = 0
    for name, pair in document["pairs"].items():
        measured = sum(pair["walls_s"]["1"]) / len(pair["walls_s"]["1"])
        for capture in pair["crowded"]:
            builds = [_task(uid, start, dur, i) for i, (uid, start, dur) in enumerate(capture["spans"])]
            summed = sum(task.dur_us for task in builds) / S
            lost = sum(waited_us(builds, {"cpu_time": {"per_element": capture["cpu"]}}, document["cores"]).values()) / S
            assert summed > 1.45 * measured, (name, summed, measured)
            assert abs(summed - lost - measured) <= 0.15 * measured, (name, summed - lost, measured)
            read += 1
    assert read >= 5, read


def _task(uid, start, dur, attempt):
    key = TaskKey(uid, TaskKind.BUILD, "BUILD", attempt)
    return NormalizedTask(task_key=key, ready_us=start, start_us=start, finish_us=start + dur)
