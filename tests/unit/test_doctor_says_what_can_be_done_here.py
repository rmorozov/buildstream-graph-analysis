"""UX-3450: `bga doctor` answers reading and taking captures apart, and says what the newest capture cannot answer.

Each case is a store planted by `bga gen-synthetic --store` with one recording removed or one switch written off.
"""

import gzip
import json
import os
import shlex
import shutil
import subprocess
import sys

import pytest

from bga import here
from tools import bga_doctor

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _bga(*argv, cwd):
    # No `bst` on this PATH, whatever the machine has.
    env = {**os.environ, "PYTHONPATH": REPO, "PATH": "/nonexistent"}
    return subprocess.run([sys.executable, "-m", "bga.cli", *argv], cwd=cwd, env=env, capture_output=True, text=True)


@pytest.fixture(scope="module")
def planted(tmp_path_factory):
    root = tmp_path_factory.mktemp("place") / "demo"
    assert _bga("gen-synthetic", "--store", str(root), cwd=REPO).returncode == 0
    return root


@pytest.fixture
def store(planted, tmp_path):
    root = tmp_path / "demo"
    shutil.copytree(planted, root)
    newest = sorted((root / ".bga" / "runs").iterdir())[-1]
    (newest / "host-samples.jsonl").write_text("{}\n")
    return root, newest


def _questions(newest):
    return [gap["question"] for gap in here.answers(str(newest))["cannot"]]


def test_a_machine_that_cannot_build_is_told_it_can_read(store):
    root, newest = store
    done = _bga("doctor", cwd=root)
    assert done.returncode == 1, "the exit code still says whether a capture can be taken"
    lines = done.stdout.splitlines()
    assert lines[3].startswith("  Read a finished capture: yes."), done.stdout
    assert "Take a capture: not yet" in lines[4] and "bst-present" in lines[4]
    assert newest.name in lines[5] and "no recording is missing" in lines[5]


def test_an_install_that_cannot_load_a_reader_does_not_say_yes(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "bga.correlate", None)
    monkeypatch.setattr(bga_doctor, "run_checks", lambda _project=None: [])
    bga_doctor.main([])
    said = capsys.readouterr().out
    assert bga_doctor.what_can_be_done([], None)["read_captures"] is False
    assert "Read a finished capture: no" in said and "bga.correlate" in said


@pytest.mark.parametrize(
    "gone, question, fix",
    [
        ("plane2.json", "bga correlate", "bga capture report"),
        ("plane2.log.gz", "bga timeline", "--no-keep-raw"),
        ("build.log", "bga timeline", None),
        ("run/sources.json", "bga blast", None),
        ("host-samples.jsonl", "memory", None),
    ],
)
def test_a_recording_that_is_not_there_names_what_it_costs(store, gone, question, fix):
    _root, newest = store
    assert _questions(newest) == [], "the control: a whole capture has no gap"
    os.remove(newest / gone)
    [gap] = here.answers(str(newest))["cannot"]
    assert question in gap["question"], gap
    assert (fix in gap["fix"]) if fix else gap["fix"] is None, gap


@pytest.mark.parametrize(
    "line, question, fix",
    [
        ("trace_opens=false", "declared dependencies", "--trace-opens"),
        ("trace_spine=off", "statically linked", "--trace-spine=auto"),
    ],
)
def test_a_switch_that_was_off_is_named(store, line, question, fix):
    _root, newest = store
    (newest / "capture-context.txt").write_text("project=/p\ntrace_opens=true\ntrace_spine=auto\n")
    assert _questions(newest) == []
    key = line.partition("=")[0]
    text = (newest / "capture-context.txt").read_text()
    (newest / "capture-context.txt").write_text("\n".join(line if t.startswith(key) else t for t in text.split("\n")))
    [gap] = here.answers(str(newest))["cannot"]
    assert question in gap["question"] and fix in gap["fix"]


def test_the_command_it_prints_for_a_missing_report_makes_the_report(store):
    planted, _ = store
    root = planted.rename(planted.parent / "a store")  # a path the shell would split
    newest = sorted((root / ".bga" / "runs").iterdir())[-1]
    os.remove(newest / "plane2.json")
    [gap] = here.answers(str(newest))["cannot"]
    _run_as_printed(gap["fix"], root)
    assert f"--project-dir '{root}'" in gap["fix"], "without it the report has no declared-against-used"
    assert _bga("correlate", "@last", cwd=root).returncode == 0 and _questions(newest) == []


def test_a_run_with_a_file_missing_is_not_offered_as_readable(store):
    root, newest = store
    os.remove(newest / "run" / "graph.json")
    said = _bga("doctor", cwd=root).stdout
    assert "cannot be read" in said and "run/graph.json" in said and "bga analyze" not in said


def _run_as_printed(command, cwd):
    """The printed line in a shell, with this tree's `bga`."""
    shell = f'bga() {{ "{sys.executable}" -m bga.cli "$@"; }}\n{command.strip("`")}'
    env = {**os.environ, "PYTHONPATH": REPO}
    done = subprocess.run(["/bin/bash", "-c", shell], cwd=cwd, env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_a_report_that_could_not_be_made_leaves_the_gap(store):
    root, newest = store
    os.remove(newest / "plane2.json")
    command = here.answers(str(newest))["cannot"][0]["fix"]
    whole = (newest / "plane2.log.gz").read_bytes()
    (newest / "plane2.log.gz").write_bytes(whole[: len(whole) // 2])
    with pytest.raises(AssertionError):
        _run_as_printed(command, root)
    assert not (newest / "plane2.json").exists() and _questions(newest)
    (newest / "plane2.json").touch()
    assert _questions(newest), "an empty report is none"


def test_an_uncompressed_raw_log_is_the_raw_log(store):
    _root, newest = store
    (newest / "plane2.log").write_bytes(gzip.decompress((newest / "plane2.log.gz").read_bytes()))
    os.remove(newest / "plane2.log.gz")
    assert _questions(newest) == []


def test_a_capture_that_recorded_no_process_does_not_read_as_whole(store):
    _root, newest = store
    (newest / "plane2.log.gz").write_bytes(gzip.compress(b""))
    [gap] = here.answers(str(newest))["cannot"]
    assert "bga correlate" in gap["question"] and "a cache had them" in gap["why"] and "--fresh-cache" in gap["fix"]
    os.remove(newest / "plane2.log.gz")
    report = json.loads((newest / "plane2.json").read_text())
    (newest / "plane2.json").write_text(json.dumps({**report, "process_count": 0}, indent=1))
    assert here.answers(str(newest))["cannot"][0] == gap, "the report says it where no raw log was kept"


def test_a_raw_log_that_cannot_be_read_is_not_one_that_recorded_nothing(store):
    _root, newest = store
    (newest / "plane2.log.gz").write_bytes(b"not gzip")
    assert _questions(newest) == []


def test_every_snapshot_command_it_prints_names_a_build(store):
    """`bga snapshot --trace-opens` alone is refused: there is nothing to run."""
    from tools.bga_snapshot import create_parser

    _root, newest = store
    (newest / "capture-context.txt").write_text("trace_opens=false\ntrace_spine=off\n")
    os.remove(newest / "plane2.log.gz")
    fixes = [gap["fix"] for gap in here.answers(str(newest))["cannot"]]
    fixes += [gap["fix"] for gap in here.answers(str(newest), "/a store")["cannot"]]
    assert len(fixes) == 6
    for at, fix in enumerate(fixes):
        argv = shlex.split(fix.split("`")[1])
        given = create_parser().parse_args(argv[2:])
        assert argv[:2] == ["bga", "snapshot"] and given.cmd[-2:] == ["build", "TARGET"]
        assert given.project == ("/a store" if at >= 3 else None)


def test_switches_nobody_wrote_down_are_unknown_not_on(store):
    root, newest = store
    assert "switches were not recorded" in _bga("doctor", cwd=root).stdout
    (newest / "capture-context.txt").write_text("trace_opens=true\ntrace_spine=auto\n")
    assert "switches were not recorded" not in _bga("doctor", cwd=root).stdout


def test_a_later_capture_with_no_run_is_named(store):
    root, newest = store
    (newest.parent / "20990101T000000Z").mkdir()
    said = _bga("doctor", cwd=root).stdout
    for run in here.run_store.list_runs(str(root)):
        shutil.rmtree(run)
    alone = _bga("doctor", cwd=root).stdout
    assert "20990101T000000Z holds no finished build" in alone and "No finished capture here yet" in alone
    assert f"Newest finished capture here: {newest.name}" in said and "20990101T000000Z holds no finished build" in said


def test_a_directory_inside_the_project_is_the_project(store):
    root, newest = store
    (root / "elements").mkdir()
    said = _bga("doctor", ".", cwd=root / "elements").stdout
    assert newest.name in said and "`bga analyze @last`" in said


def test_a_store_that_cannot_be_listed_does_not_stop_the_checks(store, monkeypatch, capsys):
    root, _newest = store
    monkeypatch.setattr(here.run_store, "list_snapshots", lambda _p: (_ for _ in ()).throw(PermissionError("denied")))
    monkeypatch.setattr(bga_doctor, "run_checks", lambda _project=None: [])
    assert bga_doctor.main([str(root)]) == 0
    assert "cannot be listed: denied" in capsys.readouterr().out


def test_the_old_name_of_the_run_context_is_read(store):
    _root, newest = store
    (newest / "run" / "run-context.json").rename(newest / "run" / "run_context.json")
    assert here.answers(str(newest))["readable"]


def test_another_projects_newest_is_named_by_its_path(store, tmp_path):
    root, newest = store
    os.remove(newest / "host-samples.jsonl")
    (newest / "capture-context.txt").write_text("trace_opens=false\n")
    said = _bga("doctor", str(root), cwd=tmp_path).stdout
    assert f"`bga snapshot --project {root} --trace-opens -- " in said
    assert f"bga analyze {newest}/run" in said and "@last" not in said
    moved = root.rename(root.parent / "a store")
    said = _bga("doctor", str(moved), cwd=tmp_path).stdout
    assert f"bga analyze '{moved}/.bga/runs/{newest.name}/run'" in said, "the shell would split it"


def test_no_capture_and_no_project_each_get_a_next_command(tmp_path):
    assert "gen-synthetic --store" in _bga("doctor", cwd=tmp_path).stdout
    (tmp_path / "project.conf").write_text("name: p\nmin-version: 2.0\n")
    said = _bga("doctor", cwd=tmp_path).stdout
    assert "No finished capture here yet" in said and "--no-cost`" in said and "`bga churn`" in said
    away = tmp_path / "away"
    away.mkdir()
    (away / "project.conf").write_text("name: q\nmin-version: 2.0\n")
    said = _bga("doctor", str(tmp_path), cwd=away).stdout
    assert f"--no-cost --project {tmp_path}`" in said and f"bga churn {tmp_path}`" in said, "neither runs from here"


def test_the_json_carries_the_same_and_a_preflight_carries_none(store, monkeypatch, capsys):
    root, newest = store
    can = json.loads(_bga("doctor", "--format", "json", cwd=root).stdout)["can"]
    assert can["read_captures"] is True and can["take_captures"] is False and "bst-present" in can["blocked_by"]
    assert can["newest_capture"]["name"] == newest.name and can["newest_capture"]["cannot"] == []
    monkeypatch.setattr("tools.jobserver_preflight.preflight", lambda *_a: [])
    monkeypatch.setattr(bga_doctor, "run_checks", lambda _project=None: [])
    bga_doctor.main([str(root), "--jobserver", "--format", "json"])
    assert json.loads(capsys.readouterr().out)["can"] is None
