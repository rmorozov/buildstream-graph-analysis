"""UX-3227: a drop worth nothing on its own says which one other fix makes it pay, or that it does not."""

import json
import pathlib

import pytest

from bga import cli
from bga.edge_whatif import _unlock_line

RUN = str(pathlib.Path(__file__).resolve().parents[1] / "fixtures/macro_micro/run")
CODEGEN = [("codegen.bst", f"lib-{letter}.bst") for letter in "abcdef"]
PATH = ("core", "app", "lib-a", "lib-b", "lib-c", "lib-d", "lib-e", "lib-f")


def _say(capsys, edges, fixed=(), run=RUN):
    argv = ["whatif", run, *(word for uid in fixed for word in ("--element", f"{uid}.bst"))]
    argv += [word for edge in edges for word in ("--drop-edge", *edge)]
    assert cli.main([*argv, "--format", "json"]) == 0
    projected = json.loads(capsys.readouterr().out)["edges"]["projected"]
    assert cli.main(argv) == 0
    return projected, capsys.readouterr().out


def test_the_line_names_the_longest_element_and_both_durations(capsys):
    projected, said = _say(capsys, CODEGEN)
    assert projected["saving_us"] == 0
    assert projected["unlocked_by"] == {
        "element": "core.bst",
        "element_us": 19_050_000,
        "standing": "longest",
        "before_us": 31_150_000,
        "after_us": 24_150_000,
        "kept_us": 28_150_000,
    }
    assert (
        "  Alone this saves nothing. With core.bst (19.1 s, the longest on the critical path) instant too, "
        "the same drop takes the build from 31.1 s to 24.1 s, 7.0 s less, with codegen.bst no longer built; "
        "with it still built (each edge moved to runtime-depends) it is 28.1 s, 3.0 s less.\n"
    ) in said


def test_a_drop_that_pays_on_its_own_prints_no_such_line(capsys):
    projected, said = _say(capsys, CODEGEN, fixed=["core"])
    assert projected["saving_us"] == 7_000_000 and "unlocked_by" not in projected
    assert "saves nothing" not in said


def test_beside_fixes_it_speaks_of_the_drop_alone_and_takes_the_next_longest(capsys):
    """`Together:` shows a saving for this selection, so the line may not say "Alone this saves nothing"."""
    projected, said = _say(capsys, CODEGEN, fixed=["app"])
    found = projected["unlocked_by"]
    assert (found["element"], found["before_us"], found["after_us"]) == ("core.bst", 28_000_000, 21_000_000)
    assert "  Deleted instead: 43.2 s -> 40.0 s (-7.3%), 3.1 s saved; codegen.bst is not built.\n" in said
    assert "  On top of the fixes above the drop saves nothing. With core.bst " in said and "Alone" not in said


@pytest.mark.parametrize("edge", [("core.bst", "app.bst"), ("toolchain.bst", "codegen.bst")], ids=["path", "side"])
def test_a_drop_that_never_pays_says_so(capsys, edge):
    projected, said = _say(capsys, [edge])
    assert projected["unlocked_by"]["before_us"] == projected["unlocked_by"]["after_us"]
    assert (
        "  Alone this saves nothing. With core.bst (19.1 s, the longest on the critical path) instant too, "
        "the same drop still saves nothing.\n"
    ) in said


def test_the_longest_is_passed_over_when_it_is_already_selected(capsys):
    projected, said = _say(capsys, [("core.bst", "app.bst")], fixed=["core"])
    assert projected["unlocked_by"]["element"] == "lib-b.bst"
    assert "With lib-b.bst (4.0 s, as long as any other on the critical path not already selected) " in said


def test_with_every_path_element_selected_there_is_nothing_to_probe(capsys):
    projected, said = _say(capsys, [("toolchain.bst", "codegen.bst")], fixed=PATH)
    assert projected["saving_us"] == 0 and "unlocked_by" not in projected
    assert "saves nothing" not in said


@pytest.mark.parametrize("shown", [{"removed_us": 1}, {"kept_elements_us": 9}], ids=["removed", "kept"])
def test_silent_beside_a_line_that_shows_a_saving(shown):
    found = {"element": "a.bst", "element_us": 1, "standing": "longest", "before_us": 5, "after_us": 4}
    projected = {"unlocked_by": found, "baseline_makespan_us": 10, "removed_us": 0, "pruned": []}
    assert _unlock_line(projected, []) and not _unlock_line({**projected, **shown}, [])


def _two_builders(root):
    """`e2 -> e3` and `e0 -> e4` on two builders: without the first edge the replay ends 2 s later."""
    run = root / "run"
    run.mkdir()
    spans = {"e0": (0, 3), "e1": (0, 11), "e2": (3, 3), "e3": (11, 7), "e4": (11, 13)}
    elements = [
        {"uid": f"{uid}.bst", "cache_key": None, "requested_target": uid in ("e1", "e3", "e4")} for uid in spans
    ]
    pairs = [("e2", "e3"), ("e0", "e4")]
    deps = [{"predecessor": f"{p}.bst", "successor": f"{s}.bst", "dependency_type": "build"} for p, s in pairs]
    (run / "graph.json").write_text(json.dumps({"elements": elements, "dependencies": deps}))
    trace = [
        {"task_key": f"{uid}.bst|BUILD|BUILD|0", "ts_us": at * 10**6, "dur_us": dur * 10**6, "resources": ["PROCESS"]}
        for uid, (at, dur) in spans.items()
    ]
    (run / "trace.json").write_text(json.dumps({"spans": trace}))
    context = {"trace_epsilon_us": 1000, "max_jobs": 4, "resource_capacities": {"PROCESS": 2}, "host_cpu_count": 4}
    (run / "run-context.json").write_text(json.dumps({**context, "wall_clock": {"start_us": 0, "end_us": 24 * 10**6}}))
    return str(run)


def test_a_drop_that_ends_later_is_said_to_and_is_not_called_nothing(tmp_path, capsys):
    projected, said = _say(capsys, [("e2.bst", "e3.bst")], run=_two_builders(tmp_path))
    assert "unlocked_by" not in projected and "saves nothing" not in said
    assert (
        "  As runtime edges: 21.0 s -> 23.0 s (+9.5%), 2.0 s longer; all 5 elements still built; observed wall 24.0 s\n"
        "  Deleted outright: 21.0 s -> 23.0 s, 2.0 s longer, and 1 element is no longer built\n"
    ) in said
    assert "work moved alongside: none saved, the replay ends 2.0 s later than with the edges kept\n" in said


def test_the_probe_gives_the_kept_figure_beside_the_pruned_one(tmp_path, capsys):
    """`e1.bst` fixed: the drop adds nothing until `e4.bst` is instant, and `e2.bst` leaves the build with it."""
    _projected, said = _say(capsys, [("e2.bst", "e3.bst")], fixed=["e1"], run=_two_builders(tmp_path))
    assert (
        "With e4.bst (13.0 s, the longest on the critical path) instant too, the same drop takes the build from "
        "10.0 s to 7.0 s, 3.0 s less, with e2.bst no longer built; with it still built (each edge moved to "
        "runtime-depends) it is 7.0 s, 3.0 s less.\n"
    ) in said
