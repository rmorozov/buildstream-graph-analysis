"""UX-3224: a run_mode refusal names the stored run that pairs; a bare stamp resolves."""

import json
import pathlib
import re
import shlex
import shutil

import pytest

from bga import cli, findings, producer, run_store
from bga.ingest import loader
from tools import bga_timeline

REPO = pathlib.Path(__file__).resolve().parents[2]
MACRO = REPO / "tests/fixtures/macro_micro/run"
PLANE2 = REPO / "tests/fixtures/macro_micro/plane2.json"
ONE, TWO, THREE, FOUR = (f"2026010{day}T000000Z" for day in (1, 2, 3, 4))
PAIRS = re.compile(r"Next: (\S+) is the newest earlier \w+ run that pairs with this one: (bga .*) — run it in (.*)\.$")


BROKEN = {
    "graph-array": ("graph.json", "[]"),
    "graph-null": ("graph.json", '{"elements": null}'),
    "trace-cut": ("trace.json", '{"events": ['),
    "context-array": ("run-context.json", "[]"),
    "context-odd": ("run-context.json", '{"wall_clock": [], "queue_summary": 3}'),
}


def _run(run, kind):
    """`run` as a `full` capture, or the `+`-joined kinds of `BROKEN` and `incremental`, `failed`, `elsewhere`."""
    path = run / "run-context.json"
    context = json.loads(path.read_text(encoding="utf-8"))
    kinds = kind.split("+")
    if "stamped" in kinds:
        context["producer"] = producer.stamp()
    if "incremental" in kinds:
        context["queue_summary"]["build"] = {"processed": 2, "skipped": 9, "failed": 0}
    if "failed" in kinds:
        context["build_outcome"] = {"failed_elements": ["app.bst"], "failed_count": 1}
    if "moved" in kinds:
        context["producer"] = {"tool": "bga", "version": "0.0", "contracts": ["analyze/v1", "host/v1"]}
    path.write_text(json.dumps(context), encoding="utf-8")
    for name, (file, text) in BROKEN.items():
        if name in kinds:
            (run / file).write_text(text, encoding="utf-8")
    if "elsewhere" in kinds:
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
            (("full+moved", "incremental+moved", "full+moved"), ONE),
        ],
        ids=["full-incremental-full", "past-a-failed-run", "past-another-project", "the-newest", "one-older-bga"],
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

    def test_analyze_names_a_stored_pair_of_an_older_bga(self, tmp_path, monkeypatch, capsys):
        _store(tmp_path, monkeypatch, ("full+moved", "incremental+moved", "full+moved"))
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
        project = _store(tmp_path, monkeypatch, kinds)
        assert _next_line(capsys, ["compare", "@prev", "@last"]) == f"Next: {says} — run it in {project}."

    def test_a_wrapper_build_is_named_as_it_was_run(self, tmp_path, monkeypatch, capsys):
        project = _store(tmp_path, monkeypatch, ("incremental", "full"))
        context = project / ".bga" / "runs" / TWO / "capture-context.txt"
        context.write_text("command=./build.sh all.bst\n", encoding="utf-8")
        line = _next_line(capsys, ["compare", "@prev", "@last"])
        assert line.endswith(f"bga snapshot --fresh-cache -- ./build.sh all.bst — run it in {project}."), line

    def test_outside_a_store_no_stored_run_is_named(self, tmp_path, monkeypatch, capsys):
        project = _store(tmp_path, monkeypatch, ("full", "incremental", "full"))
        for name, stamp in (("warm", TWO), ("cold", THREE)):
            shutil.copytree(project / ".bga" / "runs" / stamp / "run", tmp_path / name)
        line = _next_line(capsys, ["compare", str(tmp_path / "warm"), str(tmp_path / "cold")])
        assert line == "Next: for one that pairs with this: bga snapshot --fresh-cache -- bst build all.bst", line

    def test_the_helper_answers_only_for_an_earlier_run(self, tmp_path, monkeypatch):
        project = str(_store(tmp_path, monkeypatch, ("incremental", "full", "full")))
        assert findings.newest_run_of_mode(project, "full", TWO) is None
        assert findings.newest_run_of_mode(project, "full", THREE) == TWO


CAPTURE = "bga snapshot --fresh-cache -- bst build all.bst"


class TestOnlyAPairThatIsAVerdictIsAdvised:
    def test_an_incomplete_candidate_is_given_no_comparison(self, tmp_path, monkeypatch, capsys):
        project = _store(tmp_path, monkeypatch, ("full", "incremental", "full+failed"))
        assert _next_line(capsys, ["compare", "@prev", "@last"]) == (
            "Next: the candidate build did not complete, so no comparison with it is a measurement; "
            f"capture one that completes: {CAPTURE} — run it in {project}."
        )
        assert findings.newest_run_of_mode(str(project), "full", THREE) is None

    @pytest.mark.parametrize("last", ["full+failed", "incremental+failed", "full+context-array"])
    def test_analyze_of_an_incomplete_run_advises_none(self, tmp_path, monkeypatch, capsys, last):
        project = _store(tmp_path, monkeypatch, ("full", last))
        assert findings._compare_step(str(project)) is None

    @pytest.mark.parametrize(
        "older, why",
        [
            ("full+failed", "did not complete"),
            ("full+elsewhere", "built a different element set"),
            ("full+moved", "was measured under other published contracts"),
            ("full+graph-array", "cannot be read"),
            ("full+trace-cut", "cannot be read"),
        ],
    )
    def test_a_stored_run_that_cannot_pair_is_said_to_be_stored(self, tmp_path, monkeypatch, capsys, older, why):
        project = _store(tmp_path, monkeypatch, (older, "incremental+stamped", "full+stamped"))
        assert _next_line(capsys, ["compare", "@prev", "@last"]) == (
            f"Next: {ONE}, the newest earlier full run, {why}; for one that pairs with this: {CAPTURE}"
            f" — run it in {project}."
        )
        assert findings.newest_run_of_mode(str(project), "full", THREE) is None

    def test_the_trace_of_a_run_that_cannot_pair_is_not_read(self, tmp_path, monkeypatch):
        project = _store(tmp_path, monkeypatch, ("full", "full+elsewhere", "incremental", "full"))
        read, load = [], loader.load_trace
        monkeypatch.setattr(loader, "load_trace", lambda path: read.append(path.parts[-3]) or load(path))
        assert findings.newest_run_of_mode(str(project), "full", FOUR) == ONE
        assert read == [ONE]

    def test_an_unreadable_context_is_not_none_stored(self, tmp_path, monkeypatch, capsys):
        _store(tmp_path, monkeypatch, ("full+context-array", "incremental", "full"))
        line = _next_line(capsys, ["compare", "@prev", "@last"])
        assert line.startswith(f"Next: the stored run {ONE} cannot be read; "), line

    @pytest.mark.parametrize("broken", sorted(BROKEN))
    def test_a_malformed_older_run_breaks_no_command(self, tmp_path, monkeypatch, capsys, broken):
        _store(tmp_path, monkeypatch, (f"full+{broken}", "incremental", "full"))
        code, out, err = _said(capsys, ["analyze", "@last"])
        assert code == 0 and f"@{ONE}" not in out, err
        code, _out, err = _said(capsys, ["compare", "@prev", "@last"])
        assert "Refusing to compare" in err and code == 6, err

    @pytest.mark.parametrize("prev", ["full+failed", "full+elsewhere"])
    def test_analyze_passes_over_a_previous_run_that_is_no_baseline(self, tmp_path, monkeypatch, prev):
        project = _store(tmp_path, monkeypatch, ("full", prev, "full"))
        step = findings._compare_step(str(project))
        assert step["argv"] == ["bga", "compare", f"@{ONE}", "@last"], step
        assert step["reason"].startswith("@prev "), step

    def test_analyze_of_another_bgas_run_advises_none(self, tmp_path, monkeypatch):
        project = _store(tmp_path, monkeypatch, ("full+moved", "full+moved"))
        assert findings._compare_step(str(project)) is None

    def test_moved_contracts_promise_no_pair_from_one_capture(self, tmp_path, monkeypatch, capsys):
        _store(tmp_path, monkeypatch, ("incremental+moved", "full+moved"))
        line = _next_line(capsys, ["compare", "@prev", "@last"])
        assert "no new capture pairs with this one" in line and "capture both sides again: " in line, line

    def test_the_capture_is_quoted_and_carries_the_recorded_build(self, tmp_path, monkeypatch, capsys):
        project = _store(tmp_path, monkeypatch, ("incremental", "full"))
        build = ["bst", "-o", "note", "a b", "build", "--builders", "8", "all.bst"]
        context = project / ".bga" / "runs" / TWO / "capture-context.txt"
        context.write_text(
            f"command={' '.join(build)}\nargv={json.dumps(build)}\njobserver: fifo 4\n", encoding="utf-8"
        )
        line = _next_line(capsys, ["compare", "@prev", "@last"])
        command = line.split(": ", 2)[-1].split(" — ")[0]
        assert shlex.split(command) == ["bga", "snapshot", "--fresh-cache", "--jobserver", "4", "--", *build], line

    def test_the_refusal_is_in_plain_words(self, tmp_path, monkeypatch, capsys):
        _store(tmp_path, monkeypatch, ("full", "incremental"))
        err = _said(capsys, ["compare", "@prev", "@last"])[2]
        assert "candidate is an incremental run" in err and "UX-" not in err, err


def _capture(text):
    """The `bga snapshot` command `text` prints, as argv."""
    return shlex.split(re.search(r"bga snapshot .*?(?= — run it in |$)", text).group())


class TestTheTwoCapturesOfOneRunAgree:
    """UX-3224: the refusal and `analyze`'s measure-again step say one command for one run."""

    @pytest.mark.parametrize("recorded", [False, True], ids=["plain", "fresh-recorded"])
    @pytest.mark.parametrize("ending", ["", "+failed"], ids=["complete", "incomplete"])
    @pytest.mark.parametrize("mode, other", [("full", "incremental"), ("incremental", "full")])
    def test_the_refusal_captures_as_analyze_does(self, tmp_path, monkeypatch, capsys, mode, other, ending, recorded):
        project = _store(tmp_path, monkeypatch, (other, mode + ending))
        context = project / ".bga" / "runs" / TWO / "capture-context.txt"
        context.write_text("command=bst build all.bst\n" + ("fresh_cache: yes\n" if recorded else ""), encoding="utf-8")
        refused = _capture(_next_line(capsys, ["compare", "@prev", "@last"]))
        steps = json.loads(_said(capsys, ["analyze", "@last", "--format", "json"])[1])["next_steps"]
        (again,) = [step["argv"] for step in steps if step["id"] == "measure-again"]
        assert ("--fresh-cache" in again) is (mode == "full" or recorded)
        if mode == "incremental" and not ending and not recorded:
            # The one command for another purpose: a run to pair with the full baseline.
            again = [*again[:2], "--fresh-cache", *again[2:]]
        assert refused == again

    def test_a_newer_failed_run_is_not_called_older(self, tmp_path, monkeypatch, capsys):
        _store(tmp_path, monkeypatch, ("full", "full+failed", "incremental", "full"))
        line = _next_line(capsys, ["compare", "@prev", "@last"])
        assert f"{ONE} is the newest earlier full run that pairs with this one: " in line, line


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
