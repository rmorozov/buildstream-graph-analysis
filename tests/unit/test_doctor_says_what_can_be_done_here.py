"""UX-3450: `bga doctor` answers reading and taking captures apart, and says what the newest capture cannot answer.

Each case is a store planted by `bga gen-synthetic --store` with one recording removed or one switch written off.
"""

import json
import os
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
    assert newest.name in lines[5] and "every recording" in lines[5]


def test_an_install_that_cannot_load_a_reader_does_not_say_yes(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "bga.correlate", None)
    monkeypatch.setattr(bga_doctor, "run_checks", lambda _project=None: [])
    bga_doctor.main([])
    said = capsys.readouterr().out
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
    root, newest = store
    os.remove(newest / "plane2.json")
    [gap] = here.answers(str(newest))["cannot"]
    argv, _, report = gap["fix"].strip("`").partition(" > ")
    made = _bga(*argv.split()[1:], cwd=root)
    assert made.returncode == 0, made.stderr
    with open(report, "w", encoding="utf-8") as handle:
        handle.write(made.stdout)
    assert _bga("correlate", "@last", cwd=root).returncode == 0 and _questions(newest) == []


def test_a_run_with_a_file_missing_is_not_offered_as_readable(store):
    root, newest = store
    os.remove(newest / "run" / "graph.json")
    said = _bga("doctor", cwd=root).stdout
    assert "cannot be read" in said and "run/graph.json" in said and "bga analyze" not in said


def test_another_projects_newest_is_named_by_its_path(store, tmp_path):
    root, newest = store
    os.remove(newest / "host-samples.jsonl")
    said = _bga("doctor", str(root), cwd=tmp_path).stdout
    assert f"bga analyze {newest}/run" in said and "@last" not in said


def test_no_capture_and_no_project_each_get_a_next_command(tmp_path):
    assert "gen-synthetic --store" in _bga("doctor", cwd=tmp_path).stdout
    (tmp_path / "project.conf").write_text("name: p\nmin-version: 2.0\n")
    said = _bga("doctor", cwd=tmp_path).stdout
    assert "No capture here yet" in said and "--no-cost" in said


def test_the_json_carries_the_same_and_a_preflight_carries_none(store, monkeypatch, capsys):
    root, newest = store
    can = json.loads(_bga("doctor", "--format", "json", cwd=root).stdout)["can"]
    assert can["read_captures"] is True and can["take_captures"] is False and "bst-present" in can["blocked_by"]
    assert can["newest_capture"]["name"] == newest.name and can["newest_capture"]["cannot"] == []
    monkeypatch.setattr("tools.jobserver_preflight.preflight", lambda *_a: [])
    monkeypatch.setattr(bga_doctor, "run_checks", lambda _project=None: [])
    bga_doctor.main([str(root), "--jobserver", "--format", "json"])
    assert json.loads(capsys.readouterr().out)["can"] is None
