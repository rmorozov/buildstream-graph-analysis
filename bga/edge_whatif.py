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

import math
from dataclasses import replace
from typing import NamedTuple, Optional

from . import shown as qty
from .graph.waits import waited_pairs
from .ingest.models import TaskKind
from .plural import plural

CONVENTION = (
    "A replay over this run's measured durations and builders with the edge removed and every element "
    "only it pulled into the target's closure pruned. A priced question for the recipe author, not a "
    "removal verdict: bga cannot know why the edge exists."
)


def _known(graph) -> set[str]:
    return {element.uid for element in getattr(graph, "elements", None) or []}


def _edge_set(graph) -> set[tuple[str, str]]:
    return {(d.predecessor, d.successor) for d in getattr(graph, "dependencies", None) or []}


def refusals(graph, edges) -> list[dict]:
    """An edge the graph does not hold is refused with the nearest names it does."""
    from .whatif import nearest

    known, present, out = _known(graph), _edge_set(graph), []
    for predecessor, successor in edges:
        if (predecessor, successor) in present:
            continue
        if predecessor in known and successor in known:
            near = [p for p, s in present if s == successor]
            hint = f" {successor} depends on: {', '.join(nearest(predecessor, near) or sorted(near)[:3]) or 'nothing'}."
        else:
            hint = "".join(
                f" Nearest to {name}: {', '.join(nearest(name, known)) or 'none'}."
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


def _waits(tasks, dependencies) -> set[tuple[str, str]]:
    """`gating_pairs`, and what `tasks` waited for behind an element that the cache had (UX-4468)."""
    return gating_pairs(dependencies) | waited_pairs(dependencies, tasks)


def _no_longer_waited(tasks, before, after, dropped=(), added=()) -> list[tuple[str, str]]:
    """The pairs that `tasks` wait on by the dependencies `before` and would not by `after`: a pair that another
    dependency still needs stays, and one that a dropped edge brought, behind a cached element, goes (UX-4468)."""
    return sorted((_waits(tasks, before) | set(dropped)) - _waits([*tasks, *added], after))


def _gated(tasks, pairs, fixed):
    """The run's tasks with every gating pair a dependency, and `fixed` elements' builds instant."""
    artifact = {}
    # A pull that missed is followed by the build that made the artifact.
    for kind in (TaskKind.BUILD, TaskKind.PULL):
        for t in tasks:
            if t.task_key.task_kind == kind:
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


def _same(one_us, another_us) -> bool:
    """Whether the two print as one figure."""
    return qty.duration(one_us) == qty.duration(another_us)


def gated_between(tasks, before, after, fixed=(), added=()) -> tuple[list, list]:
    """The run's tasks as the dependencies `before` gate them, and as `after` do, there with the tasks `added`."""
    from .correlate import without_edges

    held, pairs = gating_pairs(before), _waits([*tasks, *added], after)
    lost = _no_longer_waited(tasks, before, after, {(d.predecessor, d.successor) for d in before}, added)
    return _gated(tasks, held, set(fixed)), without_edges(_gated([*tasks, *added], pairs, set(fixed)), lost)


def longest_chain(tasks) -> int:
    """The critical path of `tasks` as they wait on each other."""
    order, deps, dur, _keys_of, _sound = _task_order(tasks)
    return _longest(order, deps, dur)


def build_durations(tasks) -> dict[str, int]:
    """Each built element's longest BUILD task, the duration every path reads (UX-53)."""
    from .graph.edg import compute_element_durations

    return compute_element_durations([t for t in tasks if t.task_key.task_kind == TaskKind.BUILD])


def gated_before_and_after(tasks, dependencies, edges, fixed=()) -> tuple[list, list]:
    """The run's tasks as its gates hold them, and with each of `edges` moved to runtime-depends."""
    from .correlate import without_edges

    removed = set(edges)
    moved = [
        replace(d, dependency_type="runtime") if (d.predecessor, d.successor) in removed else d for d in dependencies
    ]
    pairs = _waits(tasks, moved)
    return (
        _gated(tasks, gating_pairs(dependencies), set(fixed)),
        without_edges(_gated(tasks, pairs, set(fixed)), _no_longer_waited(tasks, dependencies, moved, removed)),
    )


def kept_elements_us(graph, tasks, run_context, edges, fixed=()) -> Optional[int]:
    """UX-3222: the makespan with `edges` gone and every element still built - `correlate`'s own replay of them.

    `None` for a runtime edge, which that replay leaves where it is.
    """
    from .correlate import project_without_edges

    removed = set(edges)
    if any((d.predecessor, d.successor) in removed and d.dependency_type == "runtime" for d in graph.dependencies):
        return None
    kept = project_without_edges(tasks, run_context, edges, graph.dependencies, fixed)
    return None if kept is None else int(kept["projected_us"])


def figure_line(graph, scheduler, edges, figure_us: int, baseline_us: int) -> Optional[str]:
    """UX-3221: the line of `whatif --drop-edge` over `edges` that prints `figure_us` against `baseline_us`.

    `"kept"`, `"replayed"` (nothing is pruned), or `None` where the command refuses or prints another figure.
    """
    if scheduler is None or refusals(graph, edges):
        return None
    projected = project(graph, scheduler, edges)
    if not projected or not _same(projected["baseline_makespan_us"], baseline_us):
        return None
    pruned = projected["pruned"]
    shown = projected.get("kept_elements_us") if pruned else projected["makespan_after_us"]
    if shown is None or not _same(shown, figure_us):
        return None
    return "kept" if pruned else "replayed"


def _number(value) -> bool:
    """A finite number, `bool` excluded, that is not negative."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return value >= 0 and not (isinstance(value, float) and not math.isfinite(value))


def _shown(value) -> str:
    text = repr(value)
    return text if len(text) <= 24 else f"{text[:12]}... ({len(text)} chars)"


def _build_walls(tasks) -> dict:
    wall: dict[str, int] = {}
    for t in tasks:
        if t.task_key.task_kind == TaskKind.BUILD:
            wall[t.task_key.element_uid] = wall.get(t.task_key.element_uid, 0) + max(0, t.finish_us - t.start_us)
    return wall


def _unattributed_wall(tasks, per) -> int:
    """The summed wall of build attempts with no `per_element` entry: the unresolved bucket's denominator."""
    builds = {str(t.task_key): t for t in tasks if t.task_key.task_kind == TaskKind.BUILD}
    return sum(max(0, t.finish_us - t.start_us) for t in builds.values() if t.task_key.element_uid not in per)


def _cpu_shape_refusal(native_report) -> Optional[str]:
    cpu = (native_report or {}).get("cpu_time")
    if cpu is not None and not isinstance(cpu, dict):
        return f"Plane 2 cpu_time is a {type(cpu).__name__}, not an object, so it is not read here"
    per = (cpu or {}).get("per_element")
    if per is not None and not isinstance(per, dict):
        return f"Plane 2 cpu_time.per_element is a {type(per).__name__}, not an object, so it is not read here"
    for uid, entry in (per or {}).items():
        if not isinstance(entry, dict):
            return f"Plane 2 cpu_time.per_element[{uid!r}] is a {type(entry).__name__}, not an object, so it is not read here"
        value = entry.get("cpu_us")
        if value is not None and not _number(value):
            return f"Plane 2 cpu_time.per_element[{uid!r}].cpu_us is {_shown(value)}, not a finite non-negative number"
    return None


def _cpu_words(cpu_us) -> str:
    """A CPU time as a duration; one no duration can hold, as its digits."""
    return qty.duration(cpu_us) if cpu_us < 10**18 else f"{_shown(cpu_us)} microseconds"


def _cpu_plausibility_refusal(per, tasks, graph, cores) -> Optional[str]:
    wall, known = _build_walls(tasks), _known(graph)
    run_wall = max((t.finish_us for t in tasks), default=0) - min((t.start_us for t in tasks), default=0)
    on = f"on {plural(cores, 'core')} can hold"
    try:
        for uid, entry in per.items():
            if uid in known and uid in wall and (entry.get("cpu_us") or 0) > wall[uid] * cores:
                return (
                    f"Plane 2 gives {uid} {_cpu_words(entry['cpu_us'])} of CPU, "
                    f"more than its {qty.duration(wall[uid])} wall {on}"
                )
        bucket = sum((e.get("cpu_us") or 0) for k, e in per.items() if k not in known)
        outside = "Plane 2 gives names outside the graph"
        spread = _unattributed_wall(tasks, per)
        if spread and bucket > spread * cores:
            return (
                f"{outside} {_cpu_words(bucket)} of CPU, more than the {qty.duration(spread)} "
                f"of builds with no entry of their own {on}"
            )
        if bucket > run_wall * cores:
            return f"{outside} {_cpu_words(bucket)} of CPU, more than the run's {qty.duration(run_wall)} wall {on}"
    except OverflowError:
        return "Plane 2 holds a number too large to be a CPU time"
    return None


def cpu_section_refusal(native_report, tasks=(), graph=None, cores: float = 0) -> Optional[str]:
    """Why the report's `cpu_time.per_element` cannot be priced from, or `None` when it is usable or absent.

    One bad entry refuses the whole section: a report with a corrupt entry is not trusted for the rest, and an
    entry priced as zero would lower the unresolved bucket and the others' rates, so no bound would be exact.
    A build's CPU cannot exceed its wall times `cores`, nor the unresolved bucket the wall it is spread over (or the
    run's) times `cores`: one that does is a rate no host runs at, and as a neighbour it would close every spare core.
    """
    shape = _cpu_shape_refusal(native_report)
    if shape:
        return shape
    per = ((native_report or {}).get("cpu_time") or {}).get("per_element")
    return _cpu_plausibility_refusal(per, tasks, graph, cores) if per and cores else None


def _cores_cap(run_context, cores) -> float:
    """The most CPU a host runs at: its logical cores when recorded, else the count the bound divides by."""
    logical = getattr(run_context, "host_cpu_count", None)
    return max(logical if isinstance(logical, (int, float)) and _number(logical) else 0, cores or 0)


def _cpu_rates(tasks, graph, native_report):
    """`rate(key, start, finish)` in cores per build task, and the coverage it was read at, or `None` without Plane 2.

    An element's CPU is spread over its attempts by duration: each runs at the element's CPU over its summed wall.
    """
    per = ((native_report or {}).get("cpu_time") or {}).get("per_element")
    if not per:
        return None, None
    known = _known(graph)
    builds = {str(t.task_key): t for t in tasks if t.task_key.task_kind == TaskKind.BUILD}
    wall = _build_walls(tasks)
    unattributed = [t for t in builds.values() if t.task_key.element_uid not in per]
    unattributed_wall = _unattributed_wall(tasks, per)
    bucket = sum(v.get("cpu_us") or 0 for k, v in per.items() if k not in known)
    unresolved = bucket / unattributed_wall if unattributed_wall else 0.0

    def rate(key, start, finish):
        uid = builds[key].task_key.element_uid
        if finish <= start or not wall[uid]:
            return 0.0
        return (per[uid].get("cpu_us") or 0) / wall[uid] if uid in per else unresolved

    coverage = {"builds": len(builds), "attributed": len(builds) - len(unattributed), "unresolved_rate": unresolved}
    return rate, coverage


def _waiting(builds, fixed):
    """`key -> ` the tasks a build waits on, a `fixed` build read through to its own."""
    seen: dict[str, set] = {}

    def waits_on(key) -> set:
        if key not in seen:
            seen[key] = set()
            for dep in builds[key].dependencies:
                through = dep in builds and builds[dep].task_key.element_uid in fixed
                seen[key] |= waits_on(dep) if through else {dep}
        return seen[key]

    return waits_on


def moved_bound(tasks, cores, rate, replays, fixed=frozenset()) -> dict:
    """The moved head-time that fits beside the others on `cores`, summed over the moved heads.

    A head is a build that starts earlier in `after` than in `kept` (the removed-only replay) by more than its
    dependencies' own move explains; its window is that displacement from its new start, filled beside `kept`'s
    other builds, and the bound is the sum of every head's. Windows that overlap cannot be summed: `overlap` names
    the heads, and a head with no measured CPU rate (zero rate) is listed in `unmeasured`, never priced.
    A `fixed` build runs no CPU, so it is no head and its own dependencies explain its successors' move.
    """
    from .floors.cpu import headroom_us

    kept, after = replays
    builds = {str(t.task_key): t for t in tasks if t.task_key.task_kind == TaskKind.BUILD}
    was = {s.task_key: (s.start_us, s.finish_us) for s in kept.scheduled_tasks if s.task_key in builds}
    now = {s.task_key: (s.start_us, s.finish_us) for s in after.scheduled_tasks if s.task_key in was}
    ended_was = {s.task_key: s.finish_us for s in kept.scheduled_tasks}
    ended_now = {s.task_key: s.finish_us for s in after.scheduled_tasks}

    waits_on = _waiting(builds, fixed)

    def own_move(key) -> int:
        deps = waits_on(key)
        explained = max((ended_was.get(d, 0) for d in deps), default=0) - max(
            (ended_now.get(d, 0) for d in deps), default=0
        )
        return was[key][0] - now[key][0] - max(0, explained)

    windows = {}
    for head in sorted(was):
        if builds[head].task_key.element_uid in fixed or head not in now:
            continue
        if now[head][0] < was[head][0] and own_move(head) > 0:
            windows[head] = (now[head][0], now[head][0] + own_move(head))
    out = {"total": 0.0, "head": None, "unmeasured": [], "overlap": []}
    best, spans = 0.0, []
    for head, (start, end) in windows.items():
        uid = builds[head].task_key.element_uid
        head_rate = rate(head, *now[head])
        if head_rate <= 0:
            out["unmeasured"].append(uid)
            continue
        others = [(s, f, rate(k, s, f)) for k, (s, f) in was.items() if k != head]
        fits = headroom_us(cores, head_rate, start, end, others)
        out["total"] += fits
        spans.append((start, end, uid))
        if out["head"] is None or fits > best:
            best, out["head"] = fits, uid
    spans.sort()
    out["overlap"] = sorted({u for (s1, e1, u), (s2, _e2, v) in zip(spans, spans[1:]) if s2 < e1 for u in (u, v)})
    return out


def _bounded(walls, graph, run_context, native_report, moving) -> dict:
    """The moved part's bound, or `None` - unbounded by host capacity.

    `moving` = (the tasks with `fixed` builds instant, `fixed`, removed-only, after, moved_us). CPU is judged
    against `walls`, the run's own tasks.
    """
    from .floors.cpu import physical_cores

    gated, fixed, kept, after, moved_us = moving
    cores, source = physical_cores(run_context)
    out = {"moved_bound_us": None, "moved_bound_cores": cores, "moved_bound_cores_source": source}
    if cores is not None and not _number(cores):
        out.update(
            moved_bound_cores=None, moved_bound_refusal=f"the recorded core count {cores!r} is not a positive number"
        )
        return out
    cap = _cores_cap(run_context, cores)
    refusal = (native_report or {}).get("plane2_refusal") or cpu_section_refusal(native_report, walls, graph, cap)
    if refusal:
        out["moved_bound_refusal"] = str(refusal)
        return out
    rate, coverage = _cpu_rates(walls, graph, native_report)
    if rate is not None and cores:
        found = moved_bound(gated, cores, rate, (kept, after), fixed)
        unmeasured, overlap = found["unmeasured"], found["overlap"]
        measured = int(min(moved_us, found["total"]))
        out.update(
            moved_bound_us=None if overlap or unmeasured else measured,
            moved_bound_measured_us=measured if unmeasured and found["head"] and not overlap else None,
            moved_bound_head=found["head"],
            moved_bound_unmeasured=unmeasured,
            moved_bound_overlap=overlap,
            cpu_coverage=coverage,
        )
    return out


class _Drop(NamedTuple):
    """What is dropped with some edges, and what the run's tasks wait on before and no longer after."""

    dependencies: list
    pruned: frozenset
    pairs: set
    lost: list
    elements_before: int
    elements_after: int


def _dropping(graph, tasks, edges) -> _Drop:
    removed = set(edges)
    after_deps = [d for d in graph.dependencies if (d.predecessor, d.successor) not in removed]
    roots = targets(graph)
    before_set, after_set = closure(graph.dependencies, roots), closure(after_deps, roots)
    return _Drop(
        after_deps,
        frozenset(before_set - after_set),
        # a wait that the dropped edge covered is one of both graphs, and is held once that edge is gone
        gating_pairs(graph.dependencies) | _waits(tasks, after_deps),
        _no_longer_waited(tasks, graph.dependencies, after_deps, removed),
        len(before_set),
        len(after_set),
    )


def replayed_with(graph, scheduler, edges, shares: dict[str, float]) -> Optional[dict]:
    """UX-4664: the run replayed at its own builders without `edges` and with the builds of `shares` that much of their length.

    Ready builds start in the order the run started them, so with nothing changed the replay is the run. `saving_us` is
    signed: a shorter build can still let another in first.
    """
    from .correlate import without_edges
    from .floors.capacity import compute_default_capacities
    from .graph.edg import compute_critical_path
    from .replay.scheduler import ReplayScheduler

    drop = _dropping(graph, scheduler.tasks, edges)
    gated = _gated(scheduler.tasks, drop.pairs, ())
    if not gated:
        return None
    capacities = compute_default_capacities(scheduler.run_context)
    shorter = {
        str(t.task_key): round((t.finish_us - t.start_us) * shares[t.task_key.element_uid])
        for t in gated
        if t.task_key.task_kind == TaskKind.BUILD and t.task_key.element_uid in shares
    }
    before = ReplayScheduler(list(gated), scheduler.run_context).replay(capacities, "fifo").makespan_us
    after = ReplayScheduler(without_edges(gated, drop.lost, drop.pruned), scheduler.run_context)
    after_us = after.replay(capacities, "fifo", shorter).makespan_us
    # `UX-3422`: moved to runtime rather than deleted, and what they pulled in still gates whoever builds on their needer.
    removed = set(edges)
    at_runtime = any(
        (d.predecessor, d.successor) in removed and d.dependency_type == "runtime" for d in graph.dependencies
    )
    kept = None
    if drop.pruned and not at_runtime:
        moved = gated_before_and_after(scheduler.tasks, graph.dependencies, edges)[1]
        kept = ReplayScheduler(moved, scheduler.run_context)
    took = build_durations(scheduler.tasks)
    then = {uid: 0 if uid in drop.pruned else round(us * shares.get(uid, 1)) for uid, us in took.items()}
    chain_us, chain = compute_critical_path(graph, took)
    cut = (
        replace(graph, dependencies=drop.dependencies, gating_cache=None, reachability_closure_cache=None)
        if edges
        else graph
    )
    chain_after_us, chain_after = compute_critical_path(cut, then)
    return {
        "builders": capacities["PROCESS"],
        "baseline_makespan_us": int(before),
        "makespan_after_us": int(after_us),
        "saving_us": int(before - after_us),
        "chain_us": int(chain_us),
        "chain_after_us": int(chain_after_us),
        "entering": [uid for uid in chain_after if uid not in set(chain) and then.get(uid)],
        "pruned": sorted(uid for uid in drop.pruned if took.get(uid)),
        "kept_elements_us": int(kept.replay(capacities, "fifo", shorter).makespan_us) if kept else None,
    }


def project(graph, scheduler, edges, fixed=(), native_report=None) -> Optional[dict]:
    """The replay before and after, split into work removed and work moved, and the closure before and after."""
    from .correlate import without_edges
    from .floors.capacity import compute_default_capacities
    from .replay.scheduler import ReplayScheduler

    drop = _dropping(graph, scheduler.tasks, edges)
    pruned, before_pairs, lost = drop.pruned, drop.pairs, drop.lost
    run_context = scheduler.run_context
    gated = _gated(scheduler.tasks, before_pairs, set(fixed))
    if not gated:
        return None
    capacities = compute_default_capacities(run_context)
    before = ReplayScheduler(list(gated), run_context).replay(capacities).makespan_us
    kept = removed_only(gated, run_context, pruned, capacities)
    after = ReplayScheduler(without_edges(gated, lost, pruned), run_context).replay(capacities)
    walls, joint = gated, {}
    if fixed:
        walls = _gated(scheduler.tasks, before_pairs, set())
        joint["unfixed_makespan_us"] = int(ReplayScheduler(walls, run_context).replay(capacities).makespan_us)
    kept_us = kept_elements_us(graph, scheduler.tasks, run_context, edges, fixed) if pruned else None
    if kept_us is not None:
        joint["kept_elements_us"] = kept_us
    saving = max(0, before - after.makespan_us)
    removed_us = max(0, before - kept.makespan_us)
    moved_us = max(0, saving - removed_us)
    return {
        "baseline_makespan_us": int(before),
        "makespan_after_us": int(after.makespan_us),
        "saving_us": int(saving),
        "removed_us": int(removed_us),
        "moved_us": int(moved_us),
        **_bounded(walls, graph, run_context, native_report, (gated, frozenset(fixed), kept, after, moved_us)),
        **joint,
        "elements_before": drop.elements_before,
        "elements_after": drop.elements_after,
        "pruned": sorted(pruned),
        "capacities": dict(capacities),
    }


#: UX-1401: a proposed edge removes over this share of the replayed makespan; the top few are shown.
PRUNING_SHARE_LINE = 0.02
PROPOSALS_SHOWN = 3


def _meet(idom, depth, a, b):
    """The nearest dominator `a` and `b` share, `None` the virtual root above the targets."""
    while a != b:
        if depth[a] >= depth[b]:
            a = idom[a]
        else:
            b = idom[b]
    return a


def _dominators(graph):
    """`(roots, consumers, idom, order)` over the targets' closure, consumers first; `idom[v]` is v's dominator.

    v is pulled in only through `idom[v]`: the edge into v's only consumer prunes v's dominator subtree.
    """
    roots = targets(graph)
    inside = closure(graph.dependencies, roots)
    consumers: dict[str, set[str]] = {v: set() for v in inside}
    for d in graph.dependencies:
        if d.predecessor in inside and d.successor in inside and d.predecessor != d.successor:
            consumers[d.predecessor].add(d.successor)
    waiting = {v: len(c) for v, c in consumers.items()}
    dependencies: dict[str, set[str]] = {}
    for v, cs in consumers.items():
        for c in cs:
            dependencies.setdefault(c, set()).add(v)
    ready = sorted(v for v in inside if not waiting[v] or v in roots)
    idom: dict[str, Optional[str]] = {}
    depth: dict[Optional[str], int] = {None: 0}
    order, seen = [], set(ready)
    while ready:
        v = ready.pop()
        order.append(v)
        head: Optional[str] = None
        if v not in roots:
            pending = iter(consumers[v])
            head = next(pending)
            for c in pending:
                head = _meet(idom, depth, head, c)
        idom[v], depth[v] = head, depth[head] + 1
        for p in sorted(dependencies.get(v, ())):
            waiting[p] -= 1
            if not waiting[p] and p not in seen:
                seen.add(p)
                ready.append(p)
    return roots, consumers, idom, order


class _Tree:
    """The dominator tree in preorder: v's subtree is `pre[tin[v]:tin[v] + size[v]]`, linear however deep (UX-1401)."""

    def __init__(self, idom, order):
        kids: dict[Optional[str], list[str]] = {}
        for v in order:
            kids.setdefault(idom[v], []).append(v)
        self.pre: list[str] = []
        self.tin: dict[str, int] = {}
        stack = list(reversed(kids.get(None, ())))
        while stack:
            v = stack.pop()
            self.tin[v] = len(self.pre)
            self.pre.append(v)
            stack.extend(reversed(kids.get(v, ())))
        self.size: dict[str, int] = {}
        for v in reversed(self.pre):
            self.size[v] = 1 + sum(self.size[c] for c in kids.get(v, ()))

    def span(self, v) -> tuple[int, int]:
        return self.tin[v], self.tin[v] + self.size[v]

    def members(self, v) -> frozenset:
        lo, hi = self.span(v)
        return frozenset(self.pre[lo:hi])


def _pruning(graph):
    """`({P: edge}, {P: nearest candidate dominating P}, tree)` for every edge whose removal prunes P's subtree."""
    roots, consumers, idom, order = _dominators(graph)
    build = {(d.predecessor, d.successor) for d in graph.dependencies if d.dependency_type != "runtime"}
    feeding: dict[str, int] = {}
    for p, s in build:
        if p in idom and s in roots:
            feeding[s] = feeding.get(s, 0) + 1
    # a target's only dependency is the build itself: dropping it is no recipe question
    alone = {s for s, n in feeding.items() if n == 1}
    # UX-2855: a stack exists to list its members, so whether it needs one is no question
    alone |= {e.uid for e in graph.elements if getattr(e, "element_kind", None) == "stack"}
    found = {
        p: (p, s) for p, s in sorted(build) if p in idom and p not in roots and s not in alone and consumers[p] == {s}
    }
    parent: dict[str, Optional[str]] = {}
    for v in order:
        up = idom[v]
        parent[v] = None if up is None else (up if up in found else parent[up])
    return found, parent, _Tree(idom, order)


def pruning_edges(graph) -> dict[tuple[str, str], frozenset]:
    """Build edges whose removal shrinks the targets' closure, each with what it prunes: P's dominator subtree.

    P is no root, S is P's only consumer in the closure, and P is not a target's only dependency. Every pruned set is
    built here; `proposals` builds only the ones it replays.
    """
    found, _parent, tree = _pruning(graph)
    return dict(sorted((edge, tree.members(p)) for p, edge in found.items()))


def _longest(order, deps, dur, gone=({}, 0, 0)) -> int:
    """The longest dependency chain over tasks not `gone`, `(at, lo, hi)`: those at `[lo, hi)`; no replay is shorter."""
    at, lo, hi = gone
    finish: dict[str, int] = {}
    best = 0
    for key in order:
        if lo <= at.get(key, -1) < hi:
            continue
        start = 0
        for dep in deps[key]:
            end = finish.get(dep)
            if end is not None and end > start:
                start = end
        end = start + dur[key]
        finish[key] = end
        if end > best:
            best = end
    return best


#: Why a run is priced edge by edge: the replay and the longest chain do not read the same tasks.
UNSOUND = "a cycle or a negative duration, which the replay and the longest chain read apart"


def _task_order(tasks):
    """`(order, deps, dur, keys_of, sound)`: tasks dependencies first, their dependencies, durations, keys per element.

    `sound` when no dependency cycles and no duration is negative; neither reader waits for a task it does not hold.
    """
    keys = {str(t.task_key): t for t in tasks}
    deps = {k: [d for d in map(str, t.dependencies) if d in keys] for k, t in keys.items()}
    waiting = {k: len(v) for k, v in deps.items()}
    after: dict[str, list[str]] = {}
    for k, ds in deps.items():
        for d in ds:
            after.setdefault(d, []).append(k)
    ready = sorted(k for k, n in waiting.items() if not n)
    order = []
    while ready:
        k = ready.pop()
        order.append(k)
        for s in after.get(k, ()):
            waiting[s] -= 1
            if not waiting[s]:
                ready.append(s)
    keys_of: dict[str, set[str]] = {}
    for k, t in keys.items():
        keys_of.setdefault(t.task_key.element_uid, set()).add(k)
    dur = {k: t.finish_us - t.start_us for k, t in keys.items()}
    sound = len(order) == len(keys) and min(dur.values(), default=0) >= 0
    return order, deps, dur, keys_of, sound


#: UX-1401: replays one run spends on candidates, most promising first; the detail line names it when it binds.
PRICED_AT_MOST = 24


def _loads(replayer, keys, dur, capacities):
    """`({resource: (work, slots)}, {key: resources})` the replay gates on, or `None` where a task can never start."""
    held = {k: tuple(replayer._get_task_resources(k)) for k in keys}
    work: dict[str, list] = {}
    for k, resources in held.items():
        for resource in resources:
            slots = capacities.get(resource, 0)
            if slots < 1:
                return None, held
            work.setdefault(resource, [0, slots])[0] += dur[k]
    return {r: (w, s) for r, (w, s) in work.items()}, held


def _prefix_work(pre, keys_of, held, dur, loads) -> dict[str, list[int]]:
    """`{resource: sums}`: the work on `resource` of the first i elements in preorder, so a subtree's is a difference."""
    sums = {r: [0] * (len(pre) + 1) for r in loads}
    for i, v in enumerate(pre):
        for r, column in sums.items():
            column[i + 1] = column[i] + sum(dur[k] for k in keys_of.get(v, ()) if r in held[k])
    return sums


def proposals(graph, scheduler, unsound: Optional[str] = None) -> Optional[dict]:
    """The pruning edges priced by work removed alone (UX-1398), the top few over `PRUNING_SHARE_LINE`, most first.

    Best first by a sound bound - the baseline less the longer of the chain and the busiest resource's work per
    slot left - which only shrinks down the dominator tree, so a subtree whose bound falls under the line or the
    third row is never replayed; at most `PRICED_AT_MOST` are. A run where the bound may not hold - `unsound`
    names why, or `UNSOUND` - is priced most pruned elements first under the same cap.
    """
    from .floors.capacity import compute_default_capacities
    from .replay.scheduler import ReplayScheduler

    if graph is None or scheduler is None:
        return None
    run_context = scheduler.run_context
    gated = _gated(scheduler.tasks, gating_pairs(graph.dependencies), set())
    if not gated:
        return None
    found, parent, tree = _pruning(graph)
    capacities = compute_default_capacities(run_context)
    replayer = ReplayScheduler(list(gated), run_context)
    before = replayer.replay(capacities).makespan_us
    order, deps, dur, keys_of, sound = _task_order(gated)
    loads, held = _loads(replayer, list(dur), dur, capacities)
    if unsound is None and not (sound and loads is not None and before >= _longest(order, deps, dur)):
        unsound = UNSOUND
    at = {k: tree.tin[v] for v, ks in keys_of.items() if v in tree.tin for k in ks}
    below = _prefix_work(tree.pre, keys_of, held, dur, loads or {})

    def removed(p):
        return max(0, before - removed_only(gated, run_context, tree.members(p), capacities).makespan_us)

    def bound(p, chain):
        lo, hi = tree.span(p)
        busiest = max(((w - below[r][hi] + below[r][lo]) / s for r, (w, s) in (loads or {}).items()), default=0)
        return before - max(_longest(order, deps, dur, (at, lo, hi)) if chain else 0, busiest)

    if not before:
        searched, capped = {}, False
    elif unsound:
        ranked = sorted(found, key=lambda p: (-tree.size[p], found[p]))
        searched, capped = {p: removed(p) for p in ranked[:PRICED_AT_MOST]}, len(ranked) > PRICED_AT_MOST
    else:
        searched, capped = _best_first(found, parent, before, removed, bound)
    rows = [
        {"edge": list(found[p]), "removed_us": int(r), "share": r / before, "pruned": tree.size[p]}
        for p, r in searched.items()
        if r / before > PRUNING_SHARE_LINE
    ]
    rows.sort(key=lambda row: (-row["removed_us"], row["edge"]))
    return {
        "baseline_makespan_us": int(before),
        "candidate_edges": len(found),
        "priced_edges": len(searched),
        "priced_every_edge": unsound,
        "replay_cap": PRICED_AT_MOST if capped else None,
        "share_line": PRUNING_SHARE_LINE,
        "edges": rows[:PROPOSALS_SHOWN],
        **({"ranked": rows} if len(rows) > PROPOSALS_SHOWN else {}),  # a read top row gives way to the next unread one
    }


def _best_first(found, parent, before, removed, bound) -> tuple[dict, bool]:
    """`({P: removed}, capped)` for the candidates no bound under the line or the third row skipped, `PRICED_AT_MOST` at most.

    A bound equal to the third row is still replayed, so a tie is ordered by name as the exhaustive pricing orders it.
    `bound(p, False)` skips the longest chain: a looser bound, refined only when it reaches the top.
    """
    import heapq

    children: dict[Optional[str], list[str]] = {}
    for p in sorted(found):
        children.setdefault(parent[p], []).append(p)
    heap, priced = [(-bound(p, False), found[p], p, False) for p in children.get(None, ())], {}
    heapq.heapify(heap)
    while heap:
        most, edge, p, exact = heapq.heappop(heap)
        over = sorted((r for r in priced.values() if r / before > PRUNING_SHARE_LINE), reverse=True)
        floor = over[PROPOSALS_SHOWN - 1] if len(over) >= PROPOSALS_SHOWN else 0
        if -most < PRUNING_SHARE_LINE * before or -most < floor:
            break
        if not exact:
            heapq.heappush(heap, (-bound(p, True), edge, p, True))
            continue
        if len(priced) >= PRICED_AT_MOST:
            return priced, True
        priced[p] = removed(p)
        for child in children.get(p, ()):
            heapq.heappush(heap, (-bound(child, False), found[child], child, False))
    return priced, False


def native_report_beside(run_dir, elements=()) -> Optional[dict]:
    """The Plane 2 report beside `run_dir`, read: the snapshot's `plane2.json`, else a published `native-report.json`.

    One over `plane2.VIEW_MAX_BYTES`, unreadable, not JSON, or not an object is not used, nor one that shares none
    of `elements`, the run's names (UX-1999): `{"plane2_refusal": sentence}`.
    """
    import json
    import os

    from . import run_store
    from .plane2 import VIEW_MAX_BYTES, other_build

    here = os.path.abspath(str(run_dir))
    path = run_store.sibling_plane2(here) or run_store.nearby_native_report(here)
    if not path:
        return None
    size = os.path.getsize(path)
    if size > VIEW_MAX_BYTES:
        return {
            "plane2_refusal": f"Plane 2 is {run_store.human_bytes(size)}, over the "
            f"{run_store.human_bytes(VIEW_MAX_BYTES)} the viewer parses, so it is not read here"
        }
    try:
        with open(path, encoding="utf-8") as handle:
            report = json.load(handle)
    except OSError as error:
        return {"plane2_refusal": f"Plane 2 could not be read: {error.strerror or error}"}
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        return {"plane2_refusal": f"Plane 2 is not valid JSON: {error}"}
    if not isinstance(report, dict):
        return {"plane2_refusal": f"Plane 2 is a JSON {type(report).__name__}, not an object, so it is not read here"}
    other = other_build(report, elements)
    return {"plane2_refusal": other.rstrip(".")} if other else report


def _standing(rows, chosen, selected) -> str:
    """How `chosen`'s duration stands among the critical path's rows, as far as the sentence may say."""
    others = [r for r in rows if r["element_uid"] != chosen["element_uid"]]
    mine = chosen["duration_us"]
    if all((r.get("duration_us") or 0) < mine for r in others):
        return "longest"
    free = [r.get("duration_us") or 0 for r in others if r["element_uid"] not in selected]
    if all(d < mine for d in free):
        return "longest-not-selected"
    return "tied" if all(d <= mine for d in free) else "on-path"


def _unlocked_by(result, graph, scheduler, edges, selected) -> Optional[dict]:
    """UX-3227: the same drop with the longest critical-path element not already `selected` instant too."""
    from .findings import path_elements_by_duration

    rows = (result.signals or {}).get("critical_path_detail") or []
    for row in path_elements_by_duration(result):
        element = row["element_uid"]
        if element in selected:
            continue
        fixed = [*selected, element]
        probe = project(graph, scheduler, edges, fixed)
        if not probe:
            return None
        kept = probe.get("kept_elements_us")
        return {
            "element": element,
            "element_us": int(row["duration_us"]),
            "standing": _standing(rows, row, selected),
            "before_us": probe["baseline_makespan_us"],
            "after_us": probe["makespan_after_us"],
            **({} if kept is None else {"kept_us": kept}),
        }
    return None


def _price_at_builders(document: dict, result, scheduler, dependencies) -> None:
    """UX-2841: on a capacity-bound run, the same selection replayed at the run's own builders."""
    from .findings import DIAGNOSIS_CAPACITY_BOUND, diagnose
    from .slot_saving import gated, replayed
    from .whatif import CONVENTION_AT_BUILDERS

    if document["projected"] and scheduler and diagnose(result)["diagnosis"] == DIAGNOSIS_CAPACITY_BOUND:
        at_builders = replayed(gated(scheduler, dependencies), document["selected"])
        if not at_builders:
            return
        document["projected"]["at_builders"] = at_builders
        document["convention"] = CONVENTION_AT_BUILDERS


#: UX-2193: the refusals that name nothing this run holds (`UX-3776`: nor asks for anything), against those that say why one has no price.
_UNRESOLVED = ("empty_selection", "unknown_element", "unknown_edge")


def unresolved(document: dict) -> bool:
    """Whether any part of the question named what this run does not hold; the rest may still be answered."""
    parts = (document, document.get("edges") or {}, document.get("split") or {}, document.get("left") or {})
    return any(refusal["check"] in _UNRESOLVED for part in parts for refusal in part.get("refusals") or ())


def answer_asked(analyzer, result, asked, native_report) -> dict:
    """UX-4664: a `whatif/v1` for `asked`, `(elements, edges, {kind of work: share left})`: with a share, the elements, or every
    one where none is named, get shorter rather than instant."""
    from . import work_kinds
    from .whatif import project as project_elements

    elements, raw_edges, left = asked
    if not left:
        return answer(analyzer, result, elements, raw_edges, native_report)
    document = project_elements(result, analyzer.graph, list(elements))
    edges = [tuple(edge) for edge in raw_edges]
    refused = [r for r in document["refusals"] if r["check"] != "empty_selection"]
    document.update(
        refusals=[*refused, *refusals(analyzer.graph, edges)], projected=None, convention=work_kinds.CONVENTION
    )
    document["left"] = work_kinds.answer(analyzer, native_report, left, document, edges)
    return document


def answer(analyzer, result, elements, raw_edges, native_report=None) -> dict:
    """A `whatif/v1` for `elements`, with its `edges` answer when edges are asked; edges alone are a question."""
    from .whatif import project as project_elements

    graph = analyzer.graph
    document = project_elements(result, graph, list(elements))
    _price_at_builders(
        document, result, getattr(analyzer, "replay_scheduler", None), getattr(graph, "dependencies", ())
    )
    if not raw_edges:
        return document
    edges = [tuple(edge) for edge in raw_edges]
    document["refusals"] = [r for r in document["refusals"] if r["check"] != "empty_selection"]
    edge_refusals = refusals(graph, edges)
    scheduler = getattr(analyzer, "replay_scheduler", None)
    projected = None
    if not edge_refusals and not document["refusals"] and scheduler is not None:
        projected = project(graph, scheduler, edges, document["selected"], native_report)
    if projected and projected["makespan_after_us"] == projected["baseline_makespan_us"]:
        unlocked = _unlocked_by(result, graph, scheduler, edges, document["selected"])
        if unlocked:
            projected["unlocked_by"] = unlocked
    document["edges"] = {
        "dropped": [list(edge) for edge in edges],
        "convention": CONVENTION,
        "refusals": edge_refusals,
        "projected": projected,
    }
    return document


def _share(us: int, before: int) -> str:
    """The change to the makespan that `us` saved is, signed; `us` negative where it ends later."""
    return f" ({-us / before:+.1%})" if before and us else ""


def _change(saved_us: int, saved: str = "less") -> str:
    """`3.0 s less` or `2.0 s longer`."""
    return f"{qty.duration(saved_us)} {saved}" if saved_us >= 0 else f"{qty.duration(-saved_us)} longer"


def _pruned_named(pruned: list) -> str:
    return pruned[0] if len(pruned) == 1 else f"the {len(pruned)} pruned elements"


#: UX-3227: what `_standing` lets the sentence say of the probed element.
_STANDING = {
    "longest": "the longest on the critical path",
    "longest-not-selected": "the longest on the critical path not already selected",
    "tied": "as long as any other on the critical path not already selected",
    "on-path": "on the critical path",
}


def _probe_kept(found: dict, pruned: list) -> str:
    """What the probe's figure owes to elements no longer built, and what it is with them still built."""
    if not pruned:
        return ""
    gone = f", with {_pruned_named(pruned)} no longer built"
    if "kept_us" not in found:
        return gone
    them = "it" if len(pruned) == 1 else "them"
    saved = found["before_us"] - found["kept_us"]
    worth = _change(saved) if saved else "nothing less"
    return (
        f"{gone}; with {them} still built (each edge moved to runtime-depends) it is "
        f"{qty.duration(found['kept_us'])}, {worth}"
    )


def _unlock_line(projected: dict, fixed: list) -> list[str]:
    """What a drop worth nothing is worth beside one more fix (UX-3227); silent where a line above shows a saving."""
    found = projected.get("unlocked_by")
    before = projected["baseline_makespan_us"]
    kept = projected.get("kept_elements_us")
    if not found or projected["removed_us"] or (kept is not None and kept < before):
        return []
    opening = "On top of the fixes above the drop saves nothing" if fixed else "Alone this saves nothing"
    opening += f". With {found['element']} ({qty.duration(found['element_us'])}, {_STANDING[found['standing']]})"
    saved = found["before_us"] - found["after_us"]
    if not saved:
        return [f"  {opening} instant too, the same drop still saves nothing."]
    return [
        f"  {opening} instant too, the same drop takes the build from {qty.duration(found['before_us'])} to "
        f"{qty.duration(found['after_us'])}, {_change(saved)}{_probe_kept(found, projected['pruned'])}."
    ]


def _together_line(projected: dict) -> list[str]:
    """The fixes and the drop as one change, against the run with neither (UX-3229)."""
    base, after = projected.get("unfixed_makespan_us"), projected["makespan_after_us"]
    if base is None:
        return []
    pruned = projected["pruned"]
    gone = f"; {_pruned_named(pruned)} {'is' if len(pruned) == 1 else 'are'} not built" if pruned else ""

    def said(to: int) -> str:
        return f"{qty.duration(base)} -> {qty.duration(to)}{_share(base - to, base)}, {_change(base - to, 'saved')}"

    kept = projected.get("kept_elements_us")
    if kept is None:
        return [f"  Together: {said(after)}{gone}."]
    return [
        f"  Together: {said(kept)}; as runtime edges, every element still built.",
        f"  Deleted instead: {said(after)}{gone}.",
    ]


def _moved_to(before: int, after: int) -> str:
    """`a -> b (-1.0%)`, and by how much where it ends later."""
    delta = before - after
    share = _share(delta, before) or (" (0.0%)" if before else "")
    return f"{qty.duration(before)} -> {qty.duration(after)}{share}" + (f", {_change(delta)}" if delta < 0 else "")


def _headline_lines(projected: dict, fixed: list, wall: Optional[int], runtime: list) -> list[str]:
    """The figure first: where the drop prunes and the edges can move to runtime, that one (UX-3422)."""
    before, after = projected["baseline_makespan_us"], projected["makespan_after_us"]
    with_fixes = " with the fixes above" if fixed else ""
    observed = f"; observed wall {qty.duration(wall)}" if wall else ""
    kept = projected.get("kept_elements_us")
    if kept is None:
        why = ""
        if runtime and projected["pruned"]:
            why = f"; no runtime figure, {', '.join(runtime)} {'is' if len(runtime) == 1 else 'are'} already declared runtime"
        return [f"  Replayed makespan{with_fixes}: {_moved_to(before, after)}{observed}{why}"]
    gone = len(projected["pruned"])
    later = f", {_change(before - after)}" if after > before else ""
    return [
        f"  As runtime edges{with_fixes}: {_moved_to(before, kept)}; "
        f"all {projected['elements_before']} elements still built{observed}",
        f"  Deleted outright: {qty.duration(before)} -> {qty.duration(after)}{later}, "
        f"and {plural(gone, 'element')} {'is' if gone == 1 else 'are'} no longer built",
    ]


def _split_lines(projected: dict, before: int) -> list[str]:
    """Work removed beside work moved, and what bounds the moved part."""
    from .floors.cpu import HEADROOM_ASSUMPTIONS

    removed, moved = projected["removed_us"], projected["moved_us"]
    lines = [f"  Work removed (pruned elements): {qty.duration(removed)}{_share(removed, before)}; "]
    lost = removed - (before - projected.get("makespan_after_us", before - removed - moved))
    if lost > 0:
        than = "with only those elements gone" if removed else "with the edges kept"
        lines[0] += f"work moved alongside: none saved, the replay ends {qty.duration(lost)} later than {than}"
        return lines
    lines[0] += f"work moved alongside: {qty.duration(moved)}{_share(moved, before)} replayed"
    if not moved:
        return lines
    bound, cores = projected["moved_bound_us"], projected["moved_bound_cores"]
    unmeasured = projected.get("moved_bound_unmeasured") or []
    overlap = projected.get("moved_bound_overlap") or []
    if bound is None and overlap:
        return [*lines, f"  The moved part is unbounded: heads {', '.join(overlap)} move into overlapping windows."]
    if bound is None and unmeasured:
        measured = projected.get("moved_bound_measured_us")
        return [
            *lines,
            f"  The moved part is unbounded: no CPU rate measured for head {', '.join(unmeasured)}."
            + (f" The measured heads alone fit at most {qty.duration(measured)}." if measured is not None else ""),
        ]
    if bound is None:
        why = projected.get("moved_bound_refusal") or (
            "no Plane 2 report beside this run" if cores else "no core count recorded"
        )
        return [*lines, f"  The moved part is unbounded by host capacity: {why}."]
    named = (
        f"{cores} physical cores"
        if projected["moved_bound_cores_source"] == "host_physical_cores"
        else f"{cores} logical cores (physical unknown)"
    )
    coverage = projected["cpu_coverage"]
    lines.append(
        f"  Moved part bounded by spare CPU: at most {qty.duration(bound)}{_share(bound, before)} on {named}"
        + (f", head {projected['moved_bound_head']}" if projected.get("moved_bound_head") else "")
        + f"; CPU attributed for {coverage['attributed']} of {coverage['builds']} builds, the rest at the "
        f"unresolved bucket's {coverage['unresolved_rate']:.2f} cores"
    )
    lines.extend(f"    assumes: {sentence}" for sentence in HEADROOM_ASSUMPTIONS.values())
    return lines


def render(document: dict, runtime=(), builds=None, cores=None) -> list[str]:
    """The edge answer as text, after the element answer when one was asked; `runtime` is the graph's runtime pairs, `builds` the declared build rate, `cores` the machine's."""
    from .whatif import render as render_elements

    if document.get("left"):
        from . import work_kinds

        return work_kinds.render(document)
    edges = document.get("edges")
    if edges is None:
        return render_elements(document, builds, cores)
    lines = render_elements(document, builds, cores) if document["selected"] else []
    named = ", ".join(f"{p} -> {s}" for p, s in edges["dropped"])
    lines.append(f"What if these edges were dropped: {named}")
    refused = edges["refusals"] + ([] if document["selected"] else document["refusals"])
    lines.extend(f"  Refused: {r['sentence']}" for r in refused)
    projected = edges["projected"]
    if projected:
        before = projected["baseline_makespan_us"]
        held = [f"{p} -> {s}" for p, s in edges["dropped"] if (p, s) in runtime]
        lines.extend(_headline_lines(projected, document["selected"], document.get("total_duration_us"), held))
        lines.extend(_split_lines(projected, before))
        pruned = projected["pruned"]
        lines.append(
            f"  Elements in the target's closure: {projected['elements_before']} -> {projected['elements_after']}"
            + (f"; pruned {len(pruned)}: {', '.join(pruned)}" if pruned else "")
        )
        lines.extend(_unlock_line(projected, document["selected"]))
        lines.extend(_together_line(projected))
        lines.append(f"  {edges['convention']}")
    return lines
