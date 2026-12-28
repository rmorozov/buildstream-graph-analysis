"""UX-2841: what shortening an element is worth on a run whose builders set the wall: a replay at the recorded builders.

The critical path prices a build with a free slot for every ready task. Where the slots are full, a long element
off the chain is worth more than a short one on it, and only the replay sees it.
"""

from .floors.capacity import compute_default_capacities, compute_resource_work_us
from .ingest.models import TaskKind

#: How many of the longest builds one analyze replays. Each costs one replay.
CANDIDATES = 24
#: How many rows the finding names.
SHOWN = 3


def _builds(scheduler) -> dict[str, list]:
    keys: dict[str, list] = {}
    for task in scheduler.tasks:
        if task.task_key.task_kind == TaskKind.BUILD:
            keys.setdefault(task.task_key.element_uid, []).append(task)
    return keys


def _whole(scheduler) -> bool:
    """Whether every task a task waited for is in the replay: normalization drops one its trace contradicts (UX-2938)."""
    known = {str(task.task_key) for task in scheduler.tasks}
    return all(str(dep) in known for task in scheduler.tasks for dep in task.dependencies)


def slots_recorded(scheduler) -> bool:
    """Whether the run recorded the slots of every resource its tasks used; `compute_default_capacities` guesses the
    builders, downloads and uploads it did not."""
    recorded = dict(getattr(scheduler.run_context, 'resource_capacities', None) or {})
    recorded.setdefault('PROCESS', getattr(scheduler.run_context, 'max_jobs', None))
    used = {'PROCESS', *compute_resource_work_us(scheduler.tasks)}
    return all(recorded.get(resource) for resource in used)


def gated(scheduler, dependencies):
    """UX-3413: the run's replay with each build waiting for what the graph's runtime edges make it wait for."""
    from .edge_whatif import _gated, gating_pairs
    from .replay.scheduler import ReplayScheduler

    return ReplayScheduler(_gated(scheduler.tasks, gating_pairs(dependencies), ()), scheduler.run_context)


def replayed(scheduler, elements, before=None) -> dict:
    """The run replayed at its own builders, and again with the builds of `elements` instant; empty where a
    resource it used has no recorded slots, or a task it waited for is not in the replay.

    `scheduler` is `gated`'s, as every figure `whatif` prints beside this one is.
    `before` is the unchanged run's makespan where the caller has it. `saving_us` is signed: the replay starts the longest ready build first, and a shorter build can worsen that order."""
    if not (slots_recorded(scheduler) and _whole(scheduler)):
        return {}
    capacities = compute_default_capacities(scheduler.run_context)
    builds = _builds(scheduler)
    instant = {str(task.task_key): 0 for uid in elements for task in builds.get(uid, [])}
    if before is None:
        before = scheduler.replay(capacities).makespan_us
    after = scheduler.replay(capacities, duration_overrides=instant).makespan_us if instant else before
    return {
        "builders": capacities["PROCESS"],
        "baseline_makespan_us": int(before),
        "makespan_after_us": int(after),
        "saving_us": int(before - after),
    }


def ranking(scheduler, dependencies, order: dict[str, int], skip=()) -> dict:
    """The elements worth most to shorten, from the `CANDIDATES` longest builds; empty when none saves.

    `order` breaks ties: the graph's own, which a pseudonym cannot move."""
    if scheduler is None or not scheduler.tasks or not slots_recorded(scheduler):
        return {}
    scheduler = gated(scheduler, dependencies)
    took = {
        uid: sum(task.finish_us - task.start_us for task in tasks)
        for uid, tasks in _builds(scheduler).items()
        if uid not in skip
    }
    longest = sorted(took, key=lambda uid: (-took[uid], order.get(uid, 0)))[:CANDIDATES]
    before = replayed(scheduler, []).get("baseline_makespan_us")
    priced = {uid: replayed(scheduler, [uid], before) for uid in longest}
    rows = sorted(
        (
            {"element_uid": uid, "saving_us": priced[uid]["saving_us"]}
            for uid in longest
            if priced[uid].get("saving_us", 0) > 0
        ),
        key=lambda row: (-row["saving_us"], order.get(row["element_uid"], 0)),
    )[:SHOWN]
    if not rows:
        return {}
    joint = replayed(scheduler, [row["element_uid"] for row in rows], before)
    return {"rows": rows, "replayed": len(longest), "joint": joint}
