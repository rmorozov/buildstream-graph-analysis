"""UX-1357: what if this dependency edge were not there - `bga whatif --drop-edge PRED SUCC`.

Replays the run through `correlate.without_edges` with the edges
removed and every element only they pulled into the target's closure
pruned. BuildStream semantics: a build waits for its build deps and
their runtime-only closure; its own runtime-only deps do not gate it.
The answer is a priced question for the recipe author, never a removal
verdict - bga cannot know why an edge exists. UX-1398: the saving splits
into work removed (a replay with only the pruned elements gone) and work
moved alongside, which spare physical cores cap.
"""

import difflib
from dataclasses import replace
from typing import Optional

from . import shown as qty
from .ingest.models import TaskKind

CONVENTION = (
    "A replay over this run's measured durations and builders with the edge removed and every element "
    "only it pulled into the target's closure pruned. A priced question for the recipe author, not a "
    "removal verdict: bga cannot know why the edge exists."
)


def _known(graph) -> set[str]:
    return {element.uid for element in getattr(graph, "elements", None) or []}


def _edge_set(graph) -> set[tuple[str, str]]:
    return {(d.predecessor, d.successor) for d in getattr(graph, "dependencies", None) or []}


def _nearest(name: str, pool) -> list[str]:
    return difflib.get_close_matches(name, sorted(pool), n=3, cutoff=0.4)


def refusals(graph, edges) -> list[dict]:
    """An edge the graph does not hold is refused with the nearest names it does."""
    known, present, out = _known(graph), _edge_set(graph), []
    for predecessor, successor in edges:
        if (predecessor, successor) in present:
            continue
        if predecessor in known and successor in known:
            near = [p for p, s in present if s == successor]
            hint = f" {successor} depends on: {', '.join(_nearest(predecessor, near) or sorted(near)[:3])}."
        else:
            hint = "".join(
                f" Nearest to {name}: {', '.join(_nearest(name, known)) or 'none'}."
                for name in (predecessor, successor)
                if name not in known
            )
        out.append(
            {
                "check": "unknown_edge",
                "elements": [predecessor, successor],
                "sentence": f"No edge {predecessor} -> {successor} in this run's graph.{hint}",
            }
        )
    return out


def targets(graph) -> set[str]:
    """The requested targets, or every element nothing depends on."""
    elements = getattr(graph, "elements", None) or []
    marked = {e.uid for e in elements if e.requested_target}
    consumed = {d.predecessor for d in graph.dependencies}
    return marked or {e.uid for e in elements if e.uid not in consumed}


def closure(dependencies, roots) -> set[str]:
    """Everything `roots` need built, over build and runtime edges alike."""
    preds: dict[str, list[str]] = {}
    for d in dependencies:
        preds.setdefault(d.successor, []).append(d.predecessor)
    seen, stack = set(roots), list(roots)
    while stack:
        for p in preds.get(stack.pop(), ()):
            if p not in seen:
                seen.add(p)
                stack.append(p)
    return seen


def gating_pairs(dependencies) -> set[tuple[str, str]]:
    """`(P, S)`: P's artifact must exist before S builds - S's build deps plus their runtime-only closure."""
    runtime: dict[str, set[str]] = {}
    build: dict[str, set[str]] = {}
    for d in dependencies:
        (runtime if d.dependency_type == "runtime" else build).setdefault(d.successor, set()).add(d.predecessor)
    pairs = set()
    for successor, deps in build.items():
        stack = list(deps)
        while stack:
            p = stack.pop()
            if (p, successor) not in pairs:
                pairs.add((p, successor))
                stack.extend(runtime.get(p, ()))
    return pairs


def _gated(tasks, pairs, fixed):
    """The run's tasks with every gating pair a dependency, and `fixed` elements' builds instant."""
    artifact = {}
    for t in tasks:
        if t.task_key.task_kind in (TaskKind.BUILD, TaskKind.PULL):
            artifact.setdefault(t.task_key.element_uid, str(t.task_key))
    by_successor: dict[str, list[str]] = {}
    for p, s in pairs:
        if p in artifact:
            by_successor.setdefault(s, []).append(artifact[p])
    out = []
    for t in tasks:
        changes = {}
        if t.task_key.task_kind == TaskKind.BUILD:
            extra = sorted(set(by_successor.get(t.task_key.element_uid, ())) - set(t.dependencies))
            changes["dependencies"] = [*t.dependencies, *extra]
            if t.task_key.element_uid in fixed:
                changes["finish_us"] = t.start_us
        out.append(replace(t, **changes) if changes else t)
    return out


def removed_only(tasks, run_context, pruned, capacities=None):
    """The replay with only `pruned` elements' tasks gone and every other edge kept: the work a drop removes.

    `tasks` are `_gated`'s; the rest of a drop's saving is work moved alongside, which a replay prices free.
    """
    from .correlate import without_edges
    from .floors.capacity import compute_default_capacities
    from .replay.scheduler import ReplayScheduler

    if capacities is None:
        capacities = compute_default_capacities(run_context)
    return ReplayScheduler(without_edges(tasks, (), pruned), run_context).replay(capacities)


def _cpu_rates(tasks, graph, native_report):
    """`rate(key, start, finish)` in cores per build task, and the coverage it was read at, or `None` without Plane 2."""
    per = ((native_report or {}).get("cpu_time") or {}).get("per_element")
    if not per:
        return None, None
    known = _known(graph)
    builds = {str(t.task_key): t for t in tasks if t.task_key.task_kind == TaskKind.BUILD}
    unattributed = [t for t in builds.values() if t.task_key.element_uid not in per]
    unattributed_wall = sum(max(0, t.finish_us - t.start_us) for t in unattributed)
    bucket = sum(v.get("cpu_us") or 0 for k, v in per.items() if k not in known)
    unresolved = bucket / unattributed_wall if unattributed_wall else 0.0

    def rate(key, start, finish):
        if finish <= start:
            return 0.0
        uid = builds[key].task_key.element_uid
        return (per[uid].get("cpu_us") or 0) / (finish - start) if uid in per else unresolved

    coverage = {"builds": len(builds), "attributed": len(builds) - len(unattributed), "unresolved_rate": unresolved}
    return rate, coverage


def moved_bound(tasks, cores, rate, kept, after) -> tuple[float, Optional[str], list[str]]:
    """The moved head-time that fits beside the others on `cores`, the head it was read off, and the unmeasured heads.

    A head with no measured CPU rate (zero rate) has no bound: it is listed, never priced.

    A head is a build that starts earlier in `after` than in `kept` (the removed-only replay) and none of
    whose dependencies did; its window is that displacement, filled beside `kept`'s other builds.
    """
    from .floors.cpu import headroom_us

    builds = {str(t.task_key): t for t in tasks if t.task_key.task_kind == TaskKind.BUILD}
    was = {s.task_key: (s.start_us, s.finish_us) for s in kept.scheduled_tasks if s.task_key in builds}
    now = {s.task_key: (s.start_us, s.finish_us) for s in after.scheduled_tasks if s.task_key in was}
    moved = {k for k in now if now[k][0] < was[k][0]}
    best, head_uid, unmeasured = 0.0, None, []
    for head in sorted(k for k in moved if not moved.intersection(builds[k].dependencies)):
        head_rate = rate(head, *now[head])
        if head_rate <= 0:
            unmeasured.append(builds[head].task_key.element_uid)
            continue
        others = [(s, f, rate(k, s, f)) for k, (s, f) in was.items() if k != head]
        fits = headroom_us(cores, head_rate, now[head][0], was[head][0], others)
        if head_uid is None or fits > best:
            best, head_uid = fits, builds[head].task_key.element_uid
    return best, head_uid, unmeasured


def _bounded(tasks, graph, run_context, native_report, replays) -> dict:
    """`replays` = (removed-only, after, moved_us): the moved part's bound, or `None` - unbounded by host capacity."""
    from .floors.cpu import physical_cores

    kept, after, moved_us = replays
    cores, source = physical_cores(run_context)
    out = {"moved_bound_us": None, "moved_bound_cores": cores, "moved_bound_cores_source": source}
    rate, coverage = _cpu_rates(tasks, graph, native_report)
    if rate is not None and cores:
        best, head, unmeasured = moved_bound(tasks, cores, rate, kept, after)
        bound = None if head is None and unmeasured else int(min(moved_us, best))
        out.update(
            moved_bound_us=bound, moved_bound_head=head, moved_bound_unmeasured=unmeasured, cpu_coverage=coverage
        )
    return out


def project(graph, scheduler, edges, fixed=(), native_report=None) -> Optional[dict]:
    """The replay before and after, split into work removed and work moved, and the closure before and after."""
    from .correlate import without_edges
    from .floors.capacity import compute_default_capacities
    from .replay.scheduler import ReplayScheduler

    removed = set(edges)
    after_deps = [d for d in graph.dependencies if (d.predecessor, d.successor) not in removed]
    roots = targets(graph)
    before_set, after_set = closure(graph.dependencies, roots), closure(after_deps, roots)
    pruned = frozenset(before_set - after_set)
    before_pairs = gating_pairs(graph.dependencies)
    lost = (before_pairs - gating_pairs(after_deps)) | removed
    run_context = scheduler.run_context
    gated = _gated(scheduler.tasks, before_pairs, set(fixed))
    if not gated:
        return None
    capacities = compute_default_capacities(run_context)
    before = ReplayScheduler(list(gated), run_context).replay(capacities).makespan_us
    kept = removed_only(gated, run_context, pruned, capacities)
    after = ReplayScheduler(without_edges(gated, sorted(lost), pruned), run_context).replay(capacities)
    saving = max(0, before - after.makespan_us)
    removed_us = max(0, before - kept.makespan_us)
    moved_us = max(0, saving - removed_us)
    return {
        "baseline_makespan_us": int(before),
        "makespan_after_us": int(after.makespan_us),
        "saving_us": int(saving),
        "removed_us": int(removed_us),
        "moved_us": int(moved_us),
        **_bounded(gated, graph, run_context, native_report, (kept, after, moved_us)),
        "elements_before": len(before_set),
        "elements_after": len(after_set),
        "pruned": sorted(pruned),
        "capacities": dict(capacities),
    }


def native_report_beside(run_dir) -> Optional[dict]:
    """The Plane 2 report `run_store.nearby_native_report` finds for `run_dir`, read, or `None`."""
    import json

    from .run_store import nearby_native_report

    path = nearby_native_report(str(run_dir))
    if not path:
        return None
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def answer(analyzer, result, elements, raw_edges, native_report=None) -> dict:
    """A `whatif/v1` for `elements`, with its `edges` answer when edges are asked; edges alone are a question."""
    from .whatif import project as project_elements

    graph = analyzer.graph
    document = project_elements(result, graph, list(elements))
    if not raw_edges:
        return document
    edges = [tuple(edge) for edge in raw_edges]
    document["refusals"] = [r for r in document["refusals"] if r["check"] != "empty_selection"]
    edge_refusals = refusals(graph, edges)
    scheduler = getattr(analyzer, "replay_scheduler", None)
    projected = None
    if not edge_refusals and not document["refusals"] and scheduler is not None:
        projected = project(graph, scheduler, edges, document["selected"], native_report)
    document["edges"] = {
        "dropped": [list(edge) for edge in edges],
        "convention": CONVENTION,
        "refusals": edge_refusals,
        "projected": projected,
    }
    return document


def _hours(us: int) -> str:
    return f"{us / 3.6e9:.2f} h" if us >= 3.6e9 else qty.duration(us)


def _share(us: int, before: int) -> str:
    return f" ({-us / before:.1%})" if before and us else ""


def _split_lines(projected: dict, before: int) -> list[str]:
    """Work removed beside work moved, and what bounds the moved part."""
    from .floors.cpu import HEADROOM_ASSUMPTIONS

    removed, moved = projected["removed_us"], projected["moved_us"]
    lines = [
        f"  Work removed (pruned elements): {_hours(removed)}{_share(removed, before)}; "
        f"work moved alongside: {_hours(moved)}{_share(moved, before)} replayed"
    ]
    if not moved:
        return lines
    bound, cores = projected["moved_bound_us"], projected["moved_bound_cores"]
    unmeasured = projected.get("moved_bound_unmeasured") or []
    if bound is None and unmeasured:
        return [*lines, f"  The moved part is unbounded: no CPU rate measured for head {', '.join(unmeasured)}."]
    if bound is None:
        why = "no Plane 2 report beside this run" if cores else "no core count recorded"
        return [*lines, f"  The moved part is unbounded by host capacity: {why}."]
    named = (
        f"{cores} physical cores"
        if projected["moved_bound_cores_source"] == "host_physical_cores"
        else f"{cores} logical cores (physical unknown)"
    )
    coverage = projected["cpu_coverage"]
    lines.append(
        f"  Moved part bounded by spare CPU: at most {_hours(bound)}{_share(bound, before)} on {named}"
        + (f", head {projected['moved_bound_head']}" if projected.get("moved_bound_head") else "")
        + f"; CPU attributed for {coverage['attributed']} of {coverage['builds']} builds, the rest at the "
        f"unresolved bucket's {coverage['unresolved_rate']:.2f} cores"
    )
    if unmeasured:
        lines.append(f"  Bound unknown for head {', '.join(unmeasured)}: no CPU rate measured.")
    lines.extend(f"    assumes: {sentence}" for sentence in HEADROOM_ASSUMPTIONS.values())
    return lines


def render(document: dict) -> list[str]:
    """The edge answer as text, after the element answer when one was asked."""
    from .whatif import render as render_elements

    edges = document.get("edges")
    if edges is None:
        return render_elements(document)
    lines = render_elements(document) if document["selected"] else []
    named = ", ".join(f"{p} -> {s}" for p, s in edges["dropped"])
    lines.append(f"What if these edges were dropped: {named}")
    refused = edges["refusals"] + ([] if document["selected"] else document["refusals"])
    lines.extend(f"  Refused: {r['sentence']}" for r in refused)
    projected = edges["projected"]
    if projected:
        before, after = projected["baseline_makespan_us"], projected["makespan_after_us"]
        share = f" ({-projected['saving_us'] / before:.1%})" if before else ""
        wall = document.get("total_duration_us")
        lines.append(
            f"  Replayed makespan{' with the fixes above' if document['selected'] else ''}: "
            f"{_hours(before)} -> {_hours(after)}{share}" + (f"; observed wall {_hours(wall)}" if wall else "")
        )
        lines.extend(_split_lines(projected, before))
        pruned = projected["pruned"]
        lines.append(
            f"  Elements in the target's closure: {projected['elements_before']} -> {projected['elements_after']}"
            + (f"; pruned {len(pruned)}: {', '.join(pruned)}" if pruned else "")
        )
        lines.append(f"  {edges['convention']}")
    return lines
