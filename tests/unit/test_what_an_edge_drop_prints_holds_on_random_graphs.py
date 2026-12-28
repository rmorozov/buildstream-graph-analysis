"""UX-3222 / UX-3227: every figure `whatif`, `correlate` and `analyze` print for a drop, against a replay built here.

Seeded graphs of 2 to 7 elements on 1 to 3 builders, build and runtime edges, random fixes and drops. The
replay is the scheduler's; what each build waits on is derived again from the graph, not from `bga`.
"""

import json
import logging
import random
import re
from dataclasses import replace

from bga import cli, edge_whatif, findings, next_steps, slot_saving
from bga import shown as qty
from bga.analyzer import BuildEfficiencyAnalyzer
from bga.correlate import format_correlation, project_without_edges
from bga.floors.capacity import compute_default_capacities
from bga.replay.scheduler import ReplayScheduler

S = 1_000_000
SEEDS = 400
_TO = r"(.+?) -> (.+?)(?: \(([+-]?[\d.]+)%\))?(?:, (.+?) longer)?;"
REPLAYED = re.compile(r"Replayed makespan.*?: " + _TO)
MOVED = re.compile(r"As runtime edges.*?: " + _TO + r" all (\d+) elements still built")
AT_BUILDERS = re.compile(r"At this run's \d+ builders?: ([\d.]+)s -> ([\d.]+)s")
DELETED = re.compile(
    r"Deleted outright: (.+?) -> (.+?)(?:, (.+?) longer)?, and (\d+) elements? (?:is|are) no longer built"
)


def _gate(edges, uid):
    """What `uid`'s build waits on: its build dependencies and their runtime closure."""
    seen, stack = set(), [p for p, s, kind in edges if s == uid and kind != "runtime"]
    while stack:
        p = stack.pop()
        if p not in seen:
            seen.add(p)
            stack += [q for q, s, kind in edges if s == p and kind == "runtime"]
    return seen


def _closure(edges, roots):
    seen, stack = set(roots), list(roots)
    while stack:
        uid = stack.pop()
        for p, s, _kind in edges:
            if s == uid and p not in seen:
                seen.add(p)
                stack.append(p)
    return seen


def _capture(root, rng):
    """`(run directory, edges)` of one random graph, built in name order on its builders."""
    names = [f"e{i}.bst" for i in range(rng.randint(2, 7))]
    wired, runtime = rng.uniform(0.2, 0.7), rng.choice([0, 0, 0.15, 0.35])
    edges = [
        (names[i], name, "runtime" if rng.random() < runtime else "build")
        for j, name in enumerate(names)
        for i in range(j)
        if rng.random() < wired
    ]
    duration, free = {uid: rng.randint(1, 13) for uid in names}, [0] * rng.randint(1, 3)
    start: dict = {}
    for uid in names:
        slot = min(range(len(free)), key=free.__getitem__)
        start[uid] = max([free[slot], *(start[p] + duration[p] for p in _gate(edges, uid))])
        free[slot] = start[uid] + duration[uid]
    consumed = {p for p, _s, _kind in edges}
    run = root / "run"
    run.mkdir(parents=True)
    graph = {
        "elements": [{"uid": uid, "requested_target": uid not in consumed} for uid in names],
        "dependencies": [{"predecessor": p, "successor": s, "dependency_type": kind} for p, s, kind in edges],
    }
    spans = [
        {
            "task_key": f"{uid}|BUILD|BUILD|0",
            "ts_us": start[uid] * S,
            "dur_us": duration[uid] * S,
            "resources": ["PROCESS"],
        }
        for uid in names
    ]
    context = {
        "trace_epsilon_us": 1000,
        "max_jobs": 4,
        "resource_capacities": {"PROCESS": len(free)},
        "host_cpu_count": 4,
    }
    (run / "graph.json").write_text(json.dumps(graph))
    (run / "trace.json").write_text(json.dumps({"spans": spans}))
    (run / "run-context.json").write_text(
        json.dumps({**context, "wall_clock": {"start_us": 0, "end_us": max(free) * S}})
    )
    return run, edges


class _Direct:
    def __init__(self, edges, scheduler):
        self.edges, self.context = edges, scheduler.run_context
        self.tasks = {task.task_key.element_uid: task for task in scheduler.tasks}
        consumed = {p for p, _s, _kind in edges}
        self.roots = [uid for uid in self.tasks if uid not in consumed]

    def _run(self, waits, fixed=(), gone=()):
        tasks = [
            replace(
                task,
                dependencies=[str(self.tasks[p].task_key) for p in sorted(waits(uid)) if p not in gone],
                finish_us=task.start_us if uid in fixed else task.finish_us,
            )
            for uid, task in self.tasks.items()
            if uid not in gone
        ]
        return ReplayScheduler(tasks, self.context).replay(compute_default_capacities(self.context)).makespan_us

    def pruned(self, drop):
        rest = [edge for edge in self.edges if edge[:2] not in drop]
        return _closure(self.edges, self.roots) - _closure(rest, self.roots)

    def before(self, fixed=()):
        return self._run(lambda uid: _gate(self.edges, uid), fixed)

    def after(self, drop, fixed=()):
        rest = [edge for edge in self.edges if edge[:2] not in drop]
        return self._run(lambda uid: _gate(rest, uid), fixed, self.pruned(drop))

    def removed(self, drop, fixed=()):
        return self._run(lambda uid: _gate(self.edges, uid), fixed, self.pruned(drop))

    def moved_to_runtime(self, drop, fixed=()):
        moved = [(p, s, "runtime" if (p, s) in drop else kind) for p, s, kind in self.edges]
        return self._run(lambda uid: _gate(moved, uid), fixed)


def _kept(direct, drop, fixed, shown):
    """A kept figure is the moved-to-runtime replay, and never one for a dropped runtime edge."""
    build_only = all(kind != "runtime" for p, s, kind in direct.edges if (p, s) in drop)
    return build_only and shown == qty.duration(direct.moved_to_runtime(drop, fixed))


def _whatif_faults(direct, path, text, drop, fixed):
    f = qty.duration
    before, after, pruned = direct.before(fixed), direct.after(drop, fixed), direct.pruned(drop)
    removed = max(0, before - direct.removed(drop, fixed))
    moved = MOVED.search(text)
    if moved:
        head, deleted = moved, DELETED.search(text)
        if not (pruned and _kept(direct, drop, fixed, moved[2])) or moved[1] != f(before):
            yield "kept line"
        kept_us = direct.moved_to_runtime(drop, fixed)
        if moved[4] != (f(kept_us - before) if kept_us > before else None):
            yield "kept line longer"
        if float(moved[3] or 0) and (float(moved[3]) > 0) != (kept_us > before):
            yield "kept line sign"
        if (int(moved[5]), int(deleted[4])) != (len(direct.tasks), len(pruned)):
            yield "kept line counts"
        said = (deleted[1], deleted[2], deleted[3])
    else:
        head = REPLAYED.search(text)
        said = (head[1], head[2], head[4])
        if float(head[3] or 0) and (float(head[3]) > 0) != (after > before):
            yield "headline sign"
    if said != (f(before), f(after), f(after - before) if after > before else None):
        yield "headline"
    lost = re.search(r"the replay ends (.+?) later than with (only those|the edges)", text)
    if f"Work removed (pruned elements): {f(removed)}" not in text:
        yield "work removed"
    if lost and lost[1] != f(after - (before - removed)) or bool(lost) != (removed > before - after):
        yield "work lost"
    if "saves nothing." in text:
        yield from _unlock_faults(direct, path, text, drop, fixed)
    slots = AT_BUILDERS.search(text)
    if slots and slots.groups() != tuple(f"{us / S:.3f}" for us in (direct.before(), direct.before(fixed))):
        yield "at this run's builders"
    yield from _together_faults(direct, text, after, direct.moved_to_runtime(drop, fixed) if moved else None, pruned)


def _together_faults(direct, text, after, kept_us, pruned):
    """`--element`'s two lines: the runtime figure where it is printed, the deletion after it."""
    f, base = qty.duration, direct.before()
    tail = r" (.+?) -> (.+?)(?: \(([+-][\d.]+)%\))?, (.+?) (saved|longer)(; .*)?\.$"
    together, instead = (re.search(head + tail, text, re.M) for head in ("Together:", "Deleted instead:"))
    if bool(instead) != bool(together and kept_us is not None):
        yield "deleted instead"
    stated = [(together, after if kept_us is None else kept_us, kept_us is not None or bool(pruned))]
    for found, to, tailed in stated + [(instead, after, bool(pruned))]:
        if found:
            said = (found[1], found[2], found[4], found[5] == "saved", bool(found[6]))
            if said != (f(base), f(to), f(abs(base - to)), to <= base, tailed):
                yield "together"


def _unlock_faults(direct, path, text, drop, fixed):
    f = qty.duration
    pruned = direct.pruned(drop)
    if direct.after(drop, fixed) != direct.before(fixed) or direct.removed(drop, fixed) < direct.before(fixed):
        yield "saves nothing, beside a change"
    found = re.search(r"With (\S+) \((.+?), (.+?)\) instant too, the same drop (.*)", text)
    element, rows = found[1], {row["element_uid"]: row["duration_us"] for row in path}
    others = [d for uid, d in rows.items() if uid != element]
    free = [d for uid, d in rows.items() if uid != element and uid not in fixed]
    true_of = {
        "the longest on the critical path": all(d < rows[element] for d in others),
        "the longest on the critical path not already selected": all(d < rows[element] for d in free),
        "as long as any other on the critical path not already selected": all(d <= rows[element] for d in free),
        "on the critical path": True,
    }
    if found[2] != f(rows[element]) or not true_of[found[3]] or element in fixed:
        yield "probe standing"
    with_it = [*fixed, element]
    before, after = direct.before(with_it), direct.after(drop, with_it)
    if found[4].startswith("still saves nothing"):
        if before != after:
            yield "probe nothing"
        return
    said = re.match(r"takes the build from (.+?) to (.+?), (.+?) (less|longer)(?=, with|\.$)", found[4])
    if (said[1], said[2], said[3], said[4] == "less") != (f(before), f(after), f(abs(before - after)), after < before):
        yield "probe figures"
    if pruned and "no longer built" not in found[4]:
        yield "probe prunes silently"
    kept = re.search(r"still built \(.*?\) it is (.+?), ", found[4])
    if kept and not _kept(direct, drop, with_it, kept[1]):
        yield "probe kept"


def _correlate_faults(direct, analyzer, run, edges, result):
    f = qty.duration
    drop = set(edges)
    projection = project_without_edges(
        analyzer.normalized_tasks, analyzer.run_context, edges, analyzer.graph.dependencies
    )
    finding = {"edges": [list(edge) for edge in edges], "elements": sorted({u for e in edges for u in e})}
    joined = {"restructuring": [{**finding, "projection": projection}]}
    steps = next_steps.correlate_steps(joined, str(run), None, analyzer.graph, analyzer.replay_scheduler)
    coverage = {"joined_elements": 0, "plane1_elements": 0, "plane2_elements": 0, "plane1_only_with_impact": []}
    block = format_correlation(
        {
            **joined,
            "actionable": [],
            "coverage": coverage,
            "note": "-",
            "priced_edges": finding["edges"] if steps else [],
        }
    )
    before, after = direct.before(), direct.moved_to_runtime(drop)
    if after < before:
        said = f"finishes in {f(after)} against {f(before)}: {f(before - after)} less\n"
    elif after > before:
        said = f"finishes {f(after - before)} later, {f(after)} against {f(before)} — "
    else:
        said = "changes nothing"
    if said not in block:
        yield "block"
    if not steps:
        if projection["saving_us"] and "are in --format json" not in block and "is in --format json" not in block:
            yield "no step and no edges"
        return
    argv = steps[0]["argv"]
    dropped = [tuple(argv[i + 1 : i + 3]) for i, word in enumerate(argv) if word == "--drop-edge"]
    text = "\n".join(edge_whatif.render(edge_whatif.answer(analyzer, result, [], dropped)))
    first = MOVED.search(text) or REPLAYED.search(text)
    if (dropped, first[1], first[2]) != (edges, f(before), f(after)):
        yield "step"


def _analyze_faults(direct, run, edges, result):
    """`analyze`'s restructuring, over every build edge called never-read, and the step it may lead with."""
    f = qty.duration
    never = [{"dependency": p, "element": s} for p, s, kind in edges if kind != "runtime"]
    result.plane2_report = {"declared_vs_used": {"unused_candidates": never}}
    cli._attach_restructuring(result)
    for found in result.restructuring:
        drop = {tuple(edge) for edge in found["edges"]}
        projection = found["projection"]
        said = (projection["replayed_baseline_us"], projection["projected_us"])
        if said != (direct.before(), direct.moved_to_runtime(drop)):
            yield "analyze projection"
    lead = findings._larger_restructuring(result, [], str(run), [])
    if lead:
        drop = {tuple(edge) for edge in result.restructuring[0]["edges"]}
        before, after = direct.before(), direct.moved_to_runtime(drop)
        if (
            f" worth {f(before - after)}: " not in lead["reason"]
            or f"{f(before)} becomes {f(after)}." not in lead["reason"]
        ):
            yield "analyze lead"


def _faults(root, seed):
    rng = random.Random(seed)
    run, edges = _capture(root, rng)
    if not edges:
        return []
    analyzer = BuildEfficiencyAnalyzer()
    analyzer.load(run)
    result = analyzer.analyze(run)
    direct = _Direct(edges, analyzer.replay_scheduler)
    drop = rng.sample([edge[:2] for edge in edges], rng.randint(1, min(3, len(edges))))
    fixed = rng.sample(list(direct.tasks), rng.choice([0, 0, 1, 1, 2]))
    text = "\n".join(edge_whatif.render(edge_whatif.answer(analyzer, result, fixed, drop)))
    found = list(_whatif_faults(direct, result.signals["critical_path_detail"], text, set(drop), fixed))
    build = [edge[:2] for edge in edges if edge[2] != "runtime"]
    if build:
        cedges = sorted(rng.sample(build, rng.randint(1, len(build))))
        found += _correlate_faults(direct, analyzer, run, cedges, result)
        found += _analyze_faults(direct, run, edges, result)
    return found


def _seeded(root, seed):
    analyzer = BuildEfficiencyAnalyzer()
    run, _edges = _capture(root, random.Random(seed))
    analyzer.load(run)
    return analyzer, analyzer.analyze(run)


def test_one_page_starts_one_unchanged_run_once(tmp_path):
    """UX-3413: seven elements on 2 builders, where a runtime edge into e2 binds."""
    analyzer, result = _seeded(tmp_path, 14083)
    text = "\n".join(edge_whatif.render(edge_whatif.answer(analyzer, result, ["e3.bst"], [("e0.bst", "e5.bst")])))
    slots, together = AT_BUILDERS.search(text), re.search(r"Together: ([\d.]+) s ->", text)
    assert float(slots[1]) == float(together[1]) == 28, text


def test_a_replay_starts_no_build_before_what_it_waits_for(tmp_path):
    """UX-3413: e0 (12 s) -runtime-> e1 (4 s) -build-> e2 (1 s) on 2 builders ran for 13 s."""
    analyzer, result = _seeded(tmp_path, 274)
    dependencies = analyzer.graph.dependencies
    gated = slot_saving.gated(analyzer.replay_scheduler, dependencies)
    assert result.total_duration_us == slot_saving.replayed(gated, [])["baseline_makespan_us"] == 13 * S
    ranked = slot_saving.ranking(analyzer.replay_scheduler, dependencies, {})
    assert ranked["joint"]["baseline_makespan_us"] == 13 * S
    result.capacity_recommendation, result.slot_savings = {"pinned_elements": ["e0.bst"]}, {}
    cli._price_the_pinned(analyzer, result)
    assert result.slot_savings["pinned"]["baseline_makespan_us"] == 13 * S


def test_no_printed_figure_disagrees_with_a_replay(tmp_path):
    logging.disable(logging.CRITICAL)
    try:
        faults = {seed: found for seed in (*range(SEEDS), 14083) if (found := _faults(tmp_path / str(seed), seed))}
    finally:
        logging.disable(logging.NOTSET)
    assert faults == {}
