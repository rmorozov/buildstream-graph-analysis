"""UX-2713: the sweep's ties break on the run's own order, so renaming the elements keeps the recommended builders."""

import itertools

from bga.correlate import compute_capacity_recommendation
from bga.ingest.models import NormalizedTask, Resource, TaskKey, TaskKind
from bga.replay.scheduler import ReplayScheduler

S = 1_000_000
#: `(start, seconds, what it needs)`: equal lengths tie as priorities, equal ends as finishes, equal starts in the run.
SHAPE = [(0, 10, ()), (0, 10, ()), (10, 30, (1,)), (0, 10, ()), (0, 10, ()), (10, 10, (0, 1, 4))]
NAMES = [f"e{i}.bst" for i in range(len(SHAPE))]


def _recommended(names) -> int:
    keys = [TaskKey(name, TaskKind.BUILD, "BUILD", 0) for name in names]
    tasks = [
        NormalizedTask(
            task_key=keys[i],
            ready_us=start * S,
            start_us=start * S,
            finish_us=(start + took) * S,
            resources=[Resource.PROCESS],
            dependencies=[str(keys[d]) for d in needs],
        )
        for i, (start, took, needs) in enumerate(SHAPE)
    ]
    sweep = ReplayScheduler(tasks).capacity_sweep(resource="PROCESS", min_capacity=1, max_capacity=4, step=1)
    host = {"cores_busy": 1.0, "host_cpu_count": 64}
    found = compute_capacity_recommendation(host, {}, knee=sweep.knee_points["PROCESS"], builders=4)
    assert found["binding_constraint"] == "graph"
    return found["recommended_builders"]


def test_every_renaming_recommends_the_same_builders():
    assert len({_recommended(names) for names in itertools.permutations(NAMES)}) == 1
