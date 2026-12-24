"""UX-3220: where removing never-read edges saves more than the first fix, `analyze`'s `Next:` leads with `correlate`."""

import json
import pathlib
import shlex
import shutil
from types import SimpleNamespace

import pytest

from bga import cli, findings

REPO = pathlib.Path(__file__).resolve().parents[2]
MACRO = REPO / "tests/fixtures/macro_micro/run"
PLANE2 = REPO / "tests/fixtures/macro_micro/plane2.json"
STEP = "check-the-never-read-edges"


def _said(capsys, argv):
    code = cli.main(argv)
    out = capsys.readouterr().out
    assert code == 0, out[-800:]
    return out


def _next(text):
    """`(reason, argv)` of each printed step."""
    lines = text.split("\nNext:\n", 1)[1].splitlines()
    steps = []
    while len(lines) > 1 and lines[1].startswith("    bga "):
        steps.append((lines[0].strip(), shlex.split(lines[1])))
        lines = lines[2:]
    return steps


def _document(capsys, plane2, *flags):
    return json.loads(_said(capsys, ["analyze", str(MACRO), "--plane2", str(plane2), "--format", "json", *flags]))


def _planted(tmp_path, edit):
    """A copy of the Plane 2 report with `edit` applied."""
    report = json.loads(PLANE2.read_text(encoding="utf-8"))
    edit(report)
    path = tmp_path / "plane2.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    return path


class TestTheRestructuringLeads:
    def test_next_opens_with_it_and_holds_the_replayed_saving(self, capsys):
        join = json.loads(_said(capsys, ["correlate", str(MACRO), str(PLANE2), "--format", "json"]))
        projection = join["restructuring"][0]["projection"]
        assert projection["saving_us"] > 12_050_000, "the fixture no longer holds the larger restructuring"
        (reason, argv), (second, _), *rest = _next(_said(capsys, ["analyze", str(MACRO), "--plane2", str(PLANE2)]))
        assert reason.startswith(
            "18 build edges along the critical path were never read during this build. Without them a replay "
            "finishes in 19.1 s against 43.2 s, 24.1 s less: more than fixing core.bst, 12.1 s. Correlate names them."
        ), reason
        assert f"{projection['saving_us'] / 1e6:.1f} s less" in reason
        assert argv == ["bga", "correlate", str(MACRO)]
        assert "the join can say whether" not in reason, "the look-inside sentence repeats the command's own"
        assert second.startswith("core.bst is the first element to fix, worth 12.1 s"), second
        assert [a for _, a in rest if a == argv] == [], "one command, one step"
        assert "24.1 s" in _said(capsys, argv[1:]), "the command it names shows the saving"

    def test_the_json_carries_the_same_step_first(self, capsys):
        steps = _document(capsys, PLANE2)["next_steps"]
        assert steps[0]["id"] == STEP, [s["id"] for s in steps]
        assert "look-inside-the-element" not in [s["id"] for s in steps]

    def test_a_passed_report_is_passed_on(self, tmp_path, capsys):
        run = tmp_path / "run"
        shutil.copytree(MACRO, run)
        steps = _next(_said(capsys, ["analyze", str(run), "--plane2", str(PLANE2)]))
        assert steps[0][1] == ["bga", "correlate", str(run), str(PLANE2)], steps[0]


class TestItDoesNotLead:
    def test_without_plane_2_the_report_is_as_it_was(self, capsys, monkeypatch):
        argv = ["analyze", str(MACRO), "--no-plane2"]
        said = _said(capsys, argv)
        monkeypatch.setattr(cli, "_attach_restructuring", lambda result: None)
        assert said == _said(capsys, argv)
        assert "never read" not in said and "core.bst is the first thing to fix" in said

    def test_a_smaller_saving_leaves_the_element_first(self, tmp_path, capsys):
        def one_edge(report):
            declared = report["declared_vs_used"]
            declared["unused_candidates"] = [
                c
                for c in declared["unused_candidates"]
                if (c["dependency"], c["element"]) == ("lib-e.bst", "lib-f.bst")
            ]
            assert declared["unused_candidates"], "the fixture's edge is gone"

        steps = _document(capsys, _planted(tmp_path, one_edge))["next_steps"]
        assert steps[0]["reason"].startswith("core.bst is the first thing to fix"), steps[0]
        assert steps[1]["argv"] == ["bga", "correlate", str(MACRO)], steps[1]
        assert STEP not in [s["id"] for s in steps]

    def test_an_unreliable_attribution_prices_nothing(self, tmp_path, capsys):
        def unreliable(report):
            report["element_attribution"] = {"reliable": False, "note": "the uids are not elements"}

        steps = _document(capsys, _planted(tmp_path, unreliable))["next_steps"]
        assert STEP not in [s["id"] for s in steps]

    @pytest.mark.parametrize("section, replayed", [(None, True), ("floors", False)])
    def test_only_the_whole_report_is_replayed(self, section, replayed):
        args = cli.create_parser().parse_args(["analyze", str(MACRO), "--plane2", str(PLANE2)])
        result = cli.analyzed(args, section)
        assert bool(getattr(result, "restructuring", None)) is replayed


def _step(saving_us, worth_us, total_us=100_000_000, element="core.bst", edges=2):
    projection = {"saving_us": saving_us, "projected_us": total_us - saving_us, "replayed_baseline_us": total_us}
    found = {"edges": [["a.bst", "b.bst"]] * edges, "projection": projection}
    result = SimpleNamespace(restructuring=[found], total_duration_us=total_us)
    action = {"saving_us": worth_us, **({"element_uid": element} if element else {})}
    return findings._larger_restructuring(result, [action] if worth_us is not None else [], "RUN", [])


class TestTheThreshold:
    @pytest.mark.parametrize(
        "saving, worth, offered",
        [
            (8_000_000, 7_000_000, True),
            (7_000_000, 7_000_000, False),
            (6_000_000, 7_000_000, False),
            (4_999_999, 1_000_000, False),
            (5_000_000, 1_000_000, True),
            (5_000_000, None, True),
        ],
    )
    def test_it_beats_the_first_action_and_a_twentieth_of_the_build(self, saving, worth, offered):
        assert bool(_step(saving, worth)) is offered

    def test_with_no_element_leading_nothing_is_compared(self):
        reason = _step(8_000_000, 7_000_000, element=None)["reason"]
        assert "more than" not in reason and "8.0 s less. Correlate names them." in reason, reason

    def test_one_edge_is_one_edge(self):
        reason = _step(8_000_000, None, edges=1)["reason"]
        assert reason.startswith("1 build edge along the critical path was never read"), reason
        assert "Without it a replay" in reason
