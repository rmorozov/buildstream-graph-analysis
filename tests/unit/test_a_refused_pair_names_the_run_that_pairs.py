"""UX-3224: a run_mode refusal names the stored run that pairs; a bare stamp resolves."""

import json
import pathlib
import re
import shlex
import shutil

import pytest

from bga import cli, findings, run_store
from tools import bga_timeline

REPO = pathlib.Path(__file__).resolve().parents[2]
MACRO = REPO / "tests/fixtures/macro_micro/run"
PLANE2 = REPO / "tests/fixtures/macro_micro/plane2.json"
ONE, TWO, THREE, FOUR = (f"2026010{day}T000000Z" for day in (1, 2, 3, 4))
PAIRS = re.compile(r"Next: (\S+) is the newest earlier \w+ run and pairs with this one: (bga .*) — run it in (.*)\.$")


def _run(run, kind):
    """`run` as a `full`, `incremental`, `failed` full or `elsewhere` (another project's graph) capture."""
    path = run / "run-context.json"
    context = json.loads(path.read_text(encoding="utf-8"))
    if kind == "incremental":
        context["queue_summary"]["build"] = {"processed": 2, "skipped": 9, "failed": 0}
    if kind == "failed":
        context["build_outcome"] = {"failed_elements": ["app.bst"], "failed_count": 1}
    path.write_text(json.dumps(context), encoding="utf-8")
    if kind == "elsewhere":
        for name in ("graph.json", "trace.json"):
            file = run / name
            file.write_text(file.read_text(encoding="utf-8").replace(".bst", "-other.bst"), encoding="utf-8")


def _store(tmp_path, monkeypatch, kinds):
    project = tmp_path / "project"
    for stamp, kind in zip((ONE, TWO, THREE, FOUR), kinds):
        snapshot = project / ".bga" / "runs" / stamp
        shutil.copytree(MACRO, snapshot / "run")
        shutil.copy(PLANE2, snapshot / "plane2.json")
        _run(snapshot / "run", kind)
    (project / "project.conf").write_text("name: next\nmin-version: 2.0\n", encoding="utf-8")
    monkeypatch.chdir(project)
    return project


def _said(capsys, argv):
    code = cli.main(argv)
    said = capsys.readouterr()
    return code, said.out, said.err


def _next_line(capsys, argv):
    code, _out, err = _said(capsys, argv)
    assert code != 0 and "Refusing to compare" in err, err
    (line,) = [line.strip() for line in err.splitlines() if line.strip().startswith("Next: ")]
    return line


class TestTheRefusalNamesAStoredRun:
    @pytest.mark.parametrize(
        "kinds, pairs",
        [
            (("full", "incremental", "full"), ONE),
            (("full", "failed", "incremental", "full"), ONE),
            (("full", "elsewhere", "incremental", "full"), ONE),
            (("full", "full", "incremental", "full"), TWO),
        ],
        ids=["full-incremental-full", "past-a-failed-run", "past-another-project", "the-newest"],
    )
    def test_the_printed_command_runs_and_pairs(self, tmp_path, monkeypatch, capsys, kinds, pairs):
        project = _store(tmp_path, monkeypatch, kinds)
        found = PAIRS.match(_next_line(capsys, ["compare", "@prev", "@last"]))
        assert found, "the refusal names no run"
        stamp, command, where = found.groups()
        assert (stamp, where) == (pairs, str(project))
        monkeypatch.chdir(where)
        code, _out, err = _said(capsys, shlex.split(command)[1:])
        assert code == 0 and "Refusing" not in err, err

    def test_the_candidate_is_named_by_its_own_stamp(self, tmp_path, monkeypatch, capsys):
        _store(tmp_path, monkeypatch, ("incremental", "full", "incremental", "full"))
        line = _next_line(capsys, ["compare", "@" + TWO, "@" + THREE])
        assert f"bga compare @{ONE} @{THREE} " in line, line

    def test_analyze_names_the_same_run(self, tmp_path, monkeypatch, capsys):
        _store(tmp_path, monkeypatch, ("full", "failed", "incremental", "full"))
        out = _said(capsys, ["analyze", "@last"])[1]
        assert f"bga compare @{ONE} @last" in out, out[-900:]

    @pytest.mark.parametrize(
        "kinds, says",
        [
            (
                ("full", "incremental"),
                "the next incremental snapshot pairs with this one; for a run that pairs with a full baseline: "
                "bga snapshot --fresh-cache -- bst build all.bst",
            ),
            (
                ("incremental", "full"),
                "no earlier full run is stored; for one that pairs with this: "
                "bga snapshot --fresh-cache -- bst build all.bst",
            ),
        ],
        ids=["incremental-candidate", "full-candidate"],
    )
    def test_with_none_stored_the_capture_that_makes_one(self, tmp_path, monkeypatch, capsys, kinds, says):
        _store(tmp_path, monkeypatch, kinds)
        assert _next_line(capsys, ["compare", "@prev", "@last"]) == "Next: " + says

    def test_a_wrapper_build_is_named_as_it_was_run(self, tmp_path, monkeypatch, capsys):
        project = _store(tmp_path, monkeypatch, ("incremental", "full"))
        context = project / ".bga" / "runs" / TWO / "capture-context.txt"
        context.write_text("command=./build.sh all.bst\n", encoding="utf-8")
        line = _next_line(capsys, ["compare", "@prev", "@last"])
        assert line.endswith("bga snapshot --fresh-cache -- ./build.sh all.bst"), line

    def test_outside_a_store_no_stored_run_is_named(self, tmp_path, monkeypatch, capsys):
        project = _store(tmp_path, monkeypatch, ("full", "incremental", "full"))
        for name, stamp in (("warm", TWO), ("cold", THREE)):
            shutil.copytree(project / ".bga" / "runs" / stamp / "run", tmp_path / name)
        line = _next_line(capsys, ["compare", str(tmp_path / "warm"), str(tmp_path / "cold")])
        assert line.startswith("Next: no earlier full run is stored; "), line

    def test_the_helper_answers_only_for_an_earlier_run(self, tmp_path, monkeypatch):
        project = str(_store(tmp_path, monkeypatch, ("incremental", "full", "full")))
        assert findings.newest_run_of_mode(project, "full", TWO) is None
        assert findings.newest_run_of_mode(project, "full", THREE) == TWO


class TestABareStampResolves:
    def test_compare_takes_it(self, tmp_path, monkeypatch, capsys):
        _store(tmp_path, monkeypatch, ("full", "incremental", "full"))
        code, _out, err = _said(capsys, ["compare", ONE, "@last"])
        assert code == 0, err

    def test_every_member_of_the_snapshot(self, tmp_path, monkeypatch):
        project = _store(tmp_path, monkeypatch, ("full", "full"))
        snapshot = project / ".bga" / "runs" / ONE
        assert run_store.resolve(ONE) == str(snapshot / "run")
        assert run_store.resolve_plane2(ONE) == str(snapshot / "plane2.json")
        (snapshot / "analyze.json").write_text("{}", encoding="utf-8")
        assert run_store.resolve_member(ONE, "analyze.json") == str(snapshot / "analyze.json")

    def test_timeline_takes_it(self, tmp_path, monkeypatch, capsys):
        project = _store(tmp_path, monkeypatch, ("full", "full"))
        assert bga_timeline.main([ONE]) == 2  # the fixture kept no build.log
        err = capsys.readouterr().err
        assert err.startswith(f"Error: {project / '.bga' / 'runs' / ONE}: no build.log"), err

    def test_a_path_of_that_name_wins(self, tmp_path, monkeypatch):
        project = _store(tmp_path, monkeypatch, ("full", "full"))
        (project / ONE).mkdir()
        assert run_store.resolve(ONE) == ONE

    def test_an_unknown_stamp_is_still_a_missing_path(self, tmp_path, monkeypatch, capsys):
        _store(tmp_path, monkeypatch, ("full", "full"))
        code, _out, err = _said(capsys, ["compare", FOUR, "@last"])
        assert code != 0 and f"baseline directory does not exist: {FOUR}" in err, err
