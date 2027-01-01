"""UX-4469: an element that a stop cut short did not fail. The log lines are BuildStream 2.8.2's own, from a build
stopped by one SIGINT, one stopped after a real failure, and one that `--on-error terminate` stopped."""

import json
import shutil

import pytest

from bga.analyzer import analyze_run
from bga.cli import main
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


def test_a_log_that_ends_before_the_last_line_is_a_stop(tmp_path, monkeypatch):
    assert _told(_outcome(tmp_path, monkeypatch, *CUT)) == ([], ["long.bst"], True)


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


AGAIN = ("Return code: 255", HEAD)
BUILT = f"{RUNNING}\n{ENDED.format('Build')}".replace("FAILURE", "SUCCESS")


@pytest.mark.parametrize(
    "said, told",
    (
        ((*CUT, STOPPED, *AGAIN, BUILT), ([], [], False)),
        ((STOPPED, *AGAIN, BUILT), ([], [], False)),
        ((*CUT, STOPPED, *AGAIN), ([], ["long.bst"], True)),
        ((*CUT, STOPPED, *AGAIN, BUILT.replace("build:", "fetch:"), STOPPED), ([], ["long.bst"], True)),
        ((RUNNING, ASKED, STOPPED, *AGAIN, RUNNING, ENDED.format(CODE.format(137)), BROKEN), (["long.bst"], [], False)),
    ),
    ids=(
        "built by the second",
        "nothing ran in the first",
        "not built by the second",
        "only fetched by the second",
        "killed in the second",
    ),
)
def test_a_second_build_in_one_log_answers_for_itself(tmp_path, monkeypatch, said, told):
    assert _told(_outcome(tmp_path, monkeypatch, *said, code="Return code: 0")) == told


def _run(tmp_path, name, queues=None, **outcome):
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
    if queues:  # and one element that the cache had
        context["queue_summary"], graph = queues, json.loads((run / "graph.json").read_text())
        graph["elements"].append({"uid": "seed.bst"})
        graph["dependencies"].append({"predecessor": "seed.bst", "successor": "base.bst", "dependency_type": "build"})
        (run / "graph.json").write_text(json.dumps(graph))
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


def test_the_extraction_says_that_none_of_them_failed(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(mod, "extract_graph", lambda *a, **k: {"elements": [], "dependencies": []})
    log = tmp_path / "build.log"
    lines = "\n".join((HEAD, *CUT, STOPPED, "Return code: 255")).splitlines()
    log.write_text("".join(f"[wrapper][2026-12-30 22:10:{n:02d},000] INFO: {line}\n" for n, line in enumerate(lines)))
    warned = " ".join(mod.extract_run(str(tmp_path), str(log), str(tmp_path / "run"))["warnings"])
    assert "1 element(s) were cut short when the build stopped (long.bst); none of them failed by itself" in warned
    assert "FAILED" not in warned


def test_a_comparison_says_that_the_build_was_interrupted(tmp_path, capsys):
    runs = [tmp_path / name for name in ("before", "after") if _run(tmp_path, name, cut_elements="it")]
    said = compare_runs(*runs).failed_run_details
    assert [detail["failed_elements"] for detail in said] == [[], []] and all(detail["interrupted"] for detail in said)
    assert main(["compare", *map(str, runs), "--fail-on-regression"]) == 6
    assert "FAILED: baseline: interrupted" in capsys.readouterr().err


def test_an_element_with_no_task_is_not_called_cached_after_a_stop(tmp_path):
    """`UX-55` calls the path's elements without a task cached where the build ran to its end."""
    queues = {"build": {"processed": 4, "skipped": 1}}
    ended = _run(tmp_path, "ended", queues, interrupted=False)[1]
    stopped = _run(tmp_path, "stopped", queues, cut_elements="it")[1]
    assert [r.confidence["critical_path_cached"] for r in (ended, stopped)] == [["seed.bst"], []]


QUEUE = "Pipeline Summary\n    Total:       8\n    Build Queue: processed 4, skipped {}, failed 0"


@pytest.mark.parametrize("skipped, cached", ((2, 1), (1, 0), (0, 0)))
def test_a_cut_element_is_not_counted_as_cached(tmp_path, monkeypatch, skipped, cached):
    """`UX-4683`: BuildStream's build queue counts a job that the stop ended as skipped, where it counts the cached."""
    _outcome(tmp_path, monkeypatch, *CUT, STOPPED, QUEUE.format(skipped))
    context = json.loads((tmp_path / "run" / "run-context.json").read_text())
    assert context["queue_summary"]["build"] == {"processed": 4, "skipped": cached, "failed": 0, "cut": 1}


def test_the_cached_of_a_finished_build_stay(tmp_path, monkeypatch):
    _outcome(tmp_path, monkeypatch, BUILT, QUEUE.format(2), code="Return code: 0")
    context = json.loads((tmp_path / "run" / "run-context.json").read_text())
    assert context["queue_summary"]["build"] == {"processed": 4, "skipped": 2, "failed": 0}


@pytest.mark.parametrize("queue, cached", (({"skipped": 1, "cut": 1}, 1), ({"skipped": 2}, 2)), ids=("now", "before"))
def test_the_cut_are_scheduled_once(tmp_path, queue, cached):
    """A run extracted before the key `cut` still has them in `skipped`."""
    queues = {"build": {"processed": 4, "failed": 0, **queue}}
    result = _run(tmp_path, "cut", queues, cut_elements="it")[1]
    (said,) = [row for row in result.violations if row["type"] == "build_failed"]
    assert (said["built_count"], said["cached_count"], said["scheduled_count"]) == (4, cached, 6)
