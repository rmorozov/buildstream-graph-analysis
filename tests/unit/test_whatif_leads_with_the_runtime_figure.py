"""UX-3422: a drop that prunes prints the moved-to-runtime figure first and the deletion after it."""

import json
import pathlib

from bga import cli

REPO = pathlib.Path(__file__).resolve().parents[2]
RUN = str(REPO / "tests/fixtures/macro_micro/run")
PLANE2 = str(REPO / "tests/fixtures/macro_micro/plane2.json")


def _said(capsys, *argv):
    assert cli.main(list(argv)) == 0
    return capsys.readouterr().out


def _lines(capsys, edges, *also):
    """The edge answer's lines under its own heading."""
    drops = [word for edge in edges for word in ("--drop-edge", *edge)]
    lines = _said(capsys, "whatif", RUN, *also, *drops).splitlines()
    heading = next(i for i, line in enumerate(lines) if line.startswith("What if these edges were dropped: "))
    return lines[heading + 1 :]


def _restructuring(capsys):
    (found,) = json.loads(_said(capsys, "correlate", RUN, PLANE2, "--format", "json"))["restructuring"]
    return [tuple(edge) for edge in found["edges"]]


def test_the_first_figure_is_the_one_the_advice_gives_and_the_deletion_follows(capsys):
    first, second, *_ = _lines(capsys, _restructuring(capsys))
    assert first.startswith("  As runtime edges: 43.2 s -> 19.1 s (-55.9%); all 11 elements still built"), first
    assert second == "  Deleted outright: 43.2 s -> 3.1 s, and 8 elements are no longer built"


def test_a_drop_that_prunes_nothing_prints_as_before(capsys):
    first, *rest = _lines(capsys, [("lib-a.bst", "lib-b.bst")])
    assert first.startswith("  Replayed makespan: 43.2 s -> 40.2 s ("), first
    assert not [line for line in (first, *rest) if "runtime edges:" in line or "Deleted outright" in line]


def test_the_command_next_to_the_advice_needs_no_line_named(capsys):
    said = _said(capsys, "correlate", RUN, PLANE2)
    assert "  Those 18 edges priced together." in said.splitlines()
