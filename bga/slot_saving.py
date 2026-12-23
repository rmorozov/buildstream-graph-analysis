"""UX-2841: what shortening an element is worth on a run whose builders set the wall: a replay at the recorded builders.

The critical path prices a build with a free slot for every ready task. Where the slots are full, a long element
off the chain is worth more than a short one on it, and only the replay sees it.
"""

from .floors.capacity import compute_default_capacities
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


def records_builders(run_context) -> bool:
    """Whether the run says how many builders it had; `compute_default_capacities` answers four where it does not."""
    recorded = getattr(run_context, 'resource_capacities', None) or {}
    return bool(recorded.get('PROCESS') or getattr(run_context, 'max_jobs', None))


def replayed(scheduler, elements) -> dict:
    """The run replayed at its own builders, and again with the builds of `elements` instant; empty with none recorded
    or where a replay left a task out, its resource having no recorded capacity.

    `saving_us` is signed: the replay starts the longest ready build first, and a shorter build can worsen that order."""
    if not records_builders(scheduler.run_context):
        return {}
    capacities = compute_default_capacities(scheduler.run_context)
    builds = _builds(scheduler)
    instant = {str(task.task_key): 0 for uid in elements for task in builds.get(uid, [])}
    first = scheduler.replay(capacities)
    if len(first.scheduled_tasks) < len(scheduler.tasks):
        return {}
    before = first.makespan_us
    after = scheduler.replay(capacities, duration_overrides=instant).makespan_us if instant else before
    return {
        "builders": capacities["PROCESS"],
        "baseline_makespan_us": int(before),
        "makespan_after_us": int(after),
        "saving_us": int(before - after),
    }


def ranking(scheduler, order: dict[str, int], skip=()) -> dict:
    """The elements worth most to shorten, from the `CANDIDATES` longest builds; empty when none saves.

    `order` breaks ties: the graph's own, which a pseudonym cannot move."""
    if scheduler is None or not scheduler.tasks or not records_builders(scheduler.run_context):
        return {}
    took = {
        uid: sum(task.finish_us - task.start_us for task in tasks)
        for uid, tasks in _builds(scheduler).items()
        if uid not in skip
    }
    longest = sorted(took, key=lambda uid: (-took[uid], order.get(uid, 0)))[:CANDIDATES]
    priced = {uid: replayed(scheduler, [uid]) for uid in longest}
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
    joint = replayed(scheduler, [row["element_uid"] for row in rows])
    return {"rows": rows, "replayed": len(longest), "joint": joint}
