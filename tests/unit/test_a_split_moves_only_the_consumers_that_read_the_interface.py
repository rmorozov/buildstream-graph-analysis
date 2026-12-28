"""UX-1803: `bga whatif --split` moves the interface-only consumers of one element, and no other, and prices both halves.

`waist.bst` has three consumers: two read its headers and one links it. The figures are worked by hand beside each.
"""

import json
import os
import subprocess
import sys

import pytest

from bga import schemas
from bga.edge_whatif import closure
from bga.ingest.models import DependencyEdge

S = 1_000_000
BUILD = {"base.bst": 5, "waist.bst": 10, "a.bst": 20, "b.bst": 30, "links.bst": 4, "app.bst": 1}
#: `(predecessor, successor, type, also_runtime)`: `b.bst` needs the waist at run time too, `a.bst` does not.
EDGES = [
    ("base.bst", "waist.bst", "build", False),
    ("waist.bst", "a.bst", "build", False),
    ("waist.bst", "b.bst", "build", True),
    ("waist.bst", "links.bst", "build", True),
    ("a.bst", "app.bst", "build", False),
    ("b.bst", "app.bst", "build", False),
    ("links.bst", "app.bst", "build", False),
]
CLASSES = (
    "header",
    "pkg_config",
    "shared_library_linked",
    "static_library_linked",
    "executable_run",
    "directory",
    "other",
)


def _read(element, interface_only, dependency="waist.bst", doubt=None, **classes):
    row = {"element": element, "dependency": dependency, "staged_files": 9, "opened_files": sum(classes.values())}
    row.update(opened_by_class={**dict.fromkeys(CLASSES, 0), **classes}, interface_only=interface_only)
    return {**row, "interface_doubt": doubt} if doubt else row


READS = [
    _read("a.bst", True, header=2),
    _read("b.bst", True, header=1, pkg_config=1, directory=1),
    _read("links.bst", False, header=1, shared_library_linked=1, directory=1),
    _read("links.bst", True, dependency="other.bst", header=1),
]


def _run(
    root,
    reads=READS,
    build=None,
    edges=EDGES,
    graph_only=(),
    builders=4,
    plane2=True,
    status=None,
    stacks=(),
    refused=None,
    **verdict,
):
    build = {**BUILD, **(build or {})}
    run = root / "run"
    run.mkdir(parents=True)
    elements = [{"uid": uid, "cache_key": None, "requested_target": uid == "app.bst"} for uid in [*build, *graph_only]]
    for element in elements:
        element["element_kind"] = "stack" if element["uid"] in stacks else "manual"
    deps = [
        {"predecessor": p, "successor": s, "dependency_type": how, **({} if also is None else {"also_runtime": also})}
        for p, s, how, also in edges
    ]
    (run / "graph.json").write_text(json.dumps({"elements": elements, "dependencies": deps}))
    spans, at = [], 0
    needs = {uid: {p for p, s, _how, _also in edges if s == uid} for uid in build}
    waits = {uid: len(closure([DependencyEdge(p, s) for s in needs for p in needs[s]], {uid})) for uid in build}
    for uid, seconds in sorted(build.items(), key=lambda item: waits[item[0]]):  # one at a time, dependencies first
        spans.append(
            {
                "task_key": f"{uid}|BUILD|BUILD|0",
                "ts_us": at * S,
                "dur_us": seconds * S,
                "resources": ["PROCESS"],
                "primary_resource": "PROCESS",
                **({"status": status[uid]} if uid in (status or {}) else {}),
            }
        )
        at += seconds
    (run / "trace.json").write_text(json.dumps({"spans": spans}))
    context = {"trace_epsilon_us": 1000, "wall_clock": {"start_us": 0, "end_us": at * S}, "max_jobs": builders}
    (run / "run-context.json").write_text(json.dumps({**context, "resource_capacities": {"PROCESS": builders}}))
    if plane2:
        verdict = {"available": reads is not None, "used": reads or [], **verdict}
        (root / "plane2.json").write_text(
            json.dumps({"schema": "plane2/v4", "declared_vs_used": verdict, "plane2_refusal": refused})
        )
    return run


def _ask(run, *args, code=0):
    out = subprocess.run(
        [sys.executable, "-c", "from bga.cli import main; raise SystemExit(main())", "whatif", str(run), *args],
        capture_output=True,
        text=True,
        cwd=os.getcwd(),
    )
    assert out.returncode == code, out.stderr
    return out.stdout or out.stderr


def _split(run, *args, element="waist.bst", code=0):
    return json.loads(_ask(run, "--split", element, *args, "-f", "json", code=code))["split"]


def _seconds(block, *keys):
    return tuple(block[key] / S for key in keys)


REBUILD = ("today_us", "implementation_only_us", "interface_too_us", "expected_us")
PATHS = ("critical_path_before_us", "critical_path_after_us", "makespan_before_us", "makespan_after_us")


def test_only_the_two_that_read_the_interface_move(tmp_path):
    document = json.loads(_ask(_run(tmp_path), "--split", "waist.bst", "-f", "json"))
    split = document["split"]
    assert document["refusals"] == [], "nothing selected is no refusal of a split"
    assert (split["interface"], split["moved"], split["refusals"]) == ("waist-abi.bst", ["a.bst", "b.bst"], [])
    assert split["kept"] == [
        {"element": "links.bst", "why": "it read more than the interface: 1 shared library linked"}
    ]


def test_the_price_is_todays_rebuild_against_the_two_halves(tmp_path):
    """Today all but `base`: 65. Spared, the waist, `links` and `app`, which gets the waist through `b`: 15. Else 66."""
    projected = _split(_run(tmp_path))["projected"]
    assert _seconds(projected["rebuild"], *REBUILD) == (65, 15, 66, 66)
    assert projected["rebuild"]["break_even_rate"] == pytest.approx(50 / 51)
    assert (projected["still_rekeyed"], projected["runtime_half_assumed"]) == ([], [])


def test_a_lower_rate_is_a_lower_cost(tmp_path):
    run = _run(tmp_path)
    split = _split(run, "--interface-rate", "0.25", "--interface-duration", "3")
    assert _seconds(split["projected"]["rebuild"], *REBUILD) == (65, 15, 68, 15 + 53 / 4)
    assert split["assumed"]["defaults"] == []
    assert _seconds(_split(run, "--interface-rate", "0")["projected"]["rebuild"], *REBUILD) == (65, 15, 66, 15)


def test_the_full_build_waits_on_the_interface_alone(tmp_path):
    """Before, base 5, waist 10, `b` 30, app 1. After, the interface 1 and `b`; one builder saves nothing."""
    assert _seconds(_split(_run(tmp_path / "wide"))["projected"], *PATHS) == (46, 32, 46, 32)
    assert _seconds(_split(_run(tmp_path / "one", builders=1))["projected"], *PATHS) == (46, 32, 70, 71)


def test_what_builds_on_a_moved_consumer_still_waits_for_the_waist_it_runs_with(tmp_path):
    """`app` stages `b`, and `b` runs with the waist: a waist of 60 s holds `app` whatever `b` waits for."""
    edges = [edge for edge in EDGES if "links.bst" not in edge]
    projected = _split(_run(tmp_path, build={"waist.bst": 60}, edges=edges, reads=READS[:2]))["projected"]
    assert _seconds(projected, *PATHS[:2]) == (96, 66)
    projected = _split(
        _run(tmp_path / "x", build={"waist.bst": 60}, reads=READS[:2], edges=[(*e[:3], False) for e in edges])
    )["projected"]
    assert _seconds(projected, *PATHS[:2]) == (96, 60 + 5)


def test_an_unrecorded_run_time_half_is_taken_to_be_there_and_said(tmp_path):
    run = _run(tmp_path, edges=[(*edge[:3], None) for edge in EDGES])
    assert _split(run)["projected"]["runtime_half_assumed"] == ["a.bst", "b.bst"]
    assert "does not record whether 2 moved consumers needs waist.bst" not in _ask(run, "--split", "waist.bst")
    assert "whether 2 moved consumers need waist.bst at run time too" in _ask(run, "--split", "waist.bst")


def test_a_consumer_that_needs_the_waist_another_way_is_built_again(tmp_path):
    run = _run(tmp_path, edges=[*EDGES, ("links.bst", "a.bst", "build", False)])
    projected = _split(run)["projected"]
    assert projected["still_rekeyed"] == ["a.bst"]
    assert _seconds(projected["rebuild"], *REBUILD[:2]) == (65, 35)
    assert "Still built again by any change to waist.bst" in _ask(run, "--split", "waist.bst")


@pytest.mark.parametrize(
    ("row", "why"),
    [
        (_read("a.bst", False, header=1, doubt="1 process of this element ended"), "1 process of this element ended"),
        (_read("a.bst", False, directory=2), "it read no header or .pc file"),
        (None, "the capture has no read of it"),
    ],
)
def test_a_consumer_whose_reads_are_not_known_whole_stays(tmp_path, row, why):
    split = _split(_run(tmp_path, reads=[READS[1], READS[2], *([row] if row else [])]))
    assert split["moved"] == ["b.bst"]
    assert {"element": "a.bst", "why": why} in split["kept"]


def test_a_consumer_with_no_read_says_why_the_capture_has_none(tmp_path):
    """The first is `bga snapshot`'s, whose spine counts the static processes the hook cannot see."""
    split = _split(
        _run(
            tmp_path,
            reads=[],
            uncovered_elements=[{"element": "a.bst", "reason": "only 5 of 8 process(es) were reachable"}],
            unused_candidates=[
                {"element": "b.bst", "dependency": "waist.bst"},
                {"element": "links.bst", "dependency": "base.bst"},
            ],
        )
    )
    assert [row["why"] for row in split["kept"]] == [
        "its reads are not known: only 5 of 8 process(es) were reachable",
        "it opened no file of it: --drop-edge asks about that",
        "the capture has no read of it",
    ]


def test_a_consumer_behind_a_stack_is_named_and_not_moved(tmp_path):
    """The report compares what an element declares, so it has no row for `far` and the waist."""
    edges = [
        *EDGES,
        ("waist.bst", "dev.bst", "build", True),
        ("dev.bst", "sdk.bst", "build", True),
        ("sdk.bst", "far.bst", "build", False),
        ("dev.bst", "a.bst", "build", False),
    ]
    run = _run(tmp_path, build={"dev.bst": 0, "sdk.bst": 0, "far.bst": 2}, edges=edges, stacks=("dev.bst", "sdk.bst"))
    split = _split(run)
    assert split["moved"] == ["a.bst", "b.bst"]
    assert [(row["element"], row["why"].split(":")[0].split(",")[0]) for row in split["kept"]] == [
        ("dev.bst", "a stack"),
        ("far.bst", "it takes it through sdk.bst"),
        ("links.bst", "it read more than the interface"),
    ]


@pytest.mark.parametrize("status", ["FAILURE", "TERMINATED"])
def test_a_consumer_whose_build_did_not_end_well_stays(tmp_path, status):
    """It may have stopped before the link that reads the library."""
    split = _split(_run(tmp_path, status={"b.bst": status, "a.bst": "SUCCESS"}))
    assert split["moved"] == ["a.bst"]
    assert split["kept"][0]["why"] == f"its build ended in {status}, so not all it reads was seen"


def test_what_the_run_measured_at_nothing_is_no_verdict(tmp_path):
    run = _run(tmp_path, build={"a.bst": 0, "b.bst": 0})
    text = _ask(run, "--split", "waist.bst")
    assert "This run measured 0 ms for 2 elements it spares, so it shows no saving." in text
    assert "at any rate" not in text


def test_a_split_that_spares_nothing_says_so(tmp_path):
    run = _run(tmp_path, edges=[*EDGES, ("links.bst", "a.bst", "build", False), ("links.bst", "b.bst", "build", False)])
    assert "The split saves no rebuild at any rate." in _ask(run, "--split", "waist.bst")


def test_an_interface_that_builds_in_no_time_pays_at_any_rate(tmp_path):
    run = _run(tmp_path)
    text = _ask(run, "--split", "waist.bst", "--interface-duration", "0", "--interface-rate", "0.004")
    assert "It pays at any rate." in text and "; 0.4% of the changes" in text
    nothing = _run(tmp_path / "x", build={"a.bst": 0, "b.bst": 0})
    split = _split(nothing, "--interface-duration", "0")
    assert "break_even_rate" not in split["projected"]["rebuild"]


def test_what_the_element_needs_at_run_time_is_named(tmp_path):
    run = _run(tmp_path, build={"tool.bst": 5}, edges=[*EDGES, ("tool.bst", "waist.bst", "runtime", None)])
    assert "waist.bst needs tool.bst at run time: name what its headers need" in _ask(run, "--split", "waist.bst")
    split = _split(run, *["--interface-runtime-dep", "tool.bst"] * 2)
    assert (split["assumed"]["element_runtime_deps"], split["assumed"]["interface_runtime_deps"]) == ([], ["tool.bst"])


def test_a_long_list_is_cut_and_counted(tmp_path):
    wide = [f"m{i:02}.bst" for i in range(12)]
    links = [f"n{i:02}.bst" for i in range(12)]
    run = _run(
        tmp_path,
        build=dict.fromkeys([*wide, *links], 1),
        edges=[*EDGES, *(("waist.bst", name, "build", False) for name in [*wide, *links])],
        reads=[_read(name, True, header=1) for name in wide]
        + [_read(name, False, static_library_linked=1, executable_run=2, other=1) for name in links],
    )
    text = _ask(run, "--split", "waist.bst")
    assert "12 consumers: m00.bst" in text and "m09.bst and 2 more" in text and "m10.bst" not in text
    assert "n00.bst (it read more than the interface: 1 static library linked, 2 executables run, 1 other file)" in text
    assert "and 5 more stay (all in -f json)" in text and "n07.bst" not in text


def test_a_run_time_edge_beside_the_build_edge_is_left(tmp_path):
    """Written as two edges, the run-time one still holds `app` to the waist through `a`."""
    edges = [edge for edge in EDGES if "links.bst" not in edge and edge[1] != "b.bst"]
    run = _run(tmp_path, build={"waist.bst": 60}, edges=[*edges, ("waist.bst", "a.bst", "runtime", None)])
    assert _seconds(_split(run)["projected"], *PATHS[:2]) == (86, 66)


def test_todays_path_waits_for_what_a_build_dependency_runs_with(tmp_path):
    """`tool`, 50 s, is needed at run time by the waist alone: `a` and `b` wait for it, and after the split do not."""
    run = _run(tmp_path, build={"tool.bst": 50}, edges=[*EDGES, ("tool.bst", "waist.bst", "runtime", None)])
    assert _seconds(_split(run)["projected"], *PATHS[:2]) == (81, 55)


def test_nothing_moves_when_every_consumer_links(tmp_path):
    split = _split(_run(tmp_path, reads=READS[2:3]))
    assert (split["moved"], split["projected"], split["refusals"]) == ([], None, [])
    assert "No consumer would move" in _ask(tmp_path / "run", "--split", "waist.bst")


@pytest.mark.parametrize(
    ("dependency", "said"),
    [("waist.bst", "is the element being split"), ("links.bst", "itself needs waist.bst")],
)
def test_an_interface_that_needs_the_implementation_is_refused(tmp_path, dependency, said):
    run = _run(tmp_path)
    split = _split(run, "--interface-runtime-dep", "base.bst", "--interface-runtime-dep", dependency)
    (refusal,) = split["refusals"]
    assert (refusal["check"], split["projected"]) == ("interface_needs_implementation", None)
    assert said in refusal["sentence"]
    assert "Refused: The interface would need" in _ask(
        run, "--split", "waist.bst", "--interface-runtime-dep", dependency
    )


def test_an_interfaces_own_run_time_dependency_holds_its_consumers(tmp_path):
    """`b` waits for `slow`, 25 s: 25, 30 and 1."""
    run = _run(tmp_path, build={"slow.bst": 25})
    split = _split(run, "--interface-runtime-dep", "slow.bst")
    assert _seconds(split["projected"], *PATHS[:2]) == (46, 56)
    assert split["assumed"]["interface_runtime_deps"] == ["slow.bst"]


@pytest.mark.parametrize(
    ("made", "element", "check", "said"),
    [
        ({}, "wast.bst", "unknown_element", "no wast.bst"),
        ({"graph_only": ["pulled.bst"]}, "pulled.bst", "not_built", "did not build pulled.bst"),
        ({"plane2": False}, "waist.bst", "no_read_classes", "no Plane 2 report"),
        ({"refused": "the log was cut"}, "waist.bst", "no_read_classes", "the log was cut."),
        ({"reads": None}, "waist.bst", "no_read_classes", "--trace-opens"),
        (
            {"reads": [{"element": "a.bst", "dependency": "waist.bst", "staged_files": 1, "opened_files": 1}]},
            "waist.bst",
            "no_read_classes",
            "older than",
        ),
    ],
    ids=["unknown", "not-built", "no-plane-2", "refused", "no-opens", "no-classes"],
)
def test_a_split_that_cannot_be_priced_says_why(tmp_path, made, element, check, said):
    split = _split(_run(tmp_path, **made), element=element, code=2 if check == "unknown_element" else 0)
    assert [refusal["check"] for refusal in split["refusals"]] == [check]
    assert said in split["refusals"][0]["sentence"] and split["projected"] is None


def test_an_element_the_run_did_not_build_is_named_and_not_priced(tmp_path):
    run = _run(tmp_path, graph_only=["pulled.bst"], edges=[*EDGES, ("a.bst", "pulled.bst", "build", False)])
    assert _split(run)["projected"]["rebuild"]["unpriced"] == ["pulled.bst"]
    assert "Not priced: 1 element a change builds again and this run did not: pulled.bst" in _ask(
        run, "--split", "waist.bst"
    )


def test_a_taken_name_is_not_given_again(tmp_path):
    assert _split(_run(tmp_path, graph_only=["waist-abi.bst"]))["interface"] == "waist-abi2.bst"


def test_the_text_says_what_moves_what_it_costs_and_what_was_assumed(tmp_path):
    text = _ask(_run(tmp_path), "--split", "waist.bst")
    for said in (
        "Moves to waist-abi.bst: 2 consumers: a.bst, b.bst",
        "Stays on waist.bst: links.bst (it read more than the interface: 1 shared library linked)",
        "that spares its interface: 65.0 s -> 15.0 s (-76.9%), 5 -> 3 elements.",
        "After one that touches it: 65.0 s -> 66.0 s (+1.5%).",
        "It pays while fewer than 98% of the changes touch the interface.",
        "100% of the changes to waist.bst touch its interface too (--interface-rate sets it)",
        "This run's build: critical path 46.0 s -> 32.0 s",
    ):
        assert said in text, text
    assert "bga blast waist.bst" in text


@pytest.mark.parametrize(
    ("args", "code", "said"),
    [
        (("--split", "waist.bst", "--element", "a.bst"), 2, "a question of its own"),
        (("--split", "waist.bst", "--drop-edge", "a.bst", "app.bst"), 2, "a question of its own"),
        (("--split", ""), 2, "needs the name of an element"),
        (("--interface-rate", "0.5"), 2, "name its element with --split"),
        (("--interface-duration", "0"), 2, "name its element with --split"),
        (("--interface-runtime-dep", "a.bst"), 2, "name its element with --split"),
        (("--split", "waist.bst", "--interface-rate", "1.5"), 1, "not a share from 0 to 1"),
        (("--split", "waist.bst", "--interface-rate", "nan"), 1, "not a share from 0 to 1"),
        (("--split", "waist.bst", "--interface-duration", "-1"), 1, "not a number of seconds"),
        (("--split", "waist.bst", "--interface-duration", "inf"), 1, "not a number of seconds"),
    ],
)
def test_a_question_that_is_no_split_is_an_error(tmp_path, args, code, said):
    assert said in _ask(_run(tmp_path), *args, code=code)


def test_every_key_is_described_by_the_contract(tmp_path):
    run = _run(tmp_path, graph_only=["pulled.bst"], edges=[*EDGES, ("a.bst", "pulled.bst", "build", None)])
    described = schemas.schema(schemas.WHATIF)["properties"]["split"]["properties"]
    split = _split(run)
    assert set(split) == set(described)
    assert set(split["assumed"]) == set(described["assumed"]["properties"])
    assert set(split["projected"]) == set(described["projected"]["properties"])
    assert set(split["projected"]["rebuild"]) == set(described["projected"]["properties"]["rebuild"]["properties"])
