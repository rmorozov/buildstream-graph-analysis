"""UX-4003: `prune` spares a capture, and the run it is compared with, until `bga snapshot` ends.

The tracer is a stub that leaves a finished run; the prune runs inside the command, at the step each test names.
"""

import json
import os
import re
import subprocess
import sys

import pytest

from bga import run_store
from tools import bga_snapshot
from tools.bga_snapshot import CAPTURE_PID_NAME, _prune, main

REPO = os.path.dirname(os.path.dirname(bga_snapshot.__file__))
OLD, LATER = "20260101T000001Z", ("29990101T000001Z", "29990101T000002Z")


def _run(project, name, **outcome):
    run = os.path.join(run_store.runs_dir(project), name, "run")
    os.makedirs(run)
    with open(os.path.join(run, "run-context.json"), "w") as handle:
        json.dump({"build_outcome": outcome}, handle)
    return os.path.dirname(run)


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A project whose `bst` answers its version and whose captures leave a finished run and no analysis."""
    import tools.bst_native_build_tracer as tracer

    root, stub = tmp_path / "proj", tmp_path / "bin" / "bst"
    root.mkdir()
    stub.parent.mkdir()
    (root / "project.conf").write_text("name: p\nmin-version: 2.0\n")
    stub.write_text("#!/bin/sh\necho 'BuildStream 2.0.0+stub'\n")
    stub.chmod(0o755)
    monkeypatch.setenv("PATH", f"{stub.parent}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.chdir(root)

    def capture(argv):
        run = argv[argv.index("--run-dir") + 1]
        os.makedirs(run)
        with open(os.path.join(run, "run-context.json"), "w") as handle:
            handle.write("{}")
        return 0

    monkeypatch.setattr(tracer, "main", capture)
    monkeypatch.setattr(bga_snapshot, "_analyze", lambda *_a, **_k: ("", None))
    monkeypatch.setattr(bga_snapshot, "write_element_slice", lambda *_a, **_k: None)
    return str(root)


def _during(monkeypatch, step, do):
    """Run `do` once, when the command reaches `step`."""
    real, done = getattr(bga_snapshot, step), []

    def wrapped(*args, **kwargs):
        if not done:
            done.append(do())
        return real(*args, **kwargs)

    monkeypatch.setattr(bga_snapshot, step, wrapped)


@pytest.fixture
def compared(monkeypatch):
    pairs = []
    monkeypatch.setattr(bga_snapshot, "_compare", lambda *pair: pairs.append(pair) or 0)
    return pairs


def _two_newer(project, **prune):
    for name in LATER:
        if not os.path.isdir(os.path.join(run_store.runs_dir(project), name)):
            _run(project, name)
    _prune(project, **{"keep": None, "older_than": None, "dry_run": False, **prune})


@pytest.mark.parametrize("rule", [{"keep": 2}, {"older_than": -9e5}, {"max_store": 1}])
@pytest.mark.parametrize("step", ["_analyze", "_baseline_for", "_say_what_it_weighs"])
def test_a_prune_after_the_build_takes_neither_side(project, monkeypatch, compared, step, rule):
    old = _run(project, OLD)
    _during(monkeypatch, step, lambda: _two_newer(project, **rule))

    assert main(["--", "bst", "build", "all.bst"]) == 0

    [(baseline, candidate)] = compared
    assert baseline == old and os.path.isdir(old) and os.path.isdir(candidate)
    assert not os.path.exists(os.path.join(candidate, CAPTURE_PID_NAME)), "the mark goes with the command"
    _two_newer(project, keep=2)
    assert not os.path.isdir(old) and not os.path.isdir(candidate), "neither is in use any more"


def test_the_baseline_kept_is_the_healthy_one_and_it_is_named(project, capsys):
    """Of the runs before a capture, the last that finished; the failed one between them goes."""
    old, failed = _run(project, OLD), _run(project, "20260101T000002Z", failed_elements=["a.bst"])
    live = _run(project, "20260101T000003Z")
    with bga_snapshot._InUse() as mark:
        mark.mark(live)
        _two_newer(project, keep=2)
    assert os.path.isdir(old) and os.path.isdir(live) and not os.path.isdir(failed)
    assert f"kept {OLD} - what a capture in progress is compared with" in capsys.readouterr().out


def test_a_budget_is_met_without_counting_the_baseline_as_freed(project):
    old, failed = _run(project, OLD), _run(project, "20260101T000002Z", failed_elements=["a.bst"])
    for path in (old, failed):
        with open(os.path.join(path, "payload"), "wb") as handle:
            handle.write(b"x" * 100_000)
    with bga_snapshot._InUse() as mark:
        mark.mark(_run(project, "20260101T000003Z"))
        _two_newer(project, max_store=150_000)
    assert os.path.isdir(old) and not os.path.isdir(failed)


def test_a_deleted_baseline_is_replaced_by_the_next_and_said(project, monkeypatch, compared, capsys):
    older, old = _run(project, "20260101T000000Z"), _run(project, OLD)
    _during(monkeypatch, "_analyze", lambda: bga_snapshot.shutil.rmtree(old))

    assert main(["--", "bst", "build", "all.bst"]) == 0

    assert [baseline for baseline, _ in compared] == [older]
    said = f"Comparing against 20260101T000000Z: {OLD}, the baseline when this build started, was deleted since."
    assert said in capsys.readouterr().out


def test_an_earlier_build_that_ended_meanwhile_stands_in(project, monkeypatch, compared):
    old, ended = _run(project, OLD), []

    def swap():
        ended.append(_run(project, "20260101T000002Z"))
        bga_snapshot.shutil.rmtree(old)
        _run(project, LATER[0])

    _during(monkeypatch, "_analyze", swap)
    main(["--", "bst", "build", "all.bst"])
    assert [baseline for baseline, _ in compared] == ended, "never a build that started after this one"


@pytest.mark.parametrize("left", [False, True])
def test_with_no_baseline_left_it_says_so(project, monkeypatch, compared, capsys, left):
    if left:
        _run(project, "20260101T000000Z", failed_elements=["a.bst"])
    old = _run(project, OLD)
    _during(monkeypatch, "_analyze", lambda: bga_snapshot.shutil.rmtree(old))
    main(["--", "bst", "build", "all.bst"])
    out = capsys.readouterr().out
    assert compared == [] and out.count("No comparison: ") == 1
    assert f"{OLD}, the baseline when this build started, was deleted since" in out


HOLDER = """
import sys, time
from tools.bga_snapshot import _InUse
with _InUse() as mark:
    mark.mark(sys.argv[1])
    print("held", flush=True)
    time.sleep(60)
"""


@pytest.mark.parametrize("pid", ["2147483646", "0"])
def test_a_holder_in_another_container_is_seen_and_its_death_too(project, pid):
    """There the pid names nothing here, so the lock answers; SIGKILL drops it."""
    snapshot = _run(project, OLD)
    holder = subprocess.Popen([sys.executable, "-c", HOLDER, snapshot], cwd=REPO, stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline() == "held\n"
        with open(os.path.join(snapshot, CAPTURE_PID_NAME), "r+") as handle:  # the same file, so the same lock
            handle.write(pid.ljust(12))
        assert bga_snapshot._capture_alive(snapshot) is True
    finally:
        holder.kill()
        holder.communicate()
    assert bga_snapshot._capture_alive(snapshot) is False


def test_without_locks_the_pid_answers_as_before(project, monkeypatch):
    def refused(*_):
        raise OSError(95, "Operation not supported")

    monkeypatch.setattr(bga_snapshot.fcntl, "flock", refused)
    snapshot = _run(project, OLD)
    with bga_snapshot._InUse() as mark:
        mark.mark(snapshot)
        with open(os.path.join(snapshot, CAPTURE_PID_NAME)) as handle:
            assert re.fullmatch(r"\d+", handle.read()), "a bga that reads only the pid still can"
        assert bga_snapshot._capture_alive(snapshot) is True
    assert bga_snapshot._capture_alive(snapshot) is False
