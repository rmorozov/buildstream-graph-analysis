"""UX-2841: what to shorten where slots set the wall does not move with the names, the date, the scale or edge order.

Generated runs full of equal lengths, so a replay meets ties at every slot. Each seed's advice changed under a pseudonym
when a tie fell to the task key. The blame chain keeps its smallest-key tie-break (spec 7.1), so no seed here reaches it.
"""

import copy
import json
import random

import pytest

from bga import slot_saving
from bga.ingest.models import NormalizedTask, Resource, TaskKey, TaskKind
from bga.replay.scheduler import ReplayScheduler
from tests.fixtures import topologies
from tests.unit import test_analysis_commutes_with_anonymization as commutes
from tools.gen_synthetic_scale_run import schedule

S = 1_000_000
START = commutes.EPOCH_US
SEEDS = (119, 131, 146, 157, 159, 165)


def _full_slots(seed):
    rng = random.Random(seed)
    count, builders = rng.randint(12, 36), rng.randint(2, 4)
    names = [f"e{i:02}.bst" for i in range(count)]
    rng.shuffle(names)
    elements = [topologies._element(uid, requested_target=True) for uid in names]
    edges = [topologies._dependency(names[rng.randrange(i)], names[i]) for i in range(1, count) if rng.random() < 0.08]
    took = {uid: rng.choice((4, 5, 5, 6, 9, 18)) * S for uid in names}
    typed = [{**edge, "dependency_type": "build"} for edge in edges]
    placed = schedule(elements, typed, took, builders)
    spans = sorted(
        (topologies._span(uid, START + placed[uid][0], placed[uid][1]) for uid in names), key=lambda s: s["ts_us"]
    )
    slots = {"PROCESS": builders, "DOWNLOAD": 10, "UPLOAD": 4}
    end = START + max(start + length for start, length in placed.values())
    built = topologies._build(elements, edges, spans, wall_end_us=end, max_jobs=builders, resource_capacities=slots)
    built[0]["wall_clock"]["start_us"] = START
    return built


def _advice(tmp_path, topology, name):
    document = commutes._analysis(topologies.write_run_dir(tmp_path, topology, name=name))
    (found,) = [f for f in document["findings"] if f["id"] == "slot-saving-ranking"]
    return found["evidence"], document["floors"]["t_c"]


@pytest.mark.parametrize("seed", SEEDS)
def test_a_pseudonym_changes_nothing(tmp_path, seed):
    run = topologies.write_run_dir(tmp_path, _full_slots(seed), name="capture")
    case = commutes._Case(run, tmp_path)
    assert any(f["id"] == "slot-saving-ranking" for f in case.real["findings"])
    found = commutes._differences(
        commutes._map(case.real, case.translate), commutes._map(case.anon, case.untouched), case.shift
    )
    assert not found, "\n".join(found[:20])


@pytest.mark.parametrize("seed", SEEDS)
def test_edge_order_and_scale_change_nothing(tmp_path, seed):
    topology = _full_slots(seed)
    evidence, makespan = _advice(tmp_path, topology, "real")

    shuffled = copy.deepcopy(topology)
    random.Random(seed).shuffle(shuffled[1]["dependencies"])
    assert _advice(tmp_path, shuffled, "shuffled") == (evidence, makespan)

    tripled = copy.deepcopy(topology)
    for span in tripled[2]["spans"]:
        span |= {"ts_us": START + 3 * (span["ts_us"] - START), "dur_us": 3 * span["dur_us"]}
    clock = tripled[0]["wall_clock"]
    clock["end_us"] = START + 3 * (clock["end_us"] - START)
    expected = json.loads(json.dumps(evidence))
    for row in expected["rows"]:
        row["saving_us"] *= 3
    expected["joint_saving_us"] *= 3
    assert _advice(tmp_path, tripled, "tripled") == (expected, 3 * makespan)


@pytest.mark.parametrize("seed", range(20))
def test_a_replay_places_the_same_tasks_under_reversed_names(seed):
    """Two resources and equal lengths, so ties meet at a start, at a finish and among successors."""
    rng = random.Random(seed)
    shape = [
        (rng.choice((1, 1, 2)) * S, rng.choice(("PROCESS", "DOWNLOAD")), [d for d in range(i) if rng.random() < 0.12])
        for i in range(24)
    ]

    def starts(names):
        keys = [TaskKey(name, TaskKind.BUILD, "BUILD", 0) for name in names]
        tasks = [
            NormalizedTask(
                task_key=keys[i],
                ready_us=i,
                start_us=i,
                finish_us=i + dur,
                resources=[Resource(resource)],
                dependencies=[str(keys[d]) for d in needs],
            )
            for i, (dur, resource, needs) in enumerate(shape)
        ]
        placed = ReplayScheduler(tasks).replay({"PROCESS": 2, "DOWNLOAD": 1}).scheduled_tasks
        at = {task.task_key: task.start_us for task in placed}
        return [at[str(key)] for key in keys]

    names = [f"n{i:02}.bst" for i in range(24)]
    assert starts(names) == starts(names[::-1])


@pytest.mark.parametrize("seed", SEEDS)
def test_the_cut_to_the_longest_builds_is_by_graph_order(tmp_path, monkeypatch, seed):
    monkeypatch.setattr(slot_saving, "CANDIDATES", 4)
    test_a_pseudonym_changes_nothing(tmp_path, seed)
