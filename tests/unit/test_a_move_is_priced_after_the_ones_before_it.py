"""`UX-1815`: `bga moves` ranks the changes to a graph, each priced over the graph the ones before it leave.

The oracle rebuilds a window the way BuildStream stages it, from the words of the rule: an element is built again when
something staged to build it came out different. It shares no code with the replay.
"""

import json
import random
from types import SimpleNamespace

import pytest

from bga import moves
from bga.churn import history
from bga.cli import main
from bga.graph.edg import compute_rekeyed
from bga.ingest.models import DependencyEdge, Element, Graph
from bga.move_replay import Replayer, State
from bga.moves import Asked, read, render
from bga.project_graph import ProjectError
from bga.rebuild_cost import _time
from tests import churn_project

INTERFACE_US = 7


def _element(body="", kind="manual"):
    return f"kind: {kind}\n{body}"


def _on(*names, how="build-depends"):
    return f"{how}:\n" + "".join(f"- {name}\n" for name in names)


#: `waist` feeds five elements; two chains of ties lead to it, one through `gate`.
FILES = {
    "project.conf": "name: moved\nmin-version: 2.0\nelement-path: elements\n",
    "include/tool.yml": "variables:\n  ref: '1'\n",
    "elements/tool.bst": _element("(@): include/tool.yml\n"),
    "elements/lone.bst": _element("(@): include/tool.yml\n"),
    "elements/waist.bst": _element(_on("tool.bst")),
    **{f"elements/on-waist-{i}.bst": _element(_on("waist.bst")) for i in range(5)},
    "elements/lib.bst": _element(),
    "elements/reads-lib.bst": _element(_on("lib.bst")),
    "elements/links-lib.bst": _element(_on("lib.bst", how="depends")),
    "elements/on-reader.bst": _element(_on("reads-lib.bst")),
    "elements/on-linker.bst": _element(_on("links-lib.bst")),
}
WHOLE = 2 * 8 + 3 * 5  # two changes of the include re-key 8 elements, three of lib.bst 5


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    made = churn_project.Repo(tmp_path_factory.mktemp("moves") / "repo")
    made.root.mkdir(parents=True)
    made.git("init", "-q", "-b", "main")
    made.commit("the project", **FILES)
    made.git("tag", "start")
    for path in ("include/tool.yml", "include/tool.yml", *["elements/lib.bst"] * 3):
        made.touch(path)
    return made


SECONDS = {
    "tool.bst": 1,
    "waist.bst": 4,
    **{f"on-waist-{i}.bst": 10 for i in range(5)},
    "lib.bst": 2,
    "reads-lib.bst": 30,
    "links-lib.bst": 20,
    "on-reader.bst": 3,
}


def _report(**more):
    used = [
        {"element": "reads-lib.bst", "dependency": "lib.bst", "interface_only": True},
        {"element": "links-lib.bst", "dependency": "lib.bst", "interface_only": False},
        {"element": "gone.bst", "dependency": "lib.bst", "interface_only": True},
    ]
    unread = [
        {"element": "waist.bst", "dependency": "tool.bst", "evidence": "0 of 9 files staged by tool.bst were opened"},
        {"element": "gone.bst", "dependency": "tool.bst"},
        {"element": "on-linker.bst", "dependency": "links-lib.bst"},  # this run did not build it
    ]
    return {"declared_vs_used": {"available": True, "used": used, "unused_candidates": unread}, **more}


def _run(tmp_path, report=None, seconds=None):
    run = churn_project.write_run(tmp_path / "snap" / "run", seconds or SECONDS)
    if report is not None:
        (run.parent / "plane2.json").write_text(json.dumps(report), encoding="utf-8")
    return str(run)


#: An edge to something edited more often is a tie as well, and pinning it spares what the split or the snapshot would.
PINNING_IS_DEAR = {"decouple": 10.0}


def _moves(repo, **asked):
    return read(str(repo.project), "start", asked=Asked(**asked))


def _named(rows):
    return [(row["move"], row["name"]) for row in rows]


def _evidence(document, move):
    return next(row for row in document["evidence"] if row["move"] == move)


class TestTwoMovesOnOneTie:
    """Giving tool.bst a copy of the include and dropping it from waist.bst spare the same builds."""

    def test_the_second_is_worth_next_to_nothing_after_the_first(self, repo, tmp_path):
        document = _moves(repo, run_dir=_run(tmp_path, _report()), by="builds")
        assert document["before"]["builds"] == WHOLE
        # The copy spares tool.bst itself too, so it is first: 7 of 8 builds, twice.
        first = document["moves"][0]
        assert (first["move"], first["name"], first["builds"]) == ("decouple", "include/tool.yml", 14)
        second = next(row for row in document["overtaken"] if row["move"] == "prune")
        assert second["name"] == "tool.bst -> waist.bst"
        assert (second["alone"]["builds"], second["builds"]) == (12, 0)

    def test_the_whole_is_what_the_moves_leave_and_no_sum(self, repo, tmp_path):
        document = _moves(repo, run_dir=_run(tmp_path, _report()), by="builds")
        assert document["after"]["builds"] == WHOLE - sum(row["builds"] for row in document["moves"])
        alone = sum(row["alone"]["builds"] for row in document["moves"] + document["overtaken"])
        assert alone > document["before"]["builds"] - document["after"]["builds"]
        assert "Worth it alone, and not after the moves above:" in render(document)
        assert "\n  prune: tool.bst -> waist.bst\n" in render(document)


class TestWhatACandidateNeeds:
    def test_a_split_moves_the_consumer_that_read_the_interface_alone(self, repo, tmp_path):
        document = _moves(repo, run_dir=_run(tmp_path, _report()), by="builds", costs=PINNING_IS_DEAR)
        split = next(row for row in document["moves"] if row["move"] == "split")
        assert (split["element"], split["elements"], split["builds"]) == ("lib.bst", ["reads-lib.bst"], 3 * 2)
        assert split["evidence"] == "1 consumer opened only its headers and .pc files; 1 other would stay on it"

    def test_a_split_whose_interface_moves_each_time_saves_nothing_and_costs_its_build(self, repo, tmp_path):
        run = _run(tmp_path, _report())
        half = _moves(repo, run_dir=run, by="builds", interface_rate=0.5, floor=0, costs=PINNING_IS_DEAR)
        # A change spares 2 builds, or touches the interface and adds its build: 0.5 x 2 - 0.5 x 1, three times.
        assert next(row for row in half["moves"] if row["move"] == "split")["builds"] == 1.5
        always = _moves(repo, run_dir=run, by="builds", interface_rate=1.0, floor=0)
        assert "split" not in [row["move"] for row in always["moves"] + always["below_floor"]]

    def test_what_the_checkout_or_the_run_does_not_have_is_no_candidate(self, repo, tmp_path):
        document = _moves(repo, run_dir=_run(tmp_path, _report()))
        assert (_evidence(document, "prune")["candidates"], _evidence(document, "prune")["elsewhere"]) == (1, 1)
        assert "prune: 1 candidate from the capture (1 more not in this checkout)" in render(document)

    @pytest.mark.parametrize(
        "bent",
        [
            {"cpu_time": "x", "compile_cost_by_subtree": {"lib.bst": {}}},
            {"cpu_time": {"per_element": 3}, "compile_cost_by_subtree": {"lib.bst": {}}},
            {
                "cpu_time": {"per_element": {"lib.bst": {"cpu_us": "9"}}},
                "compile_cost_by_subtree": {"lib.bst": {"compiler_cpu_us": 4}},
            },
            {"cpu_time": {"per_element": {"lib.bst": {"cpu_us": 9}}}, "compile_cost_by_subtree": {"lib.bst": 4}},
            {"recc": 7, "cpu_time": {"per_element": {}}, "compile_cost_by_subtree": {"lib.bst": {}}},
            {"declared_vs_used": {"available": True, "unused_candidates": 5, "used": 5}},
            {},
        ],
    )
    def test_a_report_of_another_shape_proposes_nothing_and_does_not_break(self, repo, tmp_path, bent):
        document = _moves(repo, run_dir=_run(tmp_path, bent))
        assert _evidence(document, "recc")["candidates"] == _evidence(document, "split")["candidates"] == 0
        assert "beside it" not in str(_evidence(document, "prune")["missing"])

    def test_files_with_the_same_readers_are_cut_together_and_said_so(self):
        from bga.moves import _decouple

        tie = {
            "shape": "shared_file",
            "paths": ["a.yml", "p/1", "p/2"],
            "widest": ["w.bst"],
            "sharers": ["w.bst", "n.bst"],
        }
        move = _decouple({**tie, "commits": 4})
        assert move.does == "give w.bst a copy of a.yml and 2 more files"
        assert move.evidence == "2 elements read them, and they changed in 4 commits"
        assert _decouple({**tie, "paths": ["a.yml"], "commits": 1}).does == "give w.bst a copy of a.yml"

    def test_a_reading_that_is_not_there_is_named(self, repo, tmp_path):
        document = _moves(repo)
        missing = {row["move"]: row["missing"] for row in document["evidence"] if row["missing"]}
        assert set(missing) == {"prune", "split", "cutoff", "recc", "weak_edge", "detach_tests"}
        assert missing["prune"] == "no capture given (--run RUN)"
        old = {"declared_vs_used": {"available": True, "used": [{"element": "a", "dependency": "b"}]}}
        older = _moves(repo, run_dir=_run(tmp_path, old))
        assert "older than the classes" in _evidence(older, "split")["missing"]
        assert _evidence(older, "prune")["missing"] is None

    def test_a_cutoff_needs_an_output_a_dependency_alone_did_not_change(self, repo):
        rows = [
            ("waist.bst", "identical", "dependency"),
            ("reads-lib.bst", "different", "dependency"),
            ("tool.bst", "identical", "own"),
            ("gone.bst", "identical", "dependency"),
        ]
        elements = [{"element": e, "verdict": v, "cause": c} for e, v, c in rows]
        pair = {"cutoff": {"elements": elements, "rekeyed": 4, "skipped": 1}, "refusals": []}
        document = _moves(repo, pair=pair)
        assert (_evidence(document, "cutoff")["candidates"], _evidence(document, "cutoff")["elsewhere"]) == (1, 1)
        cut = next(row for row in document["moves"] + document["overtaken"] if row["move"] == "cutoff")
        assert (cut["element"], cut["alone"]["builds"]) == ("waist.bst", 2 * 5)
        assert document["pair"] == {"changed": ["tool.bst"], "rekeyed": 4, "skipped": 1}
        seen = {row["element"]: row["seen"] for row in document["cutoff_ceiling"]["elements"]}
        assert seen == {"waist.bst": "identical", "reads-lib.bst": "different"}
        assert "1 of 4 re-keyed elements would not have been" in render(document)

    def test_a_refused_pair_says_why(self, repo):
        pair = {"cutoff": None, "refusals": [{"check": "x", "sentence": "The two runs share no element."}]}
        document = _moves(repo, pair=pair)
        assert _evidence(document, "cutoff")["missing"] == "The two runs share no element"
        assert document["pair"] is None


class TestTime:
    def test_by_time_a_move_the_run_did_not_measure_is_set_apart_and_not_zero(self, repo, tmp_path):
        document = _moves(repo, run_dir=_run(tmp_path, seconds={"reads-lib.bst": 30}))
        assert document["ranked_by"] == "build_us"
        assert _named(document["untimed"])[0] == ("decouple", "include/tool.yml")
        assert document["untimed"][0]["builds"] == 14
        assert "Not ranked: 2 moves that would spare builds this run did not measure" in render(document)
        assert "3.2% of" not in render(document)
        assert f"{100 * 3 / WHOLE:.1f}% of the {WHOLE} re-keyed builds" in render(document)

    def test_recc_takes_the_compilers_share_of_each_rebuild(self, repo, tmp_path):
        cpu = {"reads-lib.bst": {"cpu_us": 100}, "links-lib.bst": {"cpu_us": 100}, "lib.bst": {"cpu_us": 100}}
        compiled = {name: {"compiler_cpu_us": 80} for name in cpu}
        report = _report(cpu_time={"per_element": cpu}, compile_cost_by_subtree=compiled, recc={"links-lib.bst": {}})
        run = _run(tmp_path, report)
        document = _moves(repo, run_dir=run, floor=0, costs=PINNING_IS_DEAR)
        reccs = {r["name"]: r for r in document["moves"] + document["overtaken"] if r["move"] == "recc"}
        assert set(reccs) == {"reads-lib.bst", "lib.bst"}  # links-lib.bst ran recc already
        assert reccs["reads-lib.bst"]["alone"]["build_us"] == 3 * 24_000_000
        # After the split spares reads-lib.bst every rebuild, or before it: never both.
        order = [row["move"] for row in document["moves"] if row.get("element") in ("lib.bst", "reads-lib.bst")]
        assert order.index("recc") < order.index("split") or reccs["reads-lib.bst"]["build_us"] == 0
        by_builds = _moves(repo, run_dir=run, by="builds")
        assert "no rank by builds" in _evidence(by_builds, "recc")["missing"]

    def test_the_time_left_is_the_time_of_what_is_left(self, repo, tmp_path):
        document = _moves(repo, run_dir=_run(tmp_path, _report()), floor=0)
        spared = sum(row["build_us"] for row in document["moves"])
        assert document["after"]["build_us"] == document["before"]["build_us"] - spared
        assert document["before"]["build_us"] == (2 * (1 + 4 + 50) + 3 * (2 + 30 + 20 + 3)) * 1_000_000

    def test_full_builds_weigh_the_critical_path(self, repo, tmp_path):
        run = _run(tmp_path, _report())
        plain = _moves(repo, run_dir=run, costs=PINNING_IS_DEAR)
        weighed = _moves(repo, run_dir=run, costs=PINNING_IS_DEAR, full_builds=100)
        # lib 2, reads-lib 30, on-reader 3; split, the interface builds in 1 s beside lib.
        assert plain["before"]["critical_path_us"] == 35_000_000
        split = next(row for row in weighed["moves"] if row["move"] == "split")
        assert split["critical_path_us"] == 1_000_000
        assert weighed["moves"][0]["move"] == "split"  # 100 s off full builds; the include is worth 108 of rebuilds
        whole = weighed["before"]["build_us"] + 100 * weighed["before"]["critical_path_us"]
        assert split["share"] == (split["build_us"] + 100 * 1_000_000) / whole
        text = render(weighed)
        assert "With 100 full builds in the window as well" in text
        assert (
            f"from {_time(whole)} of build time" in text and "and 1.0 s off the critical path of a full build" in text
        )
        assert "208.0 s" not in render(plain) and "  199.0 s" in text  # 99 s of rebuilds and 100 x 1 s
        with pytest.raises(ProjectError, match="--full-builds"):
            _moves(repo, full_builds=1)

    def test_recc_shortens_the_chain_it_compiles_on(self, repo, tmp_path):
        compiles = {"compile_cost_by_subtree": {"reads-lib.bst": {"compiler_cpu_us": 9}}}
        run = _run(tmp_path, _report(**compiles, cpu_time={"per_element": {"reads-lib.bst": {"cpu_us": 10}}}))
        moves = _moves(repo, run_dir=run, full_builds=100, costs={**PINNING_IS_DEAR, "split": 100.0})["moves"]
        # 2 + 30 + 3 s, less 27 s; then lib 2 + links-lib 20 is the longest
        assert next(row for row in moves if row["move"] == "recc")["critical_path_us"] == 13_000_000

    def test_by_time_needs_a_time(self, repo):
        with pytest.raises(ProjectError, match="--by time: no run given"):
            _moves(repo, by="time")


class TestTheOrder:
    def test_the_gain_is_over_the_cost(self, repo, tmp_path):
        run = _run(tmp_path, _report())
        plain = _moves(repo, run_dir=run, by="builds")
        dear = _moves(repo, run_dir=run, by="builds", costs={"decouple": 10.0})
        assert plain["moves"][0]["move"] == "decouple"
        assert dear["moves"][0]["move"] == "prune"
        assert dear["overtaken"] == [] or dear["overtaken"][0]["move"] == "decouple"
        assert dear["moves"][0]["score"] == dear["moves"][0]["share"]

    def test_nothing_over_the_floor_is_said_with_the_best_below_it(self, repo):
        document = _moves(repo, floor=0.9)
        assert document["moves"] == [] and _named(document["below_floor"])[0] == ("decouple", "include/tool.yml")
        text = render(document)
        assert text.startswith(f"No move clears the floor of 90.0% of the {WHOLE} builds")
        assert "the best include/tool.yml (14)" in text and "Try first" not in text

    def test_the_first_ones_name_the_commit_to_try_them_on(self, repo, tmp_path):
        document = _moves(repo, run_dir=_run(tmp_path, _report()), by="builds")
        newest = repo.git("rev-parse", "HEAD~3").strip()  # the second edit of the include
        assert document["moves"][0]["commit"] == newest
        assert f"include/tool.yml, with commit {newest[:9]}" in render(document)

    def test_of_two_that_save_the_same_the_dropped_dependency_goes_first(self, repo, tmp_path):
        rows = [{"element": "reads-lib.bst", "dependency": "lib.bst"}]
        report = {"declared_vs_used": {"available": True, "used": [], "unused_candidates": rows}}
        document = _moves(repo, run_dir=_run(tmp_path, report), by="builds", floor=0)
        same = [r for r in document["moves"] + document["overtaken"] if r["name"] == "lib.bst -> reads-lib.bst"]
        assert [row["move"] for row in same] == ["prune", "decouple"]

    def test_a_long_list_is_priced_again_only_at_its_head(self, repo, tmp_path, monkeypatch):
        whole = _moves(repo, run_dir=_run(tmp_path, _report()), by="builds", floor=0)
        monkeypatch.setattr(moves, "SHORTLIST", 2)
        short = _moves(repo, run_dir=_run(tmp_path, _report()), by="builds", floor=0)
        assert whole["not_repriced"] == 0 and short["not_repriced"] > 0
        assert len(short["moves"] + short["overtaken"] + short["below_floor"]) == 2
        assert "priced alone only" in render(short)

    def test_what_the_window_lacks_is_said(self, repo):
        document = _moves(repo)
        assert "5 commits replayed, 0 not judged" in render(document)
        document["window"]["truncated"] = True
        document["unreadable"] = [{"kind": "include", "name": "x.yml", "reason": "no file"}]
        text = render(document)
        assert "the clone is shallow" in text and "not seen: x.yml" in text

    def test_a_window_with_nothing_in_it_says_so(self, repo):
        document = read(str(repo.project), "HEAD")
        assert document["before"]["builds"] == 0 and document["moves"] == []
        assert render(document).startswith("No replayed commit re-keyed a build")


class TestTheCommand:
    def test_it_answers_in_json_and_text_and_refuses_what_it_cannot_read(self, repo, tmp_path, capsys):
        run, project = _run(tmp_path, _report()), str(repo.project)
        asked = ["moves", project, "--since", "start", "--run", run, "--by", "builds", "--cost", "decouple", "10"]
        assert main([*asked, "-f", "json"]) == 0
        document = json.loads(capsys.readouterr().out)
        assert document["schema"] == "moves/v1" and document["assumed"]["costs"]["decouple"] == 10
        assert main(asked) == 0
        assert "Best first, each priced over the graph the ones above it leave:" in capsys.readouterr().out
        assert main(["moves", project, "--run", str(tmp_path / "no")]) == 2
        assert main(["moves", project, "--pair", run, str(tmp_path / "no")]) == 2
        assert main(["moves", project, "--by", "time"]) == 2
        capsys.readouterr()
        for cost in (["merge", "2"], ["split", "0"], ["split", "x"], ["split", "inf"], ["split", "1e-320"]):
            with pytest.raises(SystemExit):
                main(["moves", project, "--cost", *cost])
        capsys.readouterr()

    def test_a_pair_of_captures_is_read_as_cutoff_reads_it(self, repo, capsys):
        pair = [f"tests/fixtures/cutoff_pair/{name}" for name in ("before", "comment")]
        assert main(["moves", str(repo.project), "--pair", *pair, "-f", "json"]) == 0
        row = _evidence(json.loads(capsys.readouterr().out), "cutoff")
        assert row["missing"] is None and row["elsewhere"] > 0  # another project's elements


# The replay against the rule's own words ------------------------------------------------------------------------


def _rebuilt(graph, hit, stable):
    """`graph` is `{element: (build dependencies, run-time dependencies)}` in dependency order."""
    built, changed = set(), set()
    for name, (needs, _) in graph.items():
        staged, waiting = set(), list(needs)
        while waiting:
            one = waiting.pop()
            if one not in staged:
                staged.add(one)
                waiting += graph[one][1]
        if name in hit or staged & changed:
            built.add(name)
            if name in hit or name not in stable:
                changed.add(name)
    return built


def _longest(graph, times):
    ready, finish = {}, {}
    for name, (needs, _) in graph.items():
        staged, waiting = set(), list(needs)
        while waiting:
            one = waiting.pop()
            if one not in staged:
                staged.add(one)
                waiting += graph[one][1]
        ready[name] = max((finish[one] for one in staged), default=0)
        finish[name] = ready[name] + times.get(name, 0)
    return max(finish.values())


def _case(rng):
    """A random project, window and set of moves, with the graph those moves leave written out by hand."""
    names = [f"e{at}" for at in rng.sample(range(10), 9)]
    halves = {}
    for at, name in enumerate(names):
        for other in names[:at]:
            if rng.random() < 0.3:
                halves[other, name] = rng.choice([(True, False), (True, True), (False, True)])
    owners = {f"f{at}": set(rng.sample(names, rng.randint(1, 3))) for at in range(6)}
    commits = [(f"c{at}", sorted(rng.sample(sorted(owners), rng.randint(1, 2)))) for at in range(5)]
    building = [pair for pair, (built, _) in halves.items() if built]
    build_cut = frozenset(rng.sample(building, min(len(building), rng.randint(0, 2))))
    runtime_cut = frozenset(pair for pair in build_cut if rng.random() < 0.5)
    reads_cut = frozenset((path, name) for path in owners for name in owners[path] if rng.random() < 0.15)
    stable = frozenset(name for name in names if rng.random() < 0.2)
    splits = {}
    for name in names:
        consumers = [pair[1] for pair in building if pair[0] == name]
        if consumers and rng.random() < 0.3:
            splits[name] = frozenset(rng.sample(consumers, rng.randint(1, len(consumers))))
    lighter = {name: 0.5 for name in names if rng.random() < 0.2}
    state = State(build_cut, runtime_cut, reads_cut, stable, splits, lighter)

    graph = {f"{name}-abi": (set(), set()) for name in splits}
    for name in names:
        needs, runs = set(), set()
        for (other, element), (built, ran) in halves.items():
            if element != name:
                continue
            pair = (other, element)
            if built and pair not in build_cut:
                needs.add(f"{other}-abi" if name in splits.get(other, ()) else other)
            if ran and pair not in runtime_cut:
                runs.add(other)
        graph[name] = (needs, runs)
    return names, halves, owners, commits, state, graph


def _replayer(names, halves, owners, commits, times, population, rate):
    edges = [(*pair, "build" if built else "runtime") for pair, (built, _) in halves.items()]
    elements = [Element(uid=name, element_kind="manual") for name in names]
    closure = compute_rekeyed(Graph(elements=elements, dependencies=[DependencyEdge(*edge) for edge in edges]))
    mask = sum(closure.bit(name) for name in population)
    runtime = {pair for pair, (_, ran) in halves.items() if ran}
    project = SimpleNamespace(owners=owners, edges=edges, runtime=runtime)
    replay = SimpleNamespace(closure=closure, mask=mask, project=project)
    return Replayer(replay, commits, times, INTERFACE_US, rate)


def test_a_random_window_costs_what_the_rewritten_project_rebuilds():
    rng, cut_short, moved = random.Random(1815), 0, 0
    for _ in range(400):
        names, halves, owners, commits, state, graph = _case(rng)
        times = {name: rng.randrange(0, 100, 2) for name in names}
        population = set(rng.sample(names, 8))
        rate = rng.choice([0.0, 0.25, 1.0])
        replayer = _replayer(names, halves, owners, commits, times, population, rate)
        builds = time_us = 0
        for _, paths in commits:
            hit = {n for p in paths for n in owners[p] if (p, n) not in state.reads_cut}
            for share, more in ((1 - rate, set()), (rate, {f"{n}-abi" for n in hit if n in state.splits})):
                built = _rebuilt(graph, hit | more, state.stable) & (population | more)
                builds += share * len(built)
                time_us += share * sum(
                    INTERFACE_US if n in more else times[n] * (1 - state.lighter.get(n, 0)) for n in built
                )
        got = replayer.read(state)
        counted = {n: t * (1 - state.lighter.get(n, 0)) for n, t in times.items() if n in population} | {
            f"{n}-abi": INTERFACE_US for n in state.splits
        }
        assert (got.builds, got.build_us) == pytest.approx((builds, time_us)), (halves, state)
        assert got.critical_path_us == _longest(graph, counted), (halves, state)
        today = replayer.read(State())
        cut_short += bool(state.stable) and got.builds < today.builds
        moved += bool(state.splits)
        # Each element's count is the same window read the other way round, less the interfaces' own builds.
        counts = replayer.rebuilds(state)
        abis = sum(
            rate
            for _, ps in commits
            for n in {n for p in ps for n in owners[p] if (p, n) not in state.reads_cut}
            if n in state.splits
        )
        assert sum(counts) + abis == pytest.approx(builds)
    assert cut_short > 100 and moved > 200


@pytest.mark.parametrize("full_builds", [0, 100])
def test_a_move_that_only_shortens_the_chain_is_ranked_and_not_called_unmeasured(full_builds):
    # `a` and `c` move in the same commit: cutting a -> b spares `b` alone, which the run did not measure.
    halves = {("a", "b"): (True, False), ("b", "c"): (True, False)}
    commits, times = [("c0", ["f"])], {"a": 10, "c": 10}
    replayer = _replayer(["a", "b", "c"], halves, {"f": {"a", "c"}}, commits, times, ["a", "b", "c"], 0.0)
    prune = moves._prune({"element": "b", "dependency": "a", "evidence": "unread"})
    ranked = moves._Ranking(replayer, True, full_builds, dict.fromkeys(moves.MOVES, 1.0), 0.01).run([prune])
    assert [len(ranked[key]) for key in ("picked", "untimed")] == ([1, 0] if full_builds else [0, 1])
    assert ranked["worthless"] == 0


def test_a_tie_cut_alone_is_priced_as_churn_prices_it(repo):
    rows = {row["paths"][0]: row for row in history(str(repo.project), "start").document["couplings"] if "paths" in row}
    document = _moves(repo, floor=0)
    assert document["moves"][0]["alone"]["builds"] == rows["include/tool.yml"]["saved_builds"]


def _spared(replayer, before, names):
    saved = replayer.saved(before, State(stable=frozenset(names)))
    return {"saved_builds": saved["builds"], "saved_build_us": saved["build_us"]}


@pytest.mark.parametrize("top", [1, 3, 10])  # a short list is full early, which is when the search may stop
def test_the_cutoff_nobody_measured_names_the_elements_that_save_most(monkeypatch, top):
    monkeypatch.setattr(moves, "_TOP", top)

    rng = random.Random(1804)
    for by_time in (False, True):
        for _ in range(40):
            names = [f"e{at}" for at in range(24)]
            halves = {
                (names[a], names[b]): rng.choice([(True, False), (True, True), (False, True)])
                for b in range(24)
                for a in range(b)
                if rng.random() < 0.12
            }
            owners = {f"f{at}": {rng.choice(names)} for at in range(6)}
            commits = [(f"c{at}", [f"f{at}"]) for at in range(6)]
            times = {name: rng.randrange(100) for name in names}
            replayer = _replayer(names, halves, owners, commits, times, names, 0.0)
            unit = "build_us" if by_time else "builds"
            before = replayer.read(State())
            every = {n: replayer.saved(before, State(stable=frozenset([n])))[unit] for n in names}
            best = sorted((n for n in names if every[n] > 0), key=lambda n: (-every[n], n))[:top]
            ceiling = moves._ceiling(replayer, by_time, None)
            assert [row[f"saved_{unit}"] for row in ceiling["elements"]] == [every[n] for n in best]
            assert ceiling["everywhere"] == _spared(replayer, before, names)
            assert ceiling["together"] == _spared(replayer, before, [row["element"] for row in ceiling["elements"]])
