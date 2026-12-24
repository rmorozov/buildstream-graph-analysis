"""UX-1803: what if an element were split into its interface and its implementation - `bga whatif --split ELEMENT`.

A new element holds what `ELEMENT`'s interface-only consumers read (UX-1802), and they build against it alone.
Two prices follow: the builds a change to `ELEMENT` re-keys, and the run replayed over the split graph. What the
capture cannot say is an assumption published with the answer: the new element's build time, how often a change
touches the interface too, and that it waits for nothing.
"""

import posixpath
from dataclasses import replace
from typing import Optional

from . import shown as qty
from .ingest.models import DependencyEdge, Element, Graph, TaskKind
from .plural import named_some, plural

DEFAULTS = {"interface_duration_us": 1_000_000, "interface_rate": 1.0}
CONVENTION = (
    "The direct consumers whose build read only headers and .pc files depend on a new element that holds those files; the "
    "others are left as they are. Prices are this run's measured durations over its own graph. A question for the "
    "recipe author, not a verdict: whether the interface can be staged without building the rest is theirs to know."
)
_NAMED = 10
_IMPLEMENTATION = {  # the classes past the interface, as a sentence counts them
    "shared_library_linked": ("shared library linked", "shared libraries linked"),
    "static_library_linked": ("static library linked", "static libraries linked"),
    "executable_run": ("executable run", "executables run"),
    "other": ("other file", None),
}


def _refusal(check: str, elements: list, sentence: str) -> dict:
    return {"check": check, "elements": elements, "sentence": sentence}


def _reads(native_report, element: str) -> tuple[Optional[dict], str]:
    """`{consumer: its used row}` for `element`, or why the capture cannot say who read what."""
    if native_report is None:
        return None, "This run has no Plane 2 report beside it, so nothing says what each consumer read."
    if native_report.get("plane2_refusal"):
        return None, f"{native_report['plane2_refusal']}."
    verdict = native_report.get("declared_vs_used")
    used = verdict.get("used") if isinstance(verdict, dict) and verdict.get("available") else None
    if not isinstance(used, list):
        return None, "This capture recorded no opened files: capture with `bga snapshot --trace-opens`."
    rows = {
        row["element"]: row
        for row in used
        if isinstance(row, dict) and row.get("dependency") == element and isinstance(row.get("element"), str)
    }
    if any(not isinstance(row.get("opened_by_class"), dict) for row in rows.values()):
        return None, "This capture is older than the classes of opened files: capture again with this bga."
    return rows, ""


def _refusals(graph, durations: dict, element: str, runtime_deps) -> list[dict]:
    from .edge_whatif import closure
    from .whatif import did_you_mean

    known = {e.uid for e in graph.elements}
    for name in (element, *runtime_deps):
        if name not in known:
            near = did_you_mean(name, known)
            hint = f" Did you mean {', '.join(near)}?" if near else ""
            return [_refusal("unknown_element", [name], f"This run's graph has no {name}.{hint}")]
    out = []
    if element not in durations:
        out.append(
            _refusal("not_built", [element], f"This run did not build {element}, so a change to it has no price here.")
        )
    for name in runtime_deps:
        if element in closure(graph.dependencies, {name}):
            how = "is the element being split" if name == element else f"itself needs {element}"
            out.append(
                _refusal(
                    "interface_needs_implementation",
                    [element, name],
                    f"The interface would need {name} at run time, which {how}: every consumer would be re-keyed by "
                    f"a change to {element} as it is today, so the split would save nothing.",
                )
            )
    return out


def _unread(native_report, element: str) -> dict[str, str]:
    """Why each consumer with no `used` row has none."""
    verdict = native_report["declared_vs_used"]
    out = {}
    for row in verdict.get("uncovered_elements") or []:
        out[row["element"]] = f"its reads are not known: {row['reason']}"
    for row in verdict.get("unused_candidates") or []:
        if row["dependency"] == element:
            out[row["element"]] = "it opened no file of it: --drop-edge asks about that"
    return out


def _why_it_stays(row: Optional[dict], unread: Optional[str]) -> str:
    if row is None:
        return unread or "the capture has no read of it"
    if row.get("interface_doubt"):
        return str(row["interface_doubt"])
    read = row["opened_by_class"]
    named = ", ".join(plural(read[name], *noun) for name, noun in _IMPLEMENTATION.items() if read.get(name))
    return f"it read more than the interface: {named}" if named else "it read no header or .pc file"


def _through_stacks(graph, element: str) -> tuple[set, dict[str, str]]:
    """The stacks that pass `element` on, and `{consumer: the stack it takes it from}`."""
    stacks = {e.uid for e in graph.elements if e.element_kind == "stack"}
    passing, reached = {element}, {}
    while True:
        more = {d.successor for d in graph.dependencies if d.predecessor in passing and d.successor in stacks} - passing
        if not more:
            break
        passing |= more
    for d in graph.dependencies:
        if d.predecessor in passing - {element} and d.successor not in stacks and d.dependency_type != "runtime":
            reached[d.successor] = min(d.predecessor, reached.get(d.successor, d.predecessor))
    return passing - {element}, reached


def _kept(graph, element: str, why: dict[str, str]) -> list[dict]:
    """`why` per direct consumer that stays, with what a stack hides of the others."""
    stacks, through = _through_stacks(graph, element)
    why |= dict.fromkeys(set(why) & stacks, "a stack: it reads nothing and passes it on")
    direct = {d.successor for d in graph.dependencies if d.predecessor == element and d.dependency_type != "runtime"}
    why |= {
        name: f"it takes it through {stack}, and a capture does not say what is read of a stack's parts"
        for name, stack in through.items()
        if name not in direct
    }
    return [{"element": name, "why": why[name]} for name in sorted(why)]


def _interface_name(element: str, known) -> str:
    stem, extension = posixpath.splitext(element)
    name, n = f"{stem}-abi{extension}", 2
    while name in known:
        name, n = f"{stem}-abi{n}{extension}", n + 1
    return name


def _rewritten(dependencies, element: str, interface: str, moved: set, runtime_deps) -> list:
    """The edges after the split. A moved consumer keeps the run-time half of its edge, unless none was recorded."""
    out = [DependencyEdge(name, interface, "runtime") for name in runtime_deps]
    for d in dependencies:
        if d.predecessor != element or d.successor not in moved or d.dependency_type == "runtime":
            out.append(d)
            continue
        out.append(DependencyEdge(interface, d.successor, "build", also_runtime=False))
        if d.also_runtime is not False:
            out.append(replace(d, dependency_type="runtime", also_runtime=None))
    return out


def _rebuilt(graph, hit: set) -> set[str]:
    """Everything a change to every one of `hit` builds again, themselves included."""
    from .graph.edg import compute_rekeyed

    rekeyed = compute_rekeyed(graph)
    return hit.union(*(rekeyed[name] for name in hit))


def _rebuild_cost(graph, split, durations: dict, block: dict) -> dict:
    """What one change to `element` builds again: today, and after the split where it spares the interface or not."""
    element, interface, rate = block["element"], block["interface"], block["assumed"]["interface_rate"]
    today = _rebuilt(graph, {element})
    implementation, both = _rebuilt(split, {element}), _rebuilt(split, {element, interface})

    def price(names) -> int:
        return sum(durations.get(name, 0) for name in names)

    alone, whole = price(implementation), price(both)
    out = {
        "today_us": price(today),
        "implementation_only_us": alone,
        "interface_too_us": whole,
        "expected_us": round(alone + rate * (whole - alone)),
        "unpriced": sorted(today - set(durations)),
        "rebuilt_today": len(today),
        "rebuilt_implementation_only": len(implementation),
    }
    if whole > alone:
        out["break_even_rate"] = (out["today_us"] - alone) / (whole - alone)
    return out


def _replayed(graph, split, scheduler, block: dict) -> dict:
    """The critical path, and the replay at the run's own capacities, before and after."""
    from .edge_whatif import gated_between, longest_chain
    from .floors.capacity import compute_default_capacities
    from .replay.scheduler import ReplayScheduler

    element, duration_us = block["element"], block["assumed"]["interface_duration_us"]
    template = next(
        t for t in scheduler.tasks if t.task_key.element_uid == element and t.task_key.task_kind == TaskKind.BUILD
    )
    start = template.start_us
    added = replace(
        template,
        task_key=replace(template.task_key, element_uid=block["interface"]),
        ready_us=start,
        finish_us=start + duration_us,
        dependencies=[],
    )
    before, after = gated_between(scheduler.tasks, graph.dependencies, split.dependencies, added=[added])
    capacities = compute_default_capacities(scheduler.run_context)
    replayed = [
        ReplayScheduler(tasks, scheduler.run_context).replay(capacities).makespan_us for tasks in (before, after)
    ]
    return {
        "critical_path_before_us": longest_chain(before),
        "critical_path_after_us": longest_chain(after),
        "makespan_before_us": int(replayed[0]),
        "makespan_after_us": int(replayed[1]),
    }


def _at_run_time(d: DependencyEdge) -> bool:
    return d.dependency_type == "runtime" or d.also_runtime is True


def answer(analyzer, native_report, element: str, given: Optional[dict] = None) -> dict:
    """The `split` block of a `whatif/v1`; `given` holds the figures of `assumed` somebody gave."""
    from .edge_whatif import build_durations

    graph, scheduler = analyzer.graph, getattr(analyzer, "replay_scheduler", None)
    tasks = scheduler.tasks if scheduler is not None else []
    durations = build_durations(tasks)
    interface = _interface_name(element, {e.uid for e in graph.elements})
    given = {name: value for name, value in (given or {}).items() if value is not None}
    runtime_deps = sorted(set(given.pop("interface_runtime_deps", ())))
    block: dict = {
        "element": element,
        "interface": interface,
        "convention": CONVENTION,
        "assumed": {
            **DEFAULTS,
            **given,
            "interface_runtime_deps": runtime_deps,
            "defaults": [name for name in DEFAULTS if name not in given],
            "element_runtime_deps": sorted(
                {d.predecessor for d in graph.dependencies if d.successor == element and _at_run_time(d)}
                - set(runtime_deps)
            ),
        },
        "refusals": _refusals(graph, durations, element, runtime_deps),
        "moved": [],
        "kept": [],
        "projected": None,
    }
    if block["refusals"]:
        return block
    rows, reason = _reads(native_report, element)
    if rows is None:
        block["refusals"].append(_refusal("no_read_classes", [element], reason))
        return block
    consumers = {d.successor for d in graph.dependencies if d.predecessor == element and d.dependency_type != "runtime"}
    unfinished = {
        t.task_key.element_uid: f"its build ended in {t.status}, so not all it reads was seen"
        for t in tasks
        if t.task_key.task_kind == TaskKind.BUILD and t.status not in (None, "SUCCESS")
    }
    moved = {name for name in consumers - set(unfinished) if name in rows and rows[name].get("interface_only") is True}
    block["moved"] = sorted(moved)
    unread = _unread(native_report, element)
    stays = {
        name: unfinished.get(name) or _why_it_stays(rows.get(name), unread.get(name)) for name in consumers - moved
    }
    block["kept"] = _kept(graph, element, stays)
    if not moved:
        return block
    split = Graph(
        elements=[*graph.elements, Element(uid=interface)],
        dependencies=_rewritten(graph.dependencies, element, interface, moved, runtime_deps),
    )
    durations[interface] = block["assumed"]["interface_duration_us"]
    cost = _rebuild_cost(graph, split, durations, block)
    block["projected"] = {
        "rebuild": cost,
        "still_rekeyed": sorted(moved & _rebuilt(split, {element})),
        "runtime_half_assumed": sorted(
            d.successor
            for d in graph.dependencies
            if d.predecessor == element
            and d.successor in moved
            and d.dependency_type != "runtime"
            and d.also_runtime is None
        ),
        **_replayed(graph, split, scheduler, block),
    }
    return block


def _named(names: list) -> str:
    return named_some(names, _NAMED)


def _percent(share: float) -> str:
    return f"{share * 100:.3g}%"


def _arrow(before_us: int, after_us: int) -> str:
    share = f" ({(after_us - before_us) / before_us:+.1%})" if before_us and after_us != before_us else ""
    return f"{qty.duration(before_us)} -> {qty.duration(after_us)}{share}"


def _assumed_lines(block: dict) -> list[str]:
    assumed, interface = block["assumed"], block["interface"]
    flag = {"interface_duration_us": " (--interface-duration sets it)", "interface_rate": " (--interface-rate sets it)"}
    said = {name: text if name in assumed["defaults"] else "" for name, text in flag.items()}
    waits = (
        f"needs {_named(assumed['interface_runtime_deps'])} at run time"
        if assumed["interface_runtime_deps"]
        else "waits for nothing"
    )
    own = assumed["element_runtime_deps"]
    needs = [
        f"  {block['element']} needs {_named(own)} at run time: name what its headers need with --interface-runtime-dep."
    ]
    return [
        f"  Assumed: {interface} builds in {qty.duration(assumed['interface_duration_us'])}"
        f"{said['interface_duration_us']} and {waits}; {_percent(assumed['interface_rate'])} of the changes to "
        f"{block['element']} touch its interface too{said['interface_rate']}.",
        *(needs if own else []),
    ]


def _rebuild_lines(block: dict) -> list[str]:
    element, cost = block["element"], block["projected"]["rebuild"]
    today = cost["today_us"]
    lines = [
        f"  Builds after a change to {element} that spares its interface: "
        f"{_arrow(today, cost['implementation_only_us'])}, "
        f"{cost['rebuilt_today']} -> {plural(cost['rebuilt_implementation_only'], 'element')}.",
        f"  After one that touches it: {_arrow(today, cost['interface_too_us'])}.",
        f"  Expected per change: {_arrow(today, cost['expected_us'])}.",
    ]
    pays = cost.get("break_even_rate", 1)
    if cost["implementation_only_us"] >= today:
        spared = cost["rebuilt_today"] - cost["rebuilt_implementation_only"]
        lines.append(
            f"  This run measured 0 ms for {plural(spared, 'element')} it spares, so it shows no saving."
            if spared
            else "  The split saves no rebuild at any rate."
        )
    elif pays >= 1:
        lines.append("  It pays at any rate.")
    else:
        lines.append(f"  It pays while fewer than {_percent(pays)} of the changes touch the interface.")
    if cost["unpriced"]:
        count = plural(len(cost["unpriced"]), "element")
        lines.append(f"  Not priced: {count} a change builds again and this run did not: {_named(cost['unpriced'])}.")
    return lines


def render(block: dict) -> list[str]:
    element, interface = block["element"], block["interface"]
    lines = [f"What if {element} were split, {interface} holding its headers and .pc files"]
    lines += [f"  Refused: {refusal['sentence']}" for refusal in block["refusals"]]
    if block["refusals"]:
        return lines
    moved, kept, projected = block["moved"], block["kept"], block["projected"]
    if not projected:
        lines.append(f"  No consumer would move: none is known to read only the interface of {element}.")
    else:
        lines.append(f"  Moves to {interface}: {plural(len(moved), 'consumer')}: {_named(moved)}")
    lines += [f"  Stays on {element}: {row['element']} ({row['why']})" for row in kept[:_NAMED]]
    if len(kept) > _NAMED:
        lines.append(f"  and {len(kept) - _NAMED} more stay (all in -f json)")
    if not projected:
        return lines
    if projected["still_rekeyed"]:
        lines.append(
            f"  Still built again by any change to {element}, which they need through another build dependency: "
            f"{_named(projected['still_rekeyed'])}"
        )
    lines += _rebuild_lines(block)
    lines.append(
        f"  This run's build: critical path {_arrow(projected['critical_path_before_us'], projected['critical_path_after_us'])}"
        f"; replayed at this run's builders {_arrow(projected['makespan_before_us'], projected['makespan_after_us'])}."
    )
    lines += _assumed_lines(block)
    if projected["runtime_half_assumed"]:
        lines.append(
            f"  This graph does not record whether {plural(len(projected['runtime_half_assumed']), 'moved consumer')} "
            f"{'needs' if len(projected['runtime_half_assumed']) == 1 else 'need'} {element} at run time too; it is "
            "taken to."
        )
    lines.append(f"  {block['convention']}")
    return lines
