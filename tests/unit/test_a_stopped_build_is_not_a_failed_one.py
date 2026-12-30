"""UX-4469: an element that a stop cut short did not fail. The log lines are BuildStream 2.8.2's own, from a build
stopped by one SIGINT, one stopped after a real failure, and one that `--on-error terminate` stopped."""

import json
import shutil

import pytest

from bga.analyzer import analyze_run
from bga.compare import compare_runs
from bga.findings import compute_findings
from bga.report.text import format_text
from tools import bst_extract_run as mod

GOLDEN = "tests/fixtures/golden/mixed_task_kinds"
HEAD = "Executing command: bst build long.bst bad.bst\nTargets: long.bst, bad.bst"
FAILED = """\
[--:--:--][8dbbaa55][   build:bad.bst                       ] START   stops/bad/8dbbaa55-build.20261230-221044.log
[--:--:--][8dbbaa55][   build:bad.bst                       ] START   Running commands
[00:00:01][8dbbaa55][   build:bad.bst                       ] FAILURE Running commands
[00:00:01][8dbbaa55][   build:bad.bst                       ] FAILURE Command failed"""
RUNNING = """\
[--:--:--][2ee58559][   build:long.bst                      ] START   stops/long/2ee58559-build.20261230-221039.log
[--:--:--][2ee58559][   build:long.bst                      ] START   Running commands"""
ASKED = "[--:--:--][2ee58559][    main:long.bst                      ] STATUS  Build terminating"
ENDED = """\
[00:00:06][2ee58559][   build:long.bst                      ] FAILURE Running commands
[00:00:06][2ee58559][   build:long.bst                      ] FAILURE {}"""
CODE = "buildbox-run failed with returncode {}"
STOPPED = "[00:00:06][        ][    main:core activity                 ] WARNING Build Terminated"
BROKEN = "[00:00:06][        ][    main:core activity                 ] FAILURE Build"
CUT = (RUNNING, ASKED, ENDED.format(CODE.format(130)))


def _outcome(tmp_path, monkeypatch, *said, code="Return code: 255"):
    monkeypatch.setattr(mod, "extract_graph", lambda *a, **k: {"elements": [], "dependencies": []})
    lines = "\n".join((HEAD, *said, code)).splitlines()
    log = tmp_path / "build.log"
    log.write_text("".join(f"[wrapper][2026-12-30 22:10:{n:02d},000] INFO: {line}\n" for n, line in enumerate(lines)))
    mod.extract_run(str(tmp_path), str(log), str(tmp_path / "run"))
    return json.loads((tmp_path / "run" / "run-context.json").read_text())["build_outcome"]


def _told(outcome):
    return outcome["failed_elements"], outcome["cut_elements"], outcome["interrupted"]


def test_a_stopped_build_has_no_failed_element(tmp_path, monkeypatch):
    assert _told(_outcome(tmp_path, monkeypatch, *CUT, STOPPED)) == ([], ["long.bst"], True)


def test_a_stop_with_nothing_running_is_a_stop(tmp_path, monkeypatch):
    assert _told(_outcome(tmp_path, monkeypatch, STOPPED)) == ([], [], True)


@pytest.mark.parametrize("interrupted", (True, False), ids=("Ctrl-C after it", "--on-error terminate"))
def test_a_real_failure_before_the_stop_is_named_alone(tmp_path, monkeypatch, interrupted):
    outcome = _outcome(tmp_path, monkeypatch, FAILED, *CUT, BROKEN, code="" if interrupted else "Return code: 255")
    assert _told(outcome) == (["bad.bst"], ["long.bst"], interrupted)


@pytest.mark.parametrize(
    "said",
    (
        (RUNNING, ASKED, ENDED.format("Command failed"), STOPPED),
        (RUNNING, ASKED, ENDED.format(CODE.format(1)), STOPPED),
        (RUNNING, ENDED.format(CODE.format(137)), BROKEN),
        (*CUT, RUNNING, ENDED.format(CODE.format(137)), STOPPED),
    ),
    ids=(
        "its own command failed",
        "the runner failed",
        "killed, and no stop asked for",
        "cut, then killed when tried again",
    ),
)
def test_what_the_stop_did_not_end_is_a_failure(tmp_path, monkeypatch, said):
    outcome = _outcome(tmp_path, monkeypatch, *said)
    assert (outcome["failed_elements"], outcome["cut_elements"]) == (["long.bst"], [])


def _run(tmp_path, name, **outcome):
    """A run whose one failed attempt is `outcome`'s element."""
    run = tmp_path / name
    shutil.copytree(GOLDEN, run)
    (run / "expected_output.json").unlink()
    trace = json.loads((run / "trace.json").read_text())
    span = next(span for span in trace["spans"] if "|BUILD|" in span["task_key"])
    span["status"] = "FAILURE"
    (run / "trace.json").write_text(json.dumps(trace))
    uid = span["task_key"].split("|")[0]
    context = json.loads((run / "run-context.json").read_text())
    outcome = {key: [uid] if value == "it" else value for key, value in outcome.items()}
    context["build_outcome"] = {"failed_elements": [], "cut_elements": [], "interrupted": True, **outcome}
    context["build_outcome"]["failed_count"] = len(context["build_outcome"]["failed_elements"])
    (run / "run-context.json").write_text(json.dumps(context))
    return uid, analyze_run(run)


def test_no_reader_is_sent_to_find_why_a_cut_element_failed(tmp_path):
    uid, result = _run(tmp_path, "cut", cut_elements="it")
    findings, text = {f["id"]: f for f in compute_findings(result)}, format_text(result)
    assert "failed-task-time" not in findings and "FAILED" not in text and "ended in FAILURE" not in text
    said = f"1 element was cut short by the stop and did not fail ({uid})"
    assert said in findings["build-failed"]["title"] and text.count(said) >= 2

    uid, result = _run(tmp_path, "failed", failed_elements="it", cut_elements=["other.bst"])
    findings, text = {f["id"]: f for f in compute_findings(result)}, format_text(result)
    assert "failed-task-time" in findings and f"1 element ended in FAILURE ({uid})" in text
    assert "1 element was cut short by the stop and did not fail (other.bst)" in findings["build-failed"]["title"]


def test_a_comparison_says_that_the_build_was_interrupted(tmp_path):
    _run(tmp_path, "cut", cut_elements="it")
    said = compare_runs(tmp_path / "cut", tmp_path / "cut").failed_run_details
    assert [detail["failed_elements"] for detail in said] == [[], []] and all(detail["interrupted"] for detail in said)
