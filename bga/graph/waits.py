"""UX-4468, UX-4561: which elements a build waited for, some of them in the cache or needed only at run time.

BuildStream starts an element when each of its build dependencies is cached and each of their runtime dependencies is too,
all the way down (`_buildable`, `_update_ready_for_runtime_and_cached` in bst 2.8.2's `element.py`). So nothing waits for
what a cached element was made from: that edge joins two elements that may have run at the same time.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from graphlib import CycleError, TopologicalSorter
from typing import NamedTuple

from ..ingest.models import DependencyEdge, Graph, NormalizedTask, TaskKey, TaskKind, Trace


class Ran(NamedTuple):
    """When an element's artifact was made here."""

    built: bool  # by a BUILD; else by a PULL, which waits for no element
    start_us: int
    finish_us: int


BUILT = Ran(True, 0, 0)


def what_ran(trace: Trace) -> dict[str, Ran]:
    """`{uid: Ran}` of the elements that were built or pulled; the others were in the cache, or never came to run."""
    return _ran((span.task_key, span.ts_us, span.finish_us) for span in trace.spans)


def _ran(rows: Iterable[tuple[TaskKey, int, int]]) -> dict[str, Ran]:
    ran: dict[str, Ran] = {}
    for key, start_us, finish_us in rows:
        built = key.task_kind == TaskKind.BUILD
        if not built and key.task_kind != TaskKind.PULL:
            continue
        uid, held = key.element_uid, ran.get(key.element_uid)
        if held is None or built > held.built:
            ran[uid] = Ran(built, start_us, finish_us)
        elif built == held.built:
            ran[uid] = Ran(built, min(held.start_us, start_us), max(held.finish_us, finish_us))
    return ran


def waited_pairs(dependencies: Iterable[DependencyEdge], tasks: Iterable[NormalizedTask]) -> set[tuple[str, str]]:
    """The gating pairs that a run of `tasks` would have had with `dependencies` for its edges."""
    ran = _ran((task.task_key, task.start_us, task.finish_us) for task in tasks)
    return {(dep.predecessor, dep.successor) for dep in gating_dependencies(Graph([], list(dependencies), ran=ran))}


def gating_dependencies(graph: Graph) -> list[DependencyEdge]:
    """The edges a build of `graph` waits on: its build edges, one from each element that a build dependency needs at run
    time, and none from one that ran into one that `graph.ran` says was cached or pulled. With no `ran`, all are built."""
    if graph.gating_cache is None:
        edges = [dep for dep in graph.dependencies if dep.dependency_type != "runtime"]
        ran = graph.ran or dict.fromkeys(
            (uid for dep in graph.dependencies for uid in (dep.predecessor, dep.successor)), BUILT
        )
        graph.gating_cache = _past_the_cached(graph, edges, ran)
    return graph.gating_cache


def _past_the_cached(graph: Graph, edges: list[DependencyEdge], ran: Mapping[str, Ran]) -> list[DependencyEdge]:
    if len(edges) == len(graph.dependencies) and all(
        _is_built(dep.successor, ran) or dep.predecessor not in ran for dep in edges
    ):
        return edges  # no runtime need, and no edge leaves what ran for what did not build
    into: dict[str, list[DependencyEdge]] = defaultdict(list)
    for dep in graph.dependencies:
        into[dep.successor].append(dep)
    before = {uid: [dep.predecessor for dep in deps] for uid, deps in into.items()}
    try:
        order = list(TopologicalSorter(before).static_order())
    except CycleError:  # the path computations say which elements are in it
        return edges
    return [dep for dep in edges if not _crosses(dep, ran)] + _through_the_cached(order, into, ran)


def _is_built(uid: str, ran: Mapping[str, Ran]) -> bool:
    return uid in ran and ran[uid].built


def _crosses(dep: DependencyEdge, ran: Mapping[str, Ran]) -> bool:
    """From an element that ran into one that did not build; two pulls that followed each other stay a chain."""
    before, after = ran.get(dep.predecessor), ran.get(dep.successor)
    if before is None or (after is not None and after.built):
        return False
    return before.built or after is None or after.start_us < before.finish_us


def _through_the_cached(
    order: list[str], into: Mapping[str, list[DependencyEdge]], ran: Mapping[str, Ran]
) -> list[DependencyEdge]:
    """An edge into each built element from every one that ran and that it waited for through a dependency's runtime needs."""
    uids = list(ran)
    bit = {uid: 1 << at for at, uid in enumerate(uids)}
    sure: dict[str, int] = defaultdict(int)  # what ran and must be here before this element can be used
    perhaps: dict[str, int] = defaultdict(int)  # the same, through an edge whose runtime half was not recorded
    waited_for: dict[str, int] = defaultdict(int)  # a built element's own, and its built dependencies'
    added = []
    for uid in order:
        deps = into.get(uid, ())
        for dep in deps:
            through, pred = dep.dependency_type == "runtime" or dep.also_runtime, dep.predecessor
            known = bit.get(pred, 0) | sure[pred]
            if through:
                sure[uid] |= known
            if through is not False:
                perhaps[uid] |= perhaps[pred] | (0 if through else known)
        if not _is_built(uid, ran):
            continue
        how = ran[uid]
        held = unsure = found = 0
        for pred in (dep.predecessor for dep in deps if dep.dependency_type != "runtime"):
            held |= bit.get(pred, 0) | waited_for[pred]
            found |= sure[pred]
            unsure |= perhaps[pred]
        for other in _members(unsure & ~found & ~held, uids):  # not recorded: the clock says whether it waited
            found |= bit[other] if ran[other].finish_us <= how.start_us else 0
        later = _members(found & ~held, uids)
        implied = 0  # UX-4671: what one of them waited for itself needs no edge of its own
        for other in later:
            implied |= waited_for[other]
        added += [DependencyEdge(other, uid, "build") for other in later if not bit[other] & implied]
        waited_for[uid] = held | found
    return added


def _members(mask: int, uids: list[str]) -> list[str]:
    found = []
    while mask:
        low = mask & -mask
        found.append(uids[low.bit_length() - 1])
        mask ^= low
    return found
