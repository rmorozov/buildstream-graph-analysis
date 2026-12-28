"""UX-4003: `prune` spares a capture, and the run it is compared with, until `bga snapshot` ends.

The tracer is a stub that leaves a finished run; the prune runs inside the command, at the step each test names.
"""

import json
import os
import subprocess
import sys
import threading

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


def _hold(snapshot):
    """Another command's mark on `snapshot`, until it is ended."""
    mark = bga_snapshot._InUse()
    mark.mark(snapshot)
    return mark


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
    with bga_snapshot._in_use() as mark:
        mark.mark(live)
        _two_newer(project, keep=2)
    assert os.path.isdir(old) and os.path.isdir(live) and not os.path.isdir(failed)
    assert f"kept {OLD} - what a capture in progress is compared with" in capsys.readouterr().out


@pytest.mark.parametrize("beside", [{}, {"keep": 3}, {"older_than": 1}])
def test_a_budget_counts_the_baseline_as_kept(project, beside):
    """Another rule that names the baseline too does not take its bytes out of the budget."""
    old, live = _run(project, OLD), _run(project, "20260101T000002Z")
    spare = _run(project, "29990101T000000Z")
    for path in (old, spare):
        with open(os.path.join(path, "payload"), "wb") as handle:
            handle.write(b"x" * 100_000)
    held = _hold(live)
    _two_newer(project, max_store=150_000, **beside)
    held.end()
    assert os.path.isdir(old) and os.path.isdir(live) and not os.path.isdir(spare)


def test_a_deleted_baseline_is_replaced_by_the_next_and_said(project, monkeypatch, compared, capsys):
    older, old = _run(project, "20260101T000000Z"), _run(project, OLD)
    _during(monkeypatch, "_analyze", lambda: bga_snapshot.shutil.rmtree(old))

    assert main(["--", "bst", "build", "all.bst"]) == 0

    assert [baseline for baseline, _ in compared] == [older]
    said = f"Comparing against 20260101T000000Z: {OLD}, the baseline when this build started, was deleted since."
    assert said in capsys.readouterr().out


@pytest.mark.parametrize("prune_when", ["it still runs", "it has ended"])
def test_builds_that_overlap_keep_the_run_the_comparison_takes(project, monkeypatch, compared, prune_when, capsys):
    """An older capture ends during this one: `prune` before or after that, the comparison has its run."""
    old, other = _run(project, OLD), _run(project, "20260101T000002Z")
    held = _hold(other)

    def overlap():
        _run(project, LATER[0])
        if prune_when == "it has ended":
            held.end()
        _two_newer(project, keep=2)
        if prune_when == "it still runs":
            held.end()

    _during(monkeypatch, "_analyze", overlap)
    main(["--", "bst", "build", "all.bst"])

    assert [baseline for baseline, _ in compared] == [other], "the last to start before this one, never one after it"
    assert os.path.isdir(old) is (prune_when == "it still runs")
    out = capsys.readouterr().out
    assert "was deleted since" not in out, "a newer run took its place"
    assert f"kept {OLD if os.path.isdir(old) else '20260101T000002Z'} - what a capture in progress" in out


def test_a_run_still_in_progress_is_no_baseline(project, monkeypatch, compared):
    old, held = _run(project, OLD), _hold(_run(project, "20260101T000002Z"))
    main(["--", "bst", "build", "all.bst"])
    held.end()
    assert [baseline for baseline, _ in compared] == [old]


@pytest.mark.parametrize("nothing", [False, True])
def test_the_baseline_of_either_kind_is_kept_and_its_loss_said(project, monkeypatch, compared, capsys, nothing):
    """A capture that builds nothing is compared with its neighbour, any other with the last that built something."""
    built, cached = _run(project, OLD), _run(project, "20260101T000002Z")
    monkeypatch.setattr(
        bga_snapshot, "_built_nothing", lambda path: path == cached or (nothing and path not in (built, cached))
    )
    mine, other = (cached, built) if nothing else (built, cached)
    held = _hold(_run(project, "20260101T000003Z"))
    _two_newer(project, keep=2)
    held.end()
    assert os.path.isdir(built) and os.path.isdir(cached)

    for name in ("20260101T000003Z", *LATER):
        bga_snapshot.shutil.rmtree(os.path.join(run_store.runs_dir(project), name))
    _during(monkeypatch, "_analyze", lambda: bga_snapshot.shutil.rmtree(mine))
    main(["--", "bst", "build", "all.bst"])
    out = capsys.readouterr().out
    assert f"{os.path.basename(mine)}, the baseline when this build started, was deleted since" in out
    assert f"{os.path.basename(other)}, the baseline when" not in out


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
from tools.bga_snapshot import _in_use
with _in_use() as mark:
    mark.mark(sys.argv[1])
    print("held", flush=True)
    time.sleep(60)
"""


@pytest.mark.parametrize("pid", ["2147483646", "1"])
def test_a_holder_in_another_container_is_seen_and_its_death_too(project, pid):
    """Its pid is nobody here, or somebody else, so the lock answers; SIGKILL drops it."""
    snapshot = _run(project, OLD)
    holder = subprocess.Popen([sys.executable, "-c", HOLDER, snapshot], cwd=REPO, stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline() == "held\n"
        with open(os.path.join(snapshot, CAPTURE_PID_NAME), "r+") as handle:  # the same file, so the same lock
            handle.truncate()
            handle.write(pid + "\n")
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
    with bga_snapshot._in_use() as mark:
        mark.mark(snapshot)
        with open(os.path.join(snapshot, CAPTURE_PID_NAME)) as handle:
            assert handle.read() == str(os.getpid()), "no newline: the pid is all there is to go by"
        assert bga_snapshot._capture_alive(snapshot) is True
    assert bga_snapshot._capture_alive(snapshot) is False


def test_an_older_bga_reads_the_pid_and_its_own_marker_is_read(project):
    snapshot = _run(project, OLD)
    marker = os.path.join(snapshot, CAPTURE_PID_NAME)
    held = _hold(snapshot)
    with open(marker) as handle:
        assert int(handle.read().strip()) == os.getpid()
    held.end()
    with open(marker, "w") as handle:
        handle.write(str(os.getpid()))
    assert bga_snapshot._capture_alive(snapshot) is True, "no lock and no newline: the pid answers"


def test_a_reader_is_no_writer_and_only_delays_one(project):
    snapshot = _run(project, OLD)
    marker = os.path.join(snapshot, CAPTURE_PID_NAME)
    with open(marker, "w") as handle:
        handle.write("1\n")
    reader = open(marker)
    bga_snapshot.fcntl.flock(reader, bga_snapshot.fcntl.LOCK_SH)
    assert bga_snapshot._capture_alive(snapshot) is False, "another reader at the same instant"
    release = threading.Timer(0.3, reader.close)
    release.start()
    held = _hold(snapshot)
    release.join()
    with open(marker) as handle:
        assert handle.read().endswith("\n") and bga_snapshot._capture_alive(snapshot) is True
    held.end()


def test_a_directory_made_this_instant_is_spared_and_an_old_empty_one_is_not(project):
    fresh = run_store.new_snapshot_dir(project)
    empty = os.path.join(run_store.runs_dir(project), OLD)
    os.makedirs(empty)
    _two_newer(project, keep=0)
    assert os.path.isdir(fresh) and not os.path.isdir(empty)
