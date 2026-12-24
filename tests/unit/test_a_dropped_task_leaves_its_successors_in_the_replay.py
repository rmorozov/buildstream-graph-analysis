"""UX-2938: a task normalization dropped keeps none of its successors out of a replay, and leaves no slot price."""

import json

import pytest

from bga import edge_whatif, slot_saving
from bga.findings import compute_findings, diagnose
from bga.report.json import format_json
from tests.fixtures import topologies

S = 1_000_000
CROWD = [f"b{i:02}.bst" for i in range(20)]


def _run(tmp_path, dropped):
    """Two builders full for 110 s. `mid.bst` waits for `b00.bst`; where `dropped`, its trace says it ended before that
    build did, so it is excluded and `last.bst` waits for a task the run no longer has."""
    spans = [topologies._span(uid, i // 2 * 10 * S, 10 * S) for i, uid in enumerate(CROWD)]
    spans.append(topologies._span("mid.bst", *((2 * S, 3 * S) if dropped else (100 * S, 10 * S))))
    spans.append(topologies._span("last.bst", 110 * S, 10 * S))
    spans.append(topologies._span("wide.bst", 100 * S, 20 * S))
    elements = [topologies._element(uid, requested_target=True) for uid in [*CROWD, "mid.bst", "last.bst", "wide.bst"]]
    edges = [topologies._dependency("b00.bst", "mid.bst"), topologies._dependency("mid.bst", "last.bst")]
    slots = {"PROCESS": 2, "DOWNLOAD": 1, "UPLOAD": 1}
    topology = topologies._build(elements, edges, spans, wall_end_us=120 * S, max_jobs=2, resource_capacities=slots)
    analyzer = topologies.build_analyzer(tmp_path, topology)
    return analyzer, analyzer.analyze()


@pytest.mark.parametrize("dropped", [False, True], ids=["whole", "one dropped"])
def test_every_task_left_is_replayed(tmp_path, dropped):
    analyzer, result = _run(tmp_path, dropped)
    scheduler = analyzer.replay_scheduler
    assert ("mid.bst" in {t.task_key.element_uid for t in scheduler.tasks}) is not dropped
    replay = scheduler.replay()
    assert len(replay.scheduled_tasks) == len(scheduler.tasks)
    work = sum(task.dur_us for task in scheduler.tasks)
    assert result.floors["t_c"] == replay.makespan_us >= work / 2


@pytest.mark.parametrize("dropped", [False, True], ids=["whole", "one dropped"])
def test_a_slot_price_needs_the_whole_run(tmp_path, dropped):
    analyzer, result = _run(tmp_path, dropped)
    assert diagnose(result)["diagnosis"] == "capacity_bound"
    assert bool(slot_saving.ranking(analyzer.replay_scheduler, analyzer.graph.dependencies, {})) is not dropped
    assert ("at_builders" in edge_whatif.answer(analyzer, result, ["wide.bst"], [])["projected"]) is not dropped
    assert ("slot-saving-ranking" in {f["id"] for f in compute_findings(result)}) is not dropped
    assert json.loads(format_json(result))["floors"]["t_c"] == result.floors["t_c"]
