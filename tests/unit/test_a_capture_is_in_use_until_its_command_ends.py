"""UX-4003: `prune` spares a capture, and the run it is compared with, until `bga snapshot` ends.

The tracer is a stub that leaves a finished run; the prune runs inside the command, at the step each test names.
"""

import json
import os
import random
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
    assert f"kept {OLD} - what a capture in progress may be compared with" in capsys.readouterr().out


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
    _record(built, MINE)
    _record(cached, _of(kind="cached"))
    mine, other = (cached, built) if nothing else (built, cached)
    held = _hold(_run(project, "20260101T000003Z"))
    _two_newer(project, keep=2)
    held.end()
    assert os.path.isdir(built) and os.path.isdir(cached)

    for name in ("20260101T000003Z", *LATER):
        bga_snapshot.shutil.rmtree(os.path.join(run_store.runs_dir(project), name))

    def ends():
        _record(run_store.list_runs(project)[-1], _of(kind="cached") if nothing else MINE)
        bga_snapshot.shutil.rmtree(mine)

    _during(monkeypatch, "_analyze", ends)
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


QUEUES = {
    "full": {"processed": 5, "skipped": 0, "failed": 0},
    "incremental": {"processed": 2, "skipped": 3, "failed": 0},
    "cached": {"processed": 0, "skipped": 5, "failed": 0},
    None: None,
}


def _of(build_type="review", host="a", kind="incremental", **outcome):
    """A build's context: its class, host and kind, and how it ended."""
    return {
        "build_outcome": outcome,
        "build_class": {"type": build_type, "variant": {}} if build_type else None,
        "host_manifest": {"cpu_model": host, "cpu_count": 8} if host else None,
        "queue_summary": {"build": QUEUES[kind]} if kind else None,
    }


def _record(snapshot, context):
    spans = [] if context["queue_summary"] == {"build": QUEUES["cached"]} else [{"task_key": "a.bst|BUILD|1"}]
    for name, payload in (("run-context.json", context), ("trace.json", {"spans": spans})):
        with open(os.path.join(snapshot, "run", name), "w") as handle:
            json.dump(payload, handle)
    return snapshot


MINE = _of()
OTHERS = {"class": _of("night"), "host": _of(host="b"), "kind": _of(kind="full")}


@pytest.fixture
def a_review(project, monkeypatch):
    """The next capture is a review's; its context is there from the end of its build."""
    _during(monkeypatch, "_analyze", lambda: _record(run_store.list_runs(project)[-1], MINE))
    return project


@pytest.mark.parametrize("other", OTHERS)
def test_a_build_of_another_sort_between_does_not_cost_the_baseline(a_review, monkeypatch, compared, other):
    """Two of the review's own before it, then another sort: only the second of its own is needed."""
    names = ("20260101T000000Z", OLD, "20260101T000002Z", "20260101T000003Z")
    contexts = (MINE, MINE, OTHERS[other], _of(failed_elements=["a.bst"]))
    older, mine, between, failed = (_record(_run(a_review, n), c) for n, c in zip(names, contexts))
    _during(monkeypatch, "_baseline_for", lambda: _two_newer(a_review, keep=2))

    assert main(["--", "bst", "build", "all.bst"]) == 0

    assert [baseline for baseline, _ in compared] == [mine]
    assert os.path.isdir(between) and not os.path.isdir(older) and not os.path.isdir(failed)


@pytest.mark.parametrize("deleted", ["same", *OTHERS])
def test_only_a_deleted_run_of_its_own_sort_is_called_its_baseline(a_review, monkeypatch, compared, capsys, deleted):
    older = _record(_run(a_review, "20260101T000000Z"), MINE)
    old = _record(_run(a_review, OLD), OTHERS.get(deleted, MINE))
    _during(monkeypatch, "_baseline_for", lambda: bga_snapshot.shutil.rmtree(old))
    main(["--", "bst", "build", "all.bst"])
    assert ("was deleted since" in capsys.readouterr().out) is (deleted == "same")
    assert [baseline for baseline, _ in compared] == [older]


@pytest.mark.parametrize("seed", range(12))
def test_whatever_a_capture_turns_out_to_be_its_baseline_is_kept(project, seed):
    """Any store, any candidate: the answer before the prune is the answer after it."""
    rng = random.Random(seed)

    def any_build():
        failed = {"failed_elements": ["a.bst"]} if rng.random() < 0.2 else {}
        sort = rng.choice(["review", "night", None]), rng.choice(["a", "b", None]), rng.choice(list(QUEUES))
        return _of(*sort, **failed)

    stored = [_record(_run(project, f"20260101T0000{n:02d}Z"), any_build()) for n in range(14)]
    held = _hold(_run(project, "20260101T000059Z"))
    candidates = [
        _record(_run(os.path.join(project, "elsewhere"), f"20260102T0000{n:02d}Z"), any_build()) for n in range(20)
    ]
    before = [bga_snapshot._baseline_for(candidate, stored)[0] for candidate in candidates]
    _two_newer(project, keep=2)
    held.end()
    left = [run for run in stored if os.path.isdir(run)]
    assert [bga_snapshot._baseline_for(candidate, left)[0] for candidate in candidates] == before
    assert len(left) < len(stored)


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
