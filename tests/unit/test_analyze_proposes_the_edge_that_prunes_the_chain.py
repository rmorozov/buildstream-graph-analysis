"""UX-1401: `analyze` proposes the build edges whose removal prunes the chain, priced by work removed alone.

`CHAIN` is s -> p -> x -> h -> t on four builders, `h` and `t` both targets, `x` also feeding `t`, `r` a runtime
dependency of `x`. `p -> x` prunes p and s (10.2 s of 31.2); `s -> p` prunes s (0.2 s, under the line);
`x -> h` only reorders - replayed it saves 10 s, but it prunes nothing, so it is never priced.
"""

import json

import pytest

from bga.cli import main

MS = 1000
CHAIN = {"s.bst": (0, 200), "p.bst": (200, 10_000), "x.bst": (10_200, 10_000), "h.bst": (20_200, 10_000)}
CHAIN |= {"t.bst": (30_200, 1_000), "r.bst": (0, 500)}
CHAIN_EDGES = [("s.bst", "p.bst"), ("p.bst", "x.bst"), ("x.bst", "h.bst"), ("x.bst", "t.bst"), ("h.bst", "t.bst")]
CHAIN_RUNTIME = [("r.bst", "x.bst")]
REORDER = {"x.bst": (0, 10_000), "h.bst": (10_000, 10_000), "t.bst": (20_000, 1_000)}
REORDER_EDGES = [("x.bst", "h.bst"), ("h.bst", "t.bst"), ("x.bst", "t.bst")]
# q has two consumers, u and w, both dominated by m: removing u -> m prunes u alone.
DIAMOND = {"q.bst": (0, 1_000), "u.bst": (1_000, 1_000), "w.bst": (1_000, 2_000), "m.bst": (3_000, 1_000)}
DIAMOND |= {"t.bst": (4_000, 1_000)}
DIAMOND_EDGES = [("q.bst", "u.bst"), ("q.bst", "w.bst"), ("u.bst", "m.bst"), ("w.bst", "m.bst"), ("m.bst", "t.bst")]
# A chain into the target L: z -> a removes 1.9%, a -> b exactly 2.0%, b -> L 2.15%.
LINE = {"z.bst": (0, 190), "a.bst": (190, 10), "b.bst": (200, 15), "c.bst": (215, 9_685), "L.bst": (9_900, 100)}
LINE_EDGES = [("z.bst", "a.bst"), ("a.bst", "b.bst"), ("b.bst", "c.bst"), ("c.bst", "L.bst")]
# One builder: o -> u removes 96.85%, s -> u 2.15%, p -> s 1.07% though its chain bound (2.15%) is over the line.
SERIAL = {"o.bst": (0, 9_685), "p.bst": (9_685, 107), "s.bst": (9_792, 108), "u.bst": (9_900, 50), "t.bst": (9_950, 50)}
SERIAL_EDGES = [("o.bst", "u.bst"), ("p.bst", "s.bst"), ("s.bst", "u.bst"), ("u.bst", "t.bst")]
# Two edges tie for third at 6 s; the one a bound ties with is found only after the third row is in.
TIE = {"e0.bst": (0, 4), "e1.bst": (4, 4), "e2.bst": (8, 2), "e3.bst": (4, 2), "e4.bst": (10, 2)}
TIE |= {"e5.bst": (12, 1), "e6.bst": (12, 4), "e7.bst": (13, 3), "e8.bst": (16, 1)}
TIE_EDGES = [("e0.bst", "e1.bst"), ("e1.bst", "e2.bst"), ("e0.bst", "e3.bst"), ("e0.bst", "e4.bst")]
TIE_EDGES += [("e2.bst", "e4.bst"), ("e4.bst", "e5.bst"), ("e4.bst", "e6.bst"), ("e1.bst", "e6.bst")]
TIE_EDGES += [("e5.bst", "e7.bst"), ("e7.bst", "e8.bst")]
# Starts before its dependencies finish: normalization drops e1 and e3, and what waited for them still runs (UX-2938).
VIOLATED = {"e0.bst": (2, 2), "e1.bst": (0, 2), "e2.bst": (9, 1), "e3.bst": (0, 4), "e4.bst": (7, 1)}
VIOLATED_EDGES = [("e0.bst", "e1.bst"), ("e0.bst", "e2.bst"), ("e2.bst", "e3.bst"), ("e3.bst", "e4.bst")]
VIOLATED_EDGES += [("e1.bst", "e4.bst")]
# One task dropped, e2, and the target waits for it and for a task that stays.
DANGLING = {"e0.bst": (0, 4), "e1.bst": (9, 2), "e2.bst": (0, 3), "e3.bst": (9, 2), "e4.bst": (11, 1)}
DANGLING_EDGES = [("e0.bst", "e1.bst"), ("e0.bst", "e2.bst"), ("e0.bst", "e3.bst"), ("e2.bst", "e4.bst")]
DANGLING_EDGES += [("e3.bst", "e4.bst")]
#: 200 one-second leaves into `t` on four builders: each removes 0.5%, and the busiest resource bounds every one under.
STAR = {f"l{k:03d}.bst": (k // 4 * 1_000, 1_000) for k in range(200)} | {"m.bst": (50_000, 500), "t.bst": (50_500, 500)}
STAR_EDGES = [(uid, "m.bst") for uid in STAR if uid not in ("m.bst", "t.bst")] + [("m.bst", "t.bst")]
#: 30 one-second leaves into `t` on one builder: each removes 3.2%, bounded exactly, so all 30 tie over the line.
QUEUE = {f"q{k:02d}.bst": (k * 1_000, 1_000) for k in range(30)} | {"m.bst": (30_000, 500), "t.bst": (30_500, 500)}
QUEUE_EDGES = [(uid, "m.bst") for uid in QUEUE if uid not in ("m.bst", "t.bst")] + [("m.bst", "t.bst")]
#: The target's only dependency `b` prunes the whole build; one level down, `a -> b` is a recipe question.
LONE = {"a.bst": (0, 1_000), "b.bst": (1_000, 1_000), "t.bst": (2_000, 1_000)}
LONE_EDGES = [("a.bst", "b.bst"), ("b.bst", "t.bst")]
#: With a second dependency `c` beside it, `b -> t` prunes a and b of the target's closure: a recipe question again.
BESIDE = LONE | {"c.bst": (0, 500)}
BESIDE_EDGES = [*LONE_EDGES, ("c.bst", "t.bst")]


def write_run(root, builds, edges, targets=("t.bst", "h.bst"), runtime=(), builders=4, unit=MS):
    run = root / "run"
    root.mkdir(parents=True, exist_ok=True)
    run.mkdir()
    elements = [{"uid": uid, "cache_key": None, "requested_target": uid in targets} for uid in builds]
    deps = [{"predecessor": p, "successor": s, "dependency_type": "build"} for p, s in edges]
    deps += [{"predecessor": p, "successor": s, "dependency_type": "runtime"} for p, s in runtime]
    (run / "graph.json").write_text(json.dumps({"elements": elements, "dependencies": deps}))
    spans = [
        {"task_key": f"{uid}|BUILD|BUILD|0", "ts_us": start * unit, "dur_us": dur * unit, "resources": ["PROCESS"]}
        for uid, (start, dur) in builds.items()
    ]
    (run / "trace.json").write_text(json.dumps({"spans": spans}))
    end = max(start + dur for start, dur in builds.values())
    context = {
        "trace_epsilon_us": 1000,
        "wall_clock": {"start_us": 0, "end_us": end * unit},
        "max_jobs": 4,
        "resource_capacities": {"PROCESS": builders},
    }
    (run / "run-context.json").write_text(json.dumps(context))
    return run


def analyzed(run):
    from bga.analyzer import BuildEfficiencyAnalyzer

    analyzer = BuildEfficiencyAnalyzer()
    analyzer.load(run)
    analyzer.analyze(run)
    return analyzer


def proposal(capsys, run):
    assert main(["analyze", str(run), "--format", "json"]) == 0
    found = [f for f in json.loads(capsys.readouterr().out)["findings"] if f["id"] == "pruning-edge"]
    return found[0] if found else None


def exhaustive(analyzer):
    """Every candidate replayed, over the line, most removed first and ties by edge: the order a bound must keep."""
    from bga.edge_whatif import PRUNING_SHARE_LINE, _gated, gating_pairs, pruning_edges, removed_only
    from bga.floors.capacity import compute_default_capacities
    from bga.replay.scheduler import ReplayScheduler

    graph, scheduler = analyzer.graph, analyzer.replay_scheduler
    gated = _gated(scheduler.tasks, gating_pairs(graph.dependencies), set())
    capacities = compute_default_capacities(scheduler.run_context)
    before = ReplayScheduler(list(gated), scheduler.run_context).replay(capacities).makespan_us
    rows = [
        (before - removed_only(gated, scheduler.run_context, pruned, capacities).makespan_us, list(edge))
        for edge, pruned in pruning_edges(graph).items()
    ]
    return sorted(((r, e) for r, e in rows if r / before > PRUNING_SHARE_LINE), key=lambda row: (-row[0], row[1]))[:3]


def listed(analyzer):
    return [(row["removed_us"], row["edge"]) for row in analyzer.analysis_result.pruning_edges["edges"]]


@pytest.mark.parametrize(
    "builds, edges, targets, runtime",
    [
        pytest.param(CHAIN, CHAIN_EDGES, ("t.bst", "h.bst"), CHAIN_RUNTIME, id="chain"),
        pytest.param(DIAMOND, DIAMOND_EDGES, ("t.bst",), (), id="two-consumers"),
    ],
)
def test_the_candidates_are_the_build_edges_whose_removal_shrinks_the_closure(
    tmp_path, builds, edges, targets, runtime
):
    from bga.edge_whatif import closure, pruning_edges

    graph = analyzed(write_run(tmp_path, builds, edges, targets, runtime)).graph
    roots = set(targets)
    inside = closure(graph.dependencies, roots)
    shrinks = {
        (p, s): inside - closure([d for d in graph.dependencies if (d.predecessor, d.successor) != (p, s)], roots)
        for p, s in [*edges, *runtime]
    }
    alone = {s for s in roots if [e[1] for e in edges].count(s) == 1}
    assert pruning_edges(graph) == {
        edge: pruned for edge, pruned in shrinks.items() if pruned and edge in edges and edge[1] not in alone
    }
    assert all(shrinks[edge] for edge in runtime), "the runtime edge must prune, or excluding it guards nothing"


def test_the_named_candidates(tmp_path):
    from bga.edge_whatif import pruning_edges

    chain = analyzed(write_run(tmp_path / "c", CHAIN, CHAIN_EDGES, runtime=CHAIN_RUNTIME)).graph
    assert pruning_edges(chain) == {("p.bst", "x.bst"): {"p.bst", "s.bst"}, ("s.bst", "p.bst"): {"s.bst"}}
    diamond = analyzed(write_run(tmp_path / "d", DIAMOND, DIAMOND_EDGES, ("t.bst",))).graph
    assert pruning_edges(diamond)[("u.bst", "m.bst")] == {"u.bst"}
    assert pruning_edges(diamond) == {("u.bst", "m.bst"): {"u.bst"}, ("w.bst", "m.bst"): {"w.bst"}}


def test_the_reorder_edge_saves_over_the_line_but_is_never_priced(tmp_path):
    from bga.edge_whatif import project

    analyzer = analyzed(write_run(tmp_path, CHAIN, CHAIN_EDGES, runtime=CHAIN_RUNTIME))
    reorder = project(analyzer.graph, analyzer.replay_scheduler, [("x.bst", "h.bst")])
    assert (reorder["saving_us"], reorder["removed_us"], reorder["pruned"]) == (10_000 * MS, 0, [])
    assert listed(analyzer) == [(10_200 * MS, ["p.bst", "x.bst"])]


def test_only_the_pruning_edge_over_the_line_is_proposed_with_its_command(tmp_path, capsys):
    run = write_run(tmp_path, CHAIN, CHAIN_EDGES, runtime=CHAIN_RUNTIME)
    finding = proposal(capsys, run)
    assert finding is not None and (finding["reader"], finding["severity"]) == ("graph-owner", "info")
    evidence = finding["evidence"]
    assert [(e["predecessor"], e["successor"]) for e in evidence["edges"]] == [("p.bst", "x.bst")]
    assert (evidence["edges"][0]["removed_us"], evidence["edges"][0]["pruned_count"]) == (10_200 * MS, 2)
    assert (evidence["baseline_makespan_us"], evidence["candidate_edges"]) == (31_200 * MS, 2)
    command = finding["step"]["command"]
    assert command.startswith("bga whatif --drop-edge p.bst x.bst "), command
    assert main(["analyze", str(run)]) == 0
    text = capsys.readouterr().out
    assert "That edge removes 10.2 s, prunes 2 elements" in text
    priced = [line for line in text.splitlines() if "removes " in line]
    assert len(priced) == 1 and "pulled in by one edge: p.bst → x.bst" in text, priced


def test_a_graph_of_reorders_alone_proposes_nothing(tmp_path, capsys):
    run = write_run(tmp_path, REORDER, REORDER_EDGES)
    assert proposal(capsys, run) is None
    assert analyzed(run).analysis_result.pruning_edges == {
        "baseline_makespan_us": 21_000 * MS,
        "candidate_edges": 0,
        "priced_edges": 0,
        "priced_every_edge": None,
        "replay_cap": None,
        "share_line": 0.02,
        "edges": [],
    }


def test_over_the_line_is_strictly_over_two_percent(tmp_path):
    """1.9% and exactly 2.0% are not listed; 2.15% is."""
    analyzer = analyzed(write_run(tmp_path, LINE, LINE_EDGES, ("L.bst",)))
    assert analyzer.analysis_result.pruning_edges["baseline_makespan_us"] == 10_000 * MS
    assert listed(analyzer) == [(215 * MS, ["b.bst", "c.bst"])] == exhaustive(analyzer)


def test_a_bound_over_the_line_is_not_a_removal_over_it(tmp_path):
    """On one builder `p -> s` removes 1.07%: its chain bounds it at 2.15%, the builder's work under; replayed, unlisted."""
    from bga.edge_whatif import proposals

    analyzer = analyzed(write_run(tmp_path, SERIAL, SERIAL_EDGES, ("t.bst",), builders=1))
    proposed = analyzer.analysis_result.pruning_edges
    assert (proposed["candidate_edges"], proposed["priced_edges"]) == (3, 2)
    assert (
        listed(analyzer) == [(9_685 * MS, ["o.bst", "u.bst"]), (215 * MS, ["s.bst", "u.bst"])] == exhaustive(analyzer)
    )
    asked = proposals(analyzer.graph, analyzer.replay_scheduler, "asked")
    assert asked["priced_edges"] == 3 and [(r["removed_us"], r["edge"]) for r in asked["edges"]] == listed(analyzer)


def test_a_tie_with_the_third_row_is_replayed_and_ordered_by_name(tmp_path):
    analyzer = analyzed(write_run(tmp_path, TIE, TIE_EDGES, ("e8.bst",), unit=1_000_000))
    assert listed(analyzer) == exhaustive(analyzer)
    assert listed(analyzer)[2] == (6_000_000, ["e1.bst", "e2.bst"])


@pytest.mark.parametrize(
    "builds, edges, candidates, removes",
    [
        pytest.param(
            VIOLATED,
            VIOLATED_EDGES,
            3,
            [(1_000_000, ["e2.bst", "e3.bst"]), (1_000_000, ["e3.bst", "e4.bst"])],
            id="two-dropped",
        ),
        pytest.param(DANGLING, DANGLING_EDGES, 2, [(1_000_000, ["e3.bst", "e4.bst"])], id="one-dropped"),
    ],
)
def test_a_dropped_task_leaves_the_bound_sound(tmp_path, builds, edges, candidates, removes):
    """The run says every edge is priced; the replay and the longest chain both pass over the dropped task (UX-2938)."""
    from bga.edge_whatif import proposals

    analyzer = analyzed(write_run(tmp_path, builds, edges, ("e4.bst",), unit=1_000_000))
    proposed = analyzer.analysis_result.pruning_edges
    assert proposed["priced_every_edge"] == "the trace has ordering violations"
    assert proposed["priced_edges"] == proposed["candidate_edges"] == candidates
    assert listed(analyzer) == exhaustive(analyzer) == removes
    alone = proposals(analyzer.graph, analyzer.replay_scheduler)
    assert alone["priced_every_edge"] is None and alone["priced_edges"] == candidates - 1
    assert [(row["removed_us"], row["edge"]) for row in alone["edges"]] == removes


@pytest.mark.parametrize(
    "deps, finish, sound",
    [
        pytest.param({"a": [], "b": ["a", "gone"]}, 1, True, id="dropped"),
        pytest.param({"a": ["b"], "b": ["a"]}, 1, False, id="cycle"),
        pytest.param({"a": [], "b": ["a"]}, -1, False, id="negative"),
    ],
)
def test_only_a_cycle_or_a_negative_duration_breaks_the_bound(deps, finish, sound):
    from types import SimpleNamespace

    from bga.edge_whatif import _task_order

    class Key(str):
        element_uid = "e.bst"

    tasks = [SimpleNamespace(task_key=Key(k), dependencies=ds, start_us=0, finish_us=finish) for k, ds in deps.items()]
    assert _task_order(tasks)[-1] is sound


def test_ordering_violations_alone_price_every_edge(tmp_path):
    """Each link starts 0.5 s before its dependency ends: the replay is sound, the bound would skip 8; none is skipped."""
    from bga.edge_whatif import proposals

    uids = [f"e{k:02d}.bst" for k in range(12)]
    builds = {uid: (k * 1_000 - (500 if k else 0), 1_000) for k, uid in enumerate(uids)}
    analyzer = analyzed(write_run(tmp_path, builds, list(zip(uids, uids[1:])), targets=(uids[-1],)))
    proposed = analyzer.analysis_result.pruning_edges
    assert (proposed["candidate_edges"], proposed["priced_edges"]) == (10, 10)
    assert proposed["priced_every_edge"] == "the trace has ordering violations"
    assert listed(analyzer) == exhaustive(analyzer)
    assert proposals(analyzer.graph, analyzer.replay_scheduler)["priced_edges"] == 3


def test_a_long_chain_replays_only_what_can_reach_the_top_three(tmp_path):
    """Every edge of a 60-link chain but the target's own prunes; the bound skips 55 replays, the answer is exhaustive."""
    uids = [f"e{k:02d}.bst" for k in range(60)]
    builds = {uid: (k * 1_000, 1_000) for k, uid in enumerate(uids)}
    analyzer = analyzed(write_run(tmp_path, builds, list(zip(uids, uids[1:])), targets=(uids[-1],)))
    proposed = analyzer.analysis_result.pruning_edges
    assert (proposed["candidate_edges"], proposed["priced_edges"]) == (58, 3)
    assert listed(analyzer) == exhaustive(analyzer)
    assert listed(analyzer)[0] == (58_000 * MS, ["e57.bst", "e58.bst"])


def counted(monkeypatch):
    import bga.edge_whatif as edge_whatif

    calls, real = [], edge_whatif.removed_only
    monkeypatch.setattr(edge_whatif, "removed_only", lambda *a, **k: calls.append(1) or real(*a, **k))
    return calls


def test_a_saturated_resource_bounds_every_candidate_without_a_replay(tmp_path, monkeypatch):
    """The longest chain left is 2 s of 51 for every leaf; only the builders' work per slot bounds them under."""
    calls = counted(monkeypatch)
    analyzer = analyzed(write_run(tmp_path, STAR, STAR_EDGES, ("t.bst",)))
    proposed = analyzer.analysis_result.pruning_edges
    assert (proposed["candidate_edges"], proposed["priced_edges"], len(calls)) == (200, 0, 0)
    assert proposed["edges"] == [] and proposed["replay_cap"] is None


def test_a_run_replays_at_most_the_cap_and_says_so(tmp_path, monkeypatch):
    """30 tied candidates the bound cannot skip replay 24; asked to price most pruned first, 200 replay 24."""
    from bga.edge_whatif import PRICED_AT_MOST, proposals

    calls = counted(monkeypatch)
    queue = analyzed(write_run(tmp_path / "q", QUEUE, QUEUE_EDGES, ("t.bst",), builders=1))
    proposed = queue.analysis_result.pruning_edges
    assert (proposed["candidate_edges"], proposed["priced_edges"], len(calls), proposed["replay_cap"]) == (
        30,
        24,
        24,
        24,
    )
    assert listed(queue) == [(1_000 * MS, [f"q0{k}.bst", "m.bst"]) for k in range(3)] == exhaustive(queue)
    star = analyzed(write_run(tmp_path / "s", STAR, STAR_EDGES, ("t.bst",)))
    calls.clear()
    proposed = proposals(star.graph, star.replay_scheduler, "asked")
    assert (proposed["priced_edges"], len(calls), proposed["replay_cap"]) == (PRICED_AT_MOST, 24, 24)


def test_the_cap_is_named_and_each_element_said_once(tmp_path, capsys):
    """`o -> u` and `s -> u` list on one builder: `u` is the successor above, each element named once outside the step."""
    from types import SimpleNamespace

    from bga.findings import _pruning_edge_findings

    finding = proposal(capsys, write_run(tmp_path, SERIAL, SERIAL_EDGES, ("t.bst",), builders=1))
    said = " ".join([finding["title"], *finding["detail"]])
    assert [said.count(uid) for uid in ("o.bst", "u.bst", "s.bst")] == [1, 1, 1], said
    assert "s.bst → the successor above: removes 215 ms (-2.1%), prunes 2 elements" in said, said
    assert finding["step"]["command"].startswith("bga whatif --drop-edge o.bst u.bst "), finding["step"]
    capped = SimpleNamespace(pruning_edges={**finding["evidence"], "edges": [], "share_line": 0.02, "replay_cap": 24})
    capped.pruning_edges["edges"] = [{"edge": ["o.bst", "t.bst"], "removed_us": 9, "share": 0.9, "pruned": 1}]
    capped.pruning_edges["priced_every_edge"] = None
    assert (
        "replayed; the rest bounded under 2.0% of the 10.0 s replay or the third row; at most 24 replays a run"
        in (_pruning_edge_findings(capped)[0]["detail"][-1])
    )


def test_the_targets_only_dependency_is_never_proposed(tmp_path):
    """`b -> t` would remove 2 s of 3 by removing the build; `a -> b`, the same shape one level down, lists."""
    from bga.edge_whatif import pruning_edges

    analyzer = analyzed(write_run(tmp_path / "lone", LONE, LONE_EDGES, ("t.bst",)))
    assert pruning_edges(analyzer.graph) == {("a.bst", "b.bst"): {"a.bst"}}
    assert listed(analyzer) == [(1_000 * MS, ["a.bst", "b.bst"])]
    beside = analyzed(write_run(tmp_path / "beside", BESIDE, BESIDE_EDGES, ("t.bst",)))
    assert listed(beside) == [(1_500 * MS, ["b.bst", "t.bst"]), (1_000 * MS, ["a.bst", "b.bst"])] == exhaustive(beside)


def test_a_deep_chain_holds_its_pruned_sets_in_linear_space():
    """A 2,048-link chain once stored 2,094,081 pruned-set members (172.5 MiB); its preorder stores 2,048."""
    import tracemalloc
    from types import SimpleNamespace as N

    from bga.edge_whatif import _pruning

    def peak(n):
        uids = [f"e{k:05d}.bst" for k in range(n)]
        graph = N(
            elements=[N(uid=u, requested_target=u == uids[-1]) for u in uids],
            dependencies=[N(predecessor=a, successor=b, dependency_type="build") for a, b in zip(uids, uids[1:])],
        )
        tracemalloc.start()
        try:
            found, _parent, tree = _pruning(graph)
            return tracemalloc.get_traced_memory()[1], found, tree
        finally:
            tracemalloc.stop()

    small, _found, _tree = peak(512)
    big, found, tree = peak(2_048)
    assert (len(found), len(tree.pre), tree.size["e02046.bst"]) == (2_046, 2_048, 2_047)
    assert big < 6 * small, f"4x the links took {big / small:.1f}x the memory ({small:,} -> {big:,} B)"


def with_plane2(tmp_path, capsys, **declared):
    run = write_run(tmp_path, CHAIN, CHAIN_EDGES, runtime=CHAIN_RUNTIME)
    plane2 = tmp_path / "plane2.json"
    plane2.write_text(json.dumps({"declared_vs_used": {"available": True, **declared}}))
    assert main(["analyze", str(run), "--plane2", str(plane2), "--format", "json"]) == 0
    found = [f for f in json.loads(capsys.readouterr().out)["findings"] if f["id"] == "pruning-edge"]
    return found[0] if found else None


READ_ROW = {"element": "x.bst", "dependency": "p.bst", "staged_files": 10, "opened_files": 3}


def test_an_edge_the_successor_read_is_not_a_question(tmp_path, capsys):
    assert with_plane2(tmp_path, capsys, used=[READ_ROW]) is None


@pytest.mark.parametrize(
    "declared",
    [
        {"unused_candidates": [{"element": "x.bst", "dependency": "p.bst"}]},
        {"used": [{**READ_ROW, "opened_files": 0}]},
        {"used": [{**READ_ROW, "element": "t.bst"}]},
        {},
    ],
    ids=["unread", "zero opens", "another edge", "no row"],
)
def test_an_edge_not_read_stays_a_question(tmp_path, capsys, declared):
    finding = with_plane2(tmp_path, capsys, **declared)
    assert finding is not None and finding["evidence"]["edges"][0]["predecessor"] == "p.bst", finding
    assert finding["evidence"]["read_edges"] == 0


def test_without_plane2_the_question_stays(tmp_path, capsys):
    finding = proposal(capsys, write_run(tmp_path, CHAIN, CHAIN_EDGES, runtime=CHAIN_RUNTIME))
    assert finding is not None and finding["evidence"]["read_edges"] == 0


def _rows(*edges):
    return [
        {"edge": list(edge), "removed_us": (9 - at) * MS, "share": 0.5 - at / 100, "pruned": 1}
        for at, edge in enumerate(edges)
    ]


def _pruning(edges, read):
    from types import SimpleNamespace

    from bga.findings import _pruning_edge_findings

    proposed = {"baseline_makespan_us": 20 * MS, "candidate_edges": len(edges), "priced_edges": len(edges)}
    rows = _rows(*edges)
    proposed |= {"edges": rows[:3], "share_line": 0.02} | ({"ranked": rows} if len(rows) > 3 else {})
    used = [{"element": s, "dependency": p, "staged_files": 5, "opened_files": 2} for p, s in read]
    result = SimpleNamespace(pruning_edges=proposed, plane2_report={"declared_vs_used": {"used": used}}, run_dir="run")
    return _pruning_edge_findings(result)


EDGES4 = [("a", "b"), ("c", "d"), ("e", "f"), ("g", "h")]


def test_one_read_edge_among_unread_ones_is_set_aside_and_counted():
    (finding,) = _pruning(EDGES4[:3], read=[("a", "b")])
    assert finding["evidence"]["read_edges"] == 1
    assert [(e["predecessor"], e["successor"]) for e in finding["evidence"]["edges"]] == EDGES4[1:3]
    assert "1 read edge set aside" in " ".join(finding["detail"])


def test_three_read_edges_do_not_hide_an_unread_fourth():
    (finding,) = _pruning(EDGES4, read=EDGES4[:3])
    assert [(e["predecessor"], e["successor"]) for e in finding["evidence"]["edges"]] == [EDGES4[3]]
    assert finding["evidence"]["read_edges"] == 3


def test_every_priced_edge_read_proposes_nothing():
    assert _pruning(EDGES4, read=EDGES4) == []
