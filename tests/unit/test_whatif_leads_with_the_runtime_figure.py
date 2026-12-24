"""UX-3422: a drop that prunes prints the moved-to-runtime figure first and the deletion after it."""

import json
import pathlib

from bga import cli, edge_whatif
from tests.fixtures.topologies import _build, _dependency, _element, _span, write_run_dir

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


def test_with_an_element_made_instant_together_leads_with_the_runtime_figure_too(capsys):
    lines = _lines(capsys, _restructuring(capsys), "--element", "core.bst")
    together = next(i for i, line in enumerate(lines) if line.startswith("  Together: "))
    runtime = next(line for line in lines if line.startswith("  As runtime edges"))
    assert lines[together].endswith("; as runtime edges, every element still built."), lines[together]
    assert lines[together].split(" -> ")[1].split()[0] == runtime.split(" -> ")[1].split()[0]
    assert lines[together + 1].startswith("  Deleted instead: ") and lines[together + 1].endswith(" are not built.")


def test_a_runtime_edge_in_the_drop_says_why_no_runtime_figure(tmp_path, capsys):
    elements = [_element(uid, requested_target=uid == "app.bst") for uid in ("lib.bst", "tool.bst", "app.bst")]
    deps = [_dependency("lib.bst", "app.bst"), _dependency("tool.bst", "app.bst", "runtime")]
    spans = [_span(e["uid"], i * 10_000_000, 10_000_000) for i, e in enumerate(elements)]
    run = write_run_dir(tmp_path / "s", _build(elements, deps, spans, wall_end_us=30_000_000, max_jobs=2))
    said = _said(capsys, "whatif", str(run), "--drop-edge", "lib.bst", "app.bst", "--drop-edge", "tool.bst", "app.bst")
    (line,) = [line for line in said.splitlines() if line.startswith("  Replayed makespan")]
    assert line.endswith("; no runtime figure, tool.bst -> app.bst is already declared runtime"), line


def test_a_deletion_that_ends_later_says_by_how_much():
    projected = {
        "baseline_makespan_us": 10_000_000,
        "makespan_after_us": 12_000_000,
        "kept_elements_us": 9_000_000,
        "pruned": ["a.bst"],
        "elements_before": 4,
    }
    _, deleted = edge_whatif._headline_lines(projected, [], None, [])
    assert deleted == "  Deleted outright: 10.0 s -> 12.0 s, 2.0 s longer, and 1 element is no longer built"
