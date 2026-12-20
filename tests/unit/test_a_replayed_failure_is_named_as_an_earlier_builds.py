"""UX-2226: a failure bst replayed from its cache is an earlier build's error, and the report says so.

Without `--retry-failed` bst lists the element `failed` in its Pipeline header, runs no sandbox and
reprints the cached error; a fresh failure of the same element is listed `waiting` or `buildable`.
`REAL` holds BuildStream 2.8.0's three logs of one failing element, paths and hashes made neutral;
the several-element case is synthetic, shaped like them.
"""

import json
import pathlib
import shutil

import pytest

from bga.analyzer import analyze_run
from bga.findings import compute_findings
from bga.report.text import format_text
from tools import bst_extract_run as mod

GOLDEN = "tests/fixtures/golden/mixed_task_kinds"
REAL = pathlib.Path("tests/fixtures/replayed_failure_280")  # c1 fresh, c2noflag replayed, c2retry --retry-failed
KEY = "b7650ea4f517da6730f5f68654b43453348d731c608997030648e92199b31e3e"

HEAD = """\
BuildStream Version 2.8.0
    Session Start: Sunday, 20-12-2026 at 11:29:30
    Project:       proj (/work/proj)
    Targets:       {targets}

Project: proj

Pipeline
      cached e9f5de90bda740f8c004f5721674ed6a1eab93f118206323563d740d116f5dcd runtime.bst
"""
TASK = """\
[--:--:--][{h}][   build:{element:<30}] START   proj/fail/{h}-build.20261220-112930.log
[00:00:00][{h}][   build:{element:<30}] FAILURE Command failed
"""
TAIL = """
[00:00:00][        ][    main:core activity                 ] FAILURE Build

Pipeline Summary
    Build Queue: processed 0, skipped 1, failed {n}
"""


def _log(states):
    """`states` is `{element: header state word}`; every element's task ends in FAILURE."""
    entries = "".join(f"{state:>11} {KEY} {element}\n" for element, state in states.items())
    tasks = "".join(TASK.format(h=f"{i:08x}", element=e) for i, e in enumerate(states))
    head = HEAD.format(targets=", ".join(states))
    return head + entries + "=" * 79 + "\n" + tasks + TAIL.format(n=len(states))


def _outcome(tmp_path, monkeypatch, states):
    """`states` a `_log` dict, or the name of one of the `REAL` logs."""
    monkeypatch.setattr(mod, "extract_graph", lambda *a, **k: {"elements": [], "dependencies": []})
    log = tmp_path / "build.log"
    log.write_text((REAL / f"{states}.txt").read_text() if isinstance(states, str) else _log(states))
    mod.extract_run(str(tmp_path), str(log), str(tmp_path / "run"), log_format="raw")
    return json.loads((tmp_path / "run" / "run-context.json").read_text())["build_outcome"]


def _report(tmp_path, outcome):
    run = tmp_path / "golden"
    shutil.copytree(GOLDEN, run)
    (run / "expected_output.json").unlink()
    context = json.loads((run / "run-context.json").read_text())
    context["build_outcome"] = outcome
    (run / "run-context.json").write_text(json.dumps(context))
    result = analyze_run(run)
    return compute_findings(result)[0]["title"], format_text(result)


def test_a_cached_failure_is_listed_as_replayed(tmp_path, monkeypatch):
    outcome = _outcome(tmp_path, monkeypatch, "c2noflag")

    assert outcome["failed_elements"] == ["fail.bst"]
    assert outcome["replayed_failures"] == ["fail.bst"]


@pytest.mark.parametrize("log", ["c1", "c2retry"])
def test_a_fresh_failure_stays_a_failure(tmp_path, monkeypatch, log):
    outcome = _outcome(tmp_path, monkeypatch, log)

    assert outcome["failed_elements"] == ["fail.bst"]
    assert outcome["replayed_failures"] == []


def test_the_headline_and_the_report_name_the_replay_first(tmp_path, monkeypatch):
    headline, text = _report(tmp_path, _outcome(tmp_path, monkeypatch, "c2noflag"))

    assert headline.startswith("fail.bst's failure was replayed from BuildStream's cache")
    assert "`bst build --retry-failed`" in headline
    assert "no sandbox ran for it under this capture" in headline
    assert "THIS BUILD FAILED: 1 element" in headline
    assert text.index("was replayed from BuildStream's cache") < text.index("THIS BUILD DID NOT FINISH")


def test_a_fresh_failure_is_not_called_a_replay(tmp_path, monkeypatch):
    headline, text = _report(tmp_path, _outcome(tmp_path, monkeypatch, "c1"))

    assert headline.startswith("THIS BUILD FAILED")
    assert "replayed" not in headline
    assert "from BuildStream's cache" not in text


def test_several_replays_are_named_together_and_only_the_replays(tmp_path, monkeypatch):
    states = {
        "a.bst": "failed",
        "junction.bst:sub/x.bst": "failed",
        "fresh.bst": "waiting",
        "c.bst": "failed",
        "d.bst": "failed",
    }
    outcome = _outcome(tmp_path, monkeypatch, states)
    headline, text = _report(tmp_path, outcome)

    assert outcome["replayed_failures"] == ["a.bst", "c.bst", "d.bst", "junction.bst:sub/x.bst"]
    assert headline.startswith("The failures of a.bst, c.bst, d.bst, ... were replayed from BuildStream's cache")
    assert "fresh.bst" not in headline.split("THIS BUILD FAILED")[0]
    assert "reruns them." in headline
    assert "no sandbox ran for them under this capture" in headline
    assert text.index("were replayed from BuildStream's cache") < text.index("THIS BUILD DID NOT FINISH")


def test_a_junction_element_is_named_whole_when_it_is_the_one_replay(tmp_path, monkeypatch):
    headline, _text = _report(tmp_path, _outcome(tmp_path, monkeypatch, {"junction.bst:sub/x.bst": "failed"}))

    assert headline.startswith("junction.bst:sub/x.bst's failure was replayed")
