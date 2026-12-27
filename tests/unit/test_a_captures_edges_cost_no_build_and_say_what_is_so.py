"""UX-3961: just before a build starts and just after it ends, a capture gives back what the build needs and says what is so.

A pool that would leave the build no process or file goes, and the build runs; two captures whose output is one device are
told of a file both write; a refused pool is in the analysis of a capture that saw no process; a terminal's Ctrl-C in the
report is the capture's to answer, never a worker's to print.
"""

import argparse
import contextlib
import io
import json
import os
import pathlib
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import threading

import pytest

from bga import compare, plane2
from bga.cli import main as analyze
from tests.capture_cells import Cell, dispositions
from tools import bst_native_build_tracer as tracer
from tools.jobserver import lifecycle

REPO = pathlib.Path(__file__).resolve().parents[2]
RUN = REPO / "tests" / "fixtures" / "golden" / "mixed_task_kinds"

UID = 61341  # no one's: a process limit counts all of a user's


def _limited(which, limit, uid=None):
    def begin():
        dispositions()
        resource.setrlimit(which, (limit, limit))
        if uid is not None:
            os.setgroups([])
            os.setgid(uid)
            os.setuid(uid)

    return begin


def _ends(where, which, limit, pool, uid=None):
    """`(exit, whether the fake build completed, what stderr says of the pool)` of one capture under `limit`."""
    with Cell(where, plan=False, log=False, CELL_SECONDS="0.1") as cell:
        if not pool:
            at = cell.argv.index("--jobserver")
            del cell.argv[at : at + 2]
        if uid is not None:
            for path in (cell.where, *cell.where.rglob("*")):
                os.lchown(path, uid, uid)
        cell.start(preexec_fn=_limited(which, limit, uid))
        code = cell.wait()
        return code, cell.ended() == "completed", "the job pool could not start" in cell.said()


def _agree(where, which, limits, uid=None):
    built = [limit for limit in limits if _ends(where, which, limit, False, uid)[:2] == (0, True)]
    assert built and built != list(limits), f"no edge in {limits}: {built}"
    # At the lowest of them the plain capture builds or not by the host's load alone (9 of 20 under six burners), so it is no witness.
    lost = [limit for limit in built[1:] if _ends(where, which, limit, True, uid) != (0, True, True)]
    assert lost == [], f"builds without --jobserver and not with it, or says nothing: {lost}"


def test_each_file_limit_a_plain_capture_builds_at_builds_with_the_pool_asked_for(tmp_path):
    _agree(tmp_path, resource.RLIMIT_NOFILE, range(18, 30))


def _another_user_runs_us():
    if os.geteuid() != 0:
        return False
    ours = [sys.executable, "-c", f"open({str(REPO / 'bga' / 'cli.py')!r})"]
    try:
        return (
            subprocess.run(ours, user=UID, group=UID, extra_groups=[], cwd="/", stderr=subprocess.DEVNULL).returncode
            == 0
        )
    except OSError:
        return False


@pytest.mark.skipif(not _another_user_runs_us(), reason="needs root, and a checkout another user can read")
def test_each_process_limit_a_plain_capture_builds_at_builds_with_the_pool_asked_for():
    """As a user of its own: the limit counts each process and thread of the uid, and holds back no root."""
    with tempfile.TemporaryDirectory(prefix="nproc-") as where:  # pytest's own are root's alone
        os.chmod(where, 0o755)
        _agree(where, resource.RLIMIT_NPROC, range(4, 13), uid=UID)


@pytest.mark.parametrize("room, kept", [(lifecycle.ROOM - 1, False), (lifecycle.ROOM, True)])
@pytest.mark.parametrize("what", ["threads", "files"])
def test_the_pool_stays_only_where_it_leaves_its_room(tmp_path, monkeypatch, what, room, kept):
    begin, copy, given = lifecycle._quiet_start, os.dup, []

    def grant(do, refusal):
        def ask(arg):
            if len(given) >= room:
                raise refusal
            given.append(arg)
            return do(arg)

        return ask

    if what == "threads":
        monkeypatch.setattr(lifecycle, "_quiet_start", grant(begin, RuntimeError("can't start new thread")))
    else:
        monkeypatch.setattr(lifecycle.os, "dup", grant(copy, OSError(24, "Too many open files")))
    before = threading.active_count(), len(os.listdir("/proc/self/fd")), threading.stack_size()
    with lifecycle.Pool(lifecycle.PoolSpec(4, str(tmp_path), dynamic=False), optional=True) as pool:
        assert (pool.refused is None) == (pool.fifo is not None) == kept
        if not kept:
            assert "fewer than 64 more" in str(pool.refused)
    assert (threading.active_count(), len(os.listdir("/proc/self/fd")), threading.stack_size()) == before


def _args(output, **more):
    named = dict.fromkeys(("run_dir", "raw_log", "argv_log", "host_samples", "diagnose", "wrapped_log", "plan"))
    return argparse.Namespace(output=output, **{**named, "no_inject": False, "jobserver": None, **more})


@pytest.mark.parametrize(
    "more, ends",
    [
        ({}, []),
        ({"diagnose": True}, [".diagnostics.jsonl"]),
        ({"jobserver": 2}, [".jobserver_ledger.jsonl", ".jobserver_status.json"]),
        (
            {"jobserver": 2, "plan": "p"},
            [".jobserver_ledger.jsonl", ".jobserver_status.json", ".jobserver_broker_status.json"],
        ),
    ],
)
def test_two_captures_to_one_device_are_told_of_a_file_both_write(more, ends):
    names, _anew = tracer._locked_names(_args("/dev/null", **more), True, None, None)
    assert [name for name in names if name and name != "/dev/null"] == [f"/dev/null{end}" for end in ends]


def _analyzed(tmp_path, report):
    run = tmp_path / "capture" / "run"
    shutil.copytree(RUN, run)
    (tmp_path / "native.json").write_text(json.dumps(report))
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        analyze(["analyze", str(run), "--plane2", str(tmp_path / "native.json"), "--format", "json"])
    return json.loads(out.getvalue())


NOTHING_RAN = {"schema": "plane2/v4", "process_count": 0, "stream_coverage": {}, "per_element_parallelism": []}


@pytest.mark.parametrize(
    "short, told",
    [
        ({"jobserver_refused": "OSError: no room"}, {"processes": 0, "process_count": 0}),
        ({"lost_records": ["trace.log"]}, {"process_count": 0}),
        ({}, None),
    ],
)
def test_a_capture_that_saw_no_process_says_in_its_analysis_what_it_lacks(tmp_path, short, told):
    document = _analyzed(tmp_path, {**NOTHING_RAN, **short})
    coverage = document.get("plane2_coverage")
    assert (coverage is None) == (told is None)
    if told is not None:
        assert {key: coverage[key] for key in short} == short
        assert {key: coverage[key] for key in ("processes", "process_count") if key in coverage} == told
        assert not plane2.measured(coverage)
    assert "look-inside-the-element" not in json.dumps(document), "Plane 2 measured no element of it"


WORKER = """
import os, signal, sys
sys.path.insert(0, {repo!r})
from tools import bst_native_build_tracer as t
signal.signal(signal.SIGINT, lambda *_: None)
pool = t._Workers(sys.argv[1])
job = pool.start("fold")
assert pool.parsed(job) is not None
os.killpg(0, signal.SIGINT)
pool.send(job, pool.share(None))
job[0].wait()
pool.close()
assert signal.pthread_sigmask(signal.SIG_BLOCK, []) == set(), "the capture itself hears its next signal"
"""


def test_a_ctrl_c_in_the_report_reaches_no_worker(tmp_path):
    """The worker waits for its second half as the signal comes to the whole group."""
    log = tmp_path / "trace.log"
    log.write_text("")
    ran = subprocess.run(
        [sys.executable, "-c", WORKER.format(repo=str(REPO)), str(log)],
        capture_output=True,
        text=True,
        start_new_session=True,
        preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL),
        timeout=60,
    )
    assert "KeyboardInterrupt" not in ran.stderr and ran.returncode == 0, ran.stderr


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGHUP])
def test_a_worker_whose_capture_is_gone_ends_by_the_signal_too(tmp_path, sig):
    """A report made by hand has no owner to kill it: only the terminal's INT is kept from the worker."""
    log = tmp_path / "trace.log"
    log.write_text("")
    pool = tracer._Workers(str(log))
    try:
        job = pool.start("fold")
        assert pool.parsed(job) is not None
        os.kill(job[0].pid, sig)
        assert job[0].wait(timeout=30) == -sig
    finally:
        pool.close()


def test_a_build_with_no_process_is_compared_on_the_builders_plane_alone():
    assert [compare._planes(document={"plane2_coverage": c}) for c in ({"processes": 3}, {"processes": 0}, None)] == [
        (1, 2),
        (1,),
        (1,),
    ]


def test_a_signal_that_raises_as_they_are_blocked_leaves_none_blocked(monkeypatch):
    """Python runs a handler from inside `pthread_sigmask`, once the signals are blocked: a later Ctrl-C would go unheard."""
    real, before = signal.pthread_sigmask, signal.pthread_sigmask(signal.SIG_BLOCK, ())

    def interrupted(how, which):
        was = real(how, which)
        if how == signal.SIG_BLOCK and which:
            raise KeyboardInterrupt
        return was

    monkeypatch.setattr(signal, "pthread_sigmask", interrupted)
    with pytest.raises(KeyboardInterrupt), tracer._signals_blocked():
        pass
    left = real(signal.SIG_SETMASK, before)
    assert left == before
