"""UX-3414: a rebuild count is the elements whose cache key moves; `downstream` is what waits."""

import json
import pathlib
import random
import re
import shutil
import subprocess

import pytest

from bga import sources
from bga.blast import answer
from bga.cli import main
from bga.graph.edg import compute_rebuild_reach, compute_rekeyed
from bga.ingest.models import DependencyEdge, Element, Graph
from bga.junction_rollup import compute_by_junction
from bga.report.text import _format_blast_ranking

REPO = pathlib.Path(__file__).resolve().parents[2]
NONE_REBUILT = "No element's change rebuilds another."


def _graph(uids, edges, kinds=None):
    """`edges` are `(predecessor, successor, how)`: `build`, `runtime`, or `all` (both, BuildStream's default)."""
    return Graph(
        elements=[Element(uid=u, element_kind=(kinds or {}).get(u, "manual")) for u in uids],
        dependencies=[
            DependencyEdge(p, s, "runtime" if how == "runtime" else "build", also_runtime=how == "all")
            for p, s, how in edges
        ],
    )


def _keys(uids, edges, touched):
    """The key model: a key hashes its own source and the keys of its build dependencies and their runtime closure."""
    build = {u: [p for p, s, how in edges if s == u and how != "runtime"] for u in uids}
    runtime = {u: [p for p, s, how in edges if s == u and how != "build"] for u in uids}
    keys = {}
    for uid in uids:  # topological: every predecessor comes first
        scope, stack = set(), list(build[uid])
        while stack:
            dep = stack.pop()
            if dep not in scope:
                scope.add(dep)
                stack.extend(runtime[dep])
        keys[uid] = hash((uid, uid == touched, tuple((d, keys[d]) for d in sorted(scope))))
    return keys


def moved(uids, edges, touched):
    before, after = _keys(uids, edges, None), _keys(uids, edges, touched)
    return {u for u in uids if before[u] != after[u]}


def waiting(uids, edges, touched):
    """Every element downstream of `touched`, over every edge."""
    seen = {touched}
    for uid in uids:
        if any(s == uid and p in seen for p, s, _how in edges):
            seen.add(uid)
    return seen - {touched}


def random_dag(seed, hows=("build", "runtime", "all")):
    rng = random.Random(seed)
    uids = [f"{'j.bst:' if rng.random() < 0.3 else ''}e{i:02d}.bst" for i in range(rng.randint(2, 12))]
    density = rng.choice((0.1, 0.25, 0.5))
    edges = [(p, s, rng.choice(hows)) for j, s in enumerate(uids) for p in uids[:j] if rng.random() < density]
    return uids, edges


def depths(uids, edges, touched):
    """Each rebuilt element's depth: the fewest rebuilt elements on a path to it from the touched one."""
    rebuilt = moved(uids, edges, touched)
    best = {touched: 0}
    for uid in uids:
        for p, s, _how in edges:
            if s == uid and p in best:
                step = best[p] + (uid in rebuilt)
                best[uid] = min(step, best.get(uid, step))
    return {u: best[u] for u in rebuilt}


def test_a_blast_on_random_graphs_is_the_key_models():
    cut = bumps = 0
    for seed in range(1500):
        uids, edges = random_dag(seed)
        graph = _graph(uids, edges)
        want = {u: moved(uids, edges, u) for u in uids}
        rekeyed, reach = compute_rekeyed(graph), compute_rebuild_reach(graph)
        for touched in uids:
            got = answer(graph, {}, touched, None, None)
            assert set(got["blast_elements"]) == want[touched], (seed, touched, edges)
            assert set(rekeyed[touched]) | {touched} == set(reach[touched]) | {touched} == want[touched], (seed, edges)
            tree = got["blast_tree"]
            assert len(tree) == len(want[touched]), (seed, touched, edges)
            assert {r["element_uid"]: r["depth"] for r in tree} == depths(uids, edges, touched), (seed, touched, edges)
            cut += any(p == touched and s not in want[touched] for p, s, _how in edges)
        behind = [u for u in uids if u.startswith("j.bst:")]
        if behind:
            [_top, row] = compute_by_junction(_graph(uids, edges), [], [])["rows"]
            assert row["bump_blast_elements"] == len(set().union(*(want[u] for u in behind))), (seed, edges)
            bumps += 1
        pair = uids[:2]
        inventory = {"elements": {u: [{"kind": "git", "identity": "r", "keying": "ref"}] for u in pair}}
        [shared] = sources.resource_blast(inventory, rekeyed, {})
        assert set(shared["blast_elements"]) == want[pair[0]] | want[pair[1]], (seed, edges)
    assert cut > 500 and bumps > 500, "the sweep reached too few of the shapes it is for"


def test_the_junction_bump_walks_the_graph_and_builds_no_closure():
    """The closure's decoded sets made the bump quadratic."""
    uids, edges = random_dag(7)
    graph = _graph([f"j.bst:{u.rpartition(':')[2]}" for u in uids], [])
    assert compute_by_junction(graph, [], [])["rows"]
    assert graph.reachability_closure_cache is None


def test_an_element_behind_a_runtime_only_one_is_still_drawn():
    edges = [("engine.bst", "net.bst", "runtime"), ("net.bst", "app.bst", "runtime"), ("app.bst", "all.bst", "all")]
    uids = ["engine.bst", "net.bst", "app.bst", "all.bst"]
    got = answer(_graph(uids, edges, {"all.bst": "stack"}), {}, "engine.bst", None, None)
    assert [(r["element_uid"], r["depth"]) for r in got["blast_tree"]] == [("engine.bst", 0), ("all.bst", 1)]
    assert got["blast_count"] == 2


def test_with_no_runtime_edge_every_element_downstream_rebuilds():
    for seed in range(50):
        uids, edges = random_dag(seed, hows=("build",))
        for touched in uids:
            got = answer(_graph(uids, edges), {}, touched, None, None)
            assert set(got["blast_elements"]) == {touched} | waiting(uids, edges, touched), (seed, touched)


# One graph for every published surface. `j.bst:lib.bst` has a runtime-only consumer, a build consumer
# over that runtime edge, `data.bst` is taken at runtime alone, and `lib` and `run` share one repository.
UIDS = ["tool.bst", "data.bst", "j.bst:lib.bst", "run.bst", "over.bst", "all.bst", "big.bst"]
EDGES = [
    ("tool.bst", "j.bst:lib.bst", "build"),
    ("j.bst:lib.bst", "run.bst", "runtime"),
    ("run.bst", "over.bst", "build"),
    ("j.bst:lib.bst", "all.bst", "runtime"),
    ("data.bst", "all.bst", "runtime"),
    ("j.bst:lib.bst", "big.bst", "build"),
]
REBUILT = {u: moved(UIDS, EDGES, u) - {u} for u in UIDS}


def test_a_junction_rebuilds_what_the_elements_behind_it_re_key():
    got = answer(_graph(UIDS, EDGES), {}, "j.bst", None, None)
    assert got["resolved_as"] == "junction"
    assert set(got["blast_elements"]) == {"j.bst:lib.bst"} | REBUILT["j.bst:lib.bst"]


def _write(run, uids, edges, kinds=None, shared=()):
    """A run that built every element of `uids`, one after another, the i-th for i+1 seconds."""
    run.mkdir()
    deps = [
        {"predecessor": p, "successor": s, "dependency_type": "runtime" if how == "runtime" else "build"}
        for p, s, how in edges
    ]
    spans = [
        {
            "task_key": f"{uid}|BUILD|BUILD|0",
            "ts_us": i * (i + 1) * 500_000,
            "dur_us": (i + 1) * 1_000_000,
            "resources": ["PROCESS"],
            "primary_resource": "PROCESS",
        }
        for i, uid in enumerate(uids)
    ]
    repo = {"kind": "git", "identity": "example.org/mono", "declared": "x", "keying": "ref", "staged_at": None}
    documents = {
        "run-context.json": {
            "trace_epsilon_us": 1000,
            "wall_start_us": 0,
            "wall_end_us": len(uids) * (len(uids) + 1) * 500_000,
            "max_jobs": 1,
            "resource_capacities": {"PROCESS": 1},
        },
        "graph.json": {
            "elements": [{"uid": u, "element_kind": (kinds or {}).get(u, "manual")} for u in uids],
            "dependencies": deps,
        },
        "trace.json": {"spans": spans, "phases": []},
    }
    if shared:
        documents["sources.json"] = {"schema": "sources/v1", "elements": {u: [repo] for u in shared}}
    for name, document in documents.items():
        (run / name).write_text(json.dumps(document))


def _analyzed(run, capsys, *form):
    assert main(["analyze", str(run), "--diagnostics", *form]) == 0
    return capsys.readouterr().out


def test_every_published_rebuild_count_is_the_key_models(tmp_path, capsys):
    assert REBUILT["j.bst:lib.bst"] == {"over.bst", "big.bst"}, "the fixture lost the shape it is here for"
    _write(tmp_path / "run", UIDS, EDGES, shared=("j.bst:lib.bst", "run.bst"))
    report = json.loads(_analyzed(tmp_path / "run", capsys, "--format", "json"))
    elements = report["elements"]
    counts = {u: len(s) for u, s in REBUILT.items()}
    waits = {u: len(waiting(UIDS, EDGES, u)) for u in UIDS}
    rows = elements["blast_radius"]
    assert elements["rebuild_count"] == counts
    assert elements["downstream_count"] == waits
    assert {u: row["rebuild_count"] for u, row in rows.items()} == counts
    assert {u: row["downstream_count"] for u, row in rows.items()} == waits
    built = {u: (i + 1) * 1_000_000 for i, u in enumerate(UIDS)}
    assert {u: row["weighted_duration_us"] for u, row in rows.items()} == {
        u: sum(built[v] for v in s) for u, s in REBUILT.items()
    }
    # The risk score and the leaf stay scheduling: `data.bst` re-keys nothing and `all.bst` waits on it.
    chain = {r["element_uid"] for r in report["critical_path_detail"]}
    assert {u: row["risk_score"] for u, row in rows.items()} == {u: waits[u] if u in chain else 0 for u in UIDS}
    assert any(rows[u]["risk_score"] != (counts[u] if u in chain else 0) for u in UIDS)
    assert {u for u, row in rows.items() if row["is_leaf"]} == {"over.bst", "all.bst", "big.bst"}
    assert all(counts[u] for u in elements["top_blast_radius"])

    [shared] = report["resource_blast"]["rows"]
    want = {"j.bst:lib.bst", "run.bst"} | REBUILT["j.bst:lib.bst"] | REBUILT["run.bst"]
    assert shared["blast_elements"] == sorted(want)

    bumps = {row["prefix"]: row["bump_blast_elements"] for row in report["by_junction"]["rows"]}
    assert bumps["j.bst"] == len({"j.bst:lib.bst"} | REBUILT["j.bst:lib.bst"])


def _chapter(document):
    """The page's own answer for the change chapter."""
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    module = json.dumps((REPO / "tests/viewer.mjs").as_uri())
    script = (
        f"const m = await import({module});"
        "const payload = JSON.parse(await new Response(process.stdin).text());"
        "console.log(m.CHAPTERS.find((c) => c.id === m.partElements.id).sections.includes('blast-tree')"
        " ? m.partElements.answer({ payload }) : null);"
    )
    done = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        input=json.dumps(document),
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return done.stdout.strip()


def test_where_no_change_rebuilds_another_it_is_said_once_and_nothing_ranks_zeros(tmp_path, capsys):
    uids = ["base.bst", "lib.bst", "app.bst", "none.bst"]
    edges = [("base.bst", "lib.bst", "runtime"), ("lib.bst", "app.bst", "runtime")]
    _write(tmp_path / "run", uids, edges, {"base.bst": "import", "none.bst": "stack"})
    text = _analyzed(tmp_path / "run", capsys)
    assert text.count(NONE_REBUILT) == 1, text
    assert "base.bst (2 downstream)" in text and "none.bst (0 downstream)" not in text, text
    for claim in ("rebuilds 0", "Max Blast Radius", "measured no durations", "on the widest change", "Widest blast"):
        assert claim not in text, (claim, text)

    document = json.loads(_analyzed(tmp_path / "run", capsys, "--format", "json"))
    elements = document["elements"]
    assert "top_blast_radius" not in elements and "blast_radius_ranked_by" not in elements
    assert "blast-radius-reach" not in {f["id"] for f in document["findings"]}
    assert "graph_shape" not in document["headline"]
    assert _chapter(document) == f"4 elements. {NONE_REBUILT}"


def test_a_rebuild_figure_says_rebuilds_and_downstream_is_what_waits(tmp_path, capsys):
    # `lib` rebuilds one element and four wait on it.
    uids = ["lib.bst", "app.bst", "plugin.bst", "host.bst", "ui.bst"]
    edges = [
        ("lib.bst", "app.bst", "build"),
        ("lib.bst", "plugin.bst", "runtime"),
        ("lib.bst", "host.bst", "runtime"),
        ("host.bst", "ui.bst", "runtime"),
    ]
    _write(tmp_path / "run", uids, edges)
    text = _analyzed(tmp_path / "run", capsys)
    assert "lib.bst (manual): rebuilds 1 other element, " in text, text
    assert "Max Blast Radius: rebuilds 1 other element\n" in text, text
    assert not re.search(r"rebuilds 1 elements|\b1 downstream elements|\b1 others\b", text), text
    assert not re.search(r"downstream[^\n]*of rebuilding|Max Blast Radius: \d+ downstream", text), text
    document = json.loads(_analyzed(tmp_path / "run", capsys, "--format", "json"))
    found = {f["id"]: " ".join([f["title"], *f["detail"]]) for f in document["findings"]}
    ranked = found.get("blast-radius-ranking")
    reach = found.get("blast-radius-reach")
    assert ranked or reach, found
    if ranked:
        assert "lib.bst (4 downstream elements" in ranked and "host.bst (1 downstream element" in ranked, ranked
    if reach:
        assert "lib.bst (rebuilds 1 other)" in reach and "1 other element rebuilds" in reach, reach
    assert "A change to lib.bst rebuilds 1 other, the most" in _chapter(document)


def test_the_two_findings_keep_their_own_numbers():
    """The shorten-first ranking is about who waits, the reach finding about what a change rebuilds."""
    from bga import findings

    class Result:
        downstream_ranking = ["lib.bst", "host.bst"]
        signals = {
            "top_blast_radius": ["lib.bst"],
            "blast_radius": {
                "lib.bst": {"downstream_count": 4, "rebuild_count": 1},
                "host.bst": {"downstream_count": 1, "rebuild_count": 0},
            },
        }
        run_instance = None

    [ranked] = findings._ranking_findings(Result(), chain_bound=False)
    assert ranked["title"] == "Elements most worth optimizing first, by downstream reach"
    assert "lib.bst (4 downstream elements" in ranked["detail"][0], ranked["detail"]
    assert "(1 downstream element" in ranked["detail"][1], ranked["detail"]
    assert "1 downstream elements" not in " ".join(ranked["detail"])
    [reach] = findings._ranking_findings(Result(), chain_bound=True)
    assert reach["title"] == "1 other element rebuilds on the widest change, structural and foundation elements aside"
    assert reach["elements"] == ["lib.bst"] and "lib.bst (rebuilds 1 other)" in reach["detail"][0]


def test_a_run_with_durations_is_never_said_to_have_measured_none():
    signals = {
        "top_blast_radius": ["lib.bst"],
        "blast_radius": {"lib.bst": {"rebuild_count": 1, "weighted_duration_us": 0}},
        "blast_radius_ranked_by": "element-count",
        "element_durations": {"lib.bst": 5_000_000},
    }
    text = "\n".join(_format_blast_ranking(signals))
    assert "measured no durations" not in text and "none of those rebuilt has a measured duration" in text, text
    del signals["element_durations"]
    assert "this run measured no durations" in "\n".join(_format_blast_ranking(signals))


@pytest.mark.parametrize(
    ("p50", "p90", "said"),
    [
        (1, 1, "rebuild 1 other or fewer when changed; the widest change rebuilds 10 others."),
        (0, 0, "rebuild nothing when changed; the widest change rebuilds 10 others."),
        (1, 3, "rebuild 1 other or fewer when changed; the top tenth rebuild 3 others or more, up to 10."),
    ],
)
def test_the_top_tenth_is_said_where_it_differs_from_the_half(p50, p90, said):
    from types import SimpleNamespace

    from bga import findings

    shape = {"n": 11, "deciles": {"p50": p50, "p90": p90}, "max": 10, "is_flat": False}
    assert said in findings._graph_shape(SimpleNamespace(signals={}, rebuild_distribution=shape))
