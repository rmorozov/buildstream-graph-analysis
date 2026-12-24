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
        "before_us": 31_150_000,
        "after_us": 24_150_000,
    }
    assert (
        "  Alone this saves nothing: core.bst (19.1 s) holds the finish. With core.bst instant too, "
        "the same drop takes the build from 31.1 s to 24.1 s, 7.0 s less.\n"
    ) in said


def test_a_drop_that_pays_on_its_own_prints_no_such_line(capsys):
    projected, said = _say(capsys, CODEGEN, fixed=["core"])
    assert projected["saving_us"] == 7_000_000 and "unlocked_by" not in projected
    assert "saves nothing" not in said


def test_beside_fixes_it_speaks_of_the_drop_alone_and_takes_the_next_longest(capsys):
    """`Together:` shows a saving for this selection, so the line may not say "Alone this saves nothing"."""
    projected, said = _say(capsys, CODEGEN, fixed=["app"])
    assert projected["unlocked_by"]["element"] == "core.bst"
    assert "  Together: 43.2 s -> 40.0 s (-7.3%), 3.1 s saved.\n" in said
    assert "  On top of the fixes above the drop saves nothing: core.bst" in said and "Alone" not in said


@pytest.mark.parametrize("edge", [("core.bst", "app.bst"), ("toolchain.bst", "codegen.bst")], ids=["path", "side"])
def test_a_drop_that_never_pays_says_so(capsys, edge):
    projected, said = _say(capsys, [edge])
    assert projected["unlocked_by"]["before_us"] == projected["unlocked_by"]["after_us"]
    assert (
        "  Alone this saves nothing, and nothing more with core.bst, the longest element on the critical path, "
        "made instant.\n"
    ) in said


def test_the_longest_is_passed_over_when_it_is_already_selected(capsys):
    projected, said = _say(capsys, [("core.bst", "app.bst")], fixed=["core"])
    assert projected["unlocked_by"]["element"] == "lib-b.bst"
    assert "the longest other element on the critical path" in said


def test_with_every_path_element_selected_there_is_nothing_to_probe(capsys):
    projected, said = _say(capsys, [("toolchain.bst", "codegen.bst")], fixed=PATH)
    assert projected["saving_us"] == 0 and "unlocked_by" not in projected
    assert "saves nothing" not in said


@pytest.mark.parametrize("shown", [{"removed_us": 1}, {"kept_elements_us": 9}], ids=["removed", "kept"])
def test_silent_beside_a_line_that_shows_a_saving(shown):
    found = {"element": "a.bst", "element_us": 1, "before_us": 5, "after_us": 4}
    projected = {"unlocked_by": found, "baseline_makespan_us": 10, "removed_us": 0}
    assert _unlock_line(projected, []) and not _unlock_line({**projected, **shown}, [])
