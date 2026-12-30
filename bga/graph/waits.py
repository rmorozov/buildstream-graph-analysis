"""UX-4468: which elements a build waited for, where some of them were in the cache.

BuildStream starts an element when each of its build dependencies is cached and each of their runtime dependencies is too,
all the way down (`_buildable`, `_update_ready_for_runtime_and_cached` in bst 2.8.2's `element.py`). So nothing waits for
what a cached element was made from: that edge joins two elements that may have run at the same time.
"""

from collections import defaultdict
from collections.abc import Mapping
from graphlib import CycleError, TopologicalSorter
from typing import NamedTuple

from ..ingest.models import DependencyEdge, Graph, TaskKind, Trace


class Ran(NamedTuple):
    """When an element's artifact was made here."""

    built: bool  # by a BUILD; else by a PULL, which waits for no element
    start_us: int
    finish_us: int


def what_ran(trace: Trace) -> dict[str, Ran]:
    """`{uid: Ran}` of the elements that were built or pulled; the others were in the cache, or never came to run."""
    ran: dict[str, Ran] = {}
    for span in trace.spans:
        built = span.task_key.task_kind == TaskKind.BUILD
        if not built and span.task_key.task_kind != TaskKind.PULL:
            continue
        uid, held = span.task_key.element_uid, ran.get(span.task_key.element_uid)
        if held is None or built > held.built:
            ran[uid] = Ran(built, span.ts_us, span.finish_us)
        elif built == held.built:
            ran[uid] = Ran(built, min(held.start_us, span.ts_us), max(held.finish_us, span.finish_us))
    return ran


def gating_dependencies(graph: Graph) -> list[DependencyEdge]:
    """The edges a build of `graph` waits on: its build edges, and where `graph.ran` says that a cached or pulled element
    stands behind one that ran, that edge replaced by what the elements built on top of it waited for."""
    if graph.gating_cache is None:
        edges = [dep for dep in graph.dependencies if dep.dependency_type != "runtime"]
        graph.gating_cache = _past_the_cached(graph, edges, graph.ran) if graph.ran else edges
    return graph.gating_cache


def _past_the_cached(graph: Graph, edges: list[DependencyEdge], ran: Mapping[str, Ran]) -> list[DependencyEdge]:
    built = {uid for uid, how in ran.items() if how.built}

    def crosses(dep: DependencyEdge) -> bool:
        """From an element that ran into one that did not build; two pulls that followed each other stay a chain."""
        before, after = ran.get(dep.predecessor), ran.get(dep.successor)
        if before is None or dep.successor in built:
            return False
        return before.built or after is None or after.start_us < before.finish_us

    if not any(map(crosses, graph.dependencies)):
        return edges
    into: dict[str, list[DependencyEdge]] = defaultdict(list)
    for dep in graph.dependencies:
        into[dep.successor].append(dep)
    try:
        order = list(
            TopologicalSorter({uid: [dep.predecessor for dep in deps] for uid, deps in into.items()}).static_order()
        )
    except CycleError:  # the path computations say which elements are in it
        return edges

    bit = {uid: 1 << at for at, uid in enumerate(ran)}
    uids = list(ran)
    sure: dict[str, int] = {}  # what ran and must be here before this element can be used
    perhaps: dict[str, int] = {}  # the same, through an edge whose runtime half was not recorded
    waited_for: dict[str, int] = {}  # a built element's own, and its built dependencies'
    added = []
    for uid in order:
        if uid not in built:
            sure[uid] = perhaps[uid] = 0
            for dep in into.get(uid, ()):
                through = dep.dependency_type == "runtime" or dep.also_runtime
                if through is False:
                    continue
                known = bit.get(dep.predecessor, 0) | sure.get(dep.predecessor, 0)
                sure[uid] |= known if through else 0
                perhaps[uid] |= perhaps.get(dep.predecessor, 0) | (0 if through else known)
            continue
        gates = [dep.predecessor for dep in into.get(uid, ()) if dep.dependency_type != "runtime"]
        held = unsure = found = 0
        for pred in gates:
            held |= bit.get(pred, 0) | waited_for.get(pred, 0)
            found |= sure.get(pred, 0)
            unsure |= perhaps.get(pred, 0)
        began = ran[uid].start_us
        late = [other for other in _members(unsure & ~found & ~held, uids) if ran[other].finish_us > began]
        found |= unsure & ~sum(bit[other] for other in late)  # not recorded: the clock says whether it waited
        added += [DependencyEdge(other, uid, "build") for other in _members(found & ~held, uids)]
        waited_for[uid] = held | found
    return [dep for dep in edges if not crosses(dep)] + added


def _members(mask: int, uids: list[str]) -> list[str]:
    found = []
    while mask:
        low = mask & -mask
        found.append(uids[low.bit_length() - 1])
        mask ^= low
    return found
