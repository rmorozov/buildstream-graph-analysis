"""UX-1537: an interrupt escaping the tracer's `pool.stop()` - at its exit, or in a worker's stop inside it -
still leaves the copied ledger, with its final rows, and the pool's status files in the output, then raises.
UX-1590: a second one anywhere in the teardown cuts at most the raw log's copy, whose kept location the reason
names - a seeded walk over line events, a paced raw copy cut in its step, one at that step's edge, one as the raw
log's reader starts (never published again), a lone one re-sent after the books, and the raw log published before
the status and every small copy.
UX-1826: the caller then holds `CaptureInterrupted`, never a bare interrupt, whose `fault` is the one teardown
write ENOSPC refused - a seeded walk of a first SIGINT, a second at any line event and ENOSPC at each small
copy and each status dump - and a refused status dump leaves whole JSON or none.
"""

import errno
import json
import os
import random
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import types

import pytest

from bga import progress
from tests.unit.test_the_pool_owns_its_fds_from_open_to_close import STATUS, STEPS, _Build, _capture, refuse_a_dump
from tools import bst_native_build_tracer as tracer
from tools import capture_owner
from tools.jobserver import lifecycle

ROWS = 8  # lines in each file the fake shim writes
SEEDS = 30
COPIES = ("invocation_log", "jobserver_ledger", "jobserver_decisions")  # copy_out's order, then the status dumps
WRITES = [f"{name}.out" for name in COPIES] + [f"{name}.json" for name in STATUS]


def _interrupted_at_exit(monkeypatch):
    real = lifecycle.Pool.stop

    def stop(pool):
        real(pool)
        raise KeyboardInterrupt

    monkeypatch.setattr(lifecycle.Pool, "stop", stop)


def _interrupted_in_broker(monkeypatch):
    def stop(*_args, **_kw):
        raise KeyboardInterrupt

    monkeypatch.setattr(STEPS["broker"], "stop", stop)


@pytest.mark.parametrize("inject", [_interrupted_at_exit, _interrupted_in_broker])
def test_an_interrupted_pool_stop_leaves_the_ledger_and_the_status_out(tmp_path, monkeypatch, inject):
    inject(monkeypatch)
    out = {name: str(tmp_path / f"{name}.json") for name in STATUS}
    ledger = tmp_path / "ledger.jsonl"
    with pytest.raises(tracer.CaptureInterrupted):
        _capture(tmp_path, monkeypatch, _Build(), jobserver_ledger_path=str(ledger), **out)
    rows = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert [row for row in rows if row.get("event") == "final"], "the books closed in the copy, not the scratch"
    assert all((tmp_path / f"{name}.json").exists() for name in STATUS)


class _Shim(_Build):
    """The build, leaving the raw log, invocations and decisions in the scratch as the shim would."""

    def __call__(self, cmd, cwd=None, env=None, **_kw):
        bind = os.path.dirname(env["BST_TRACE_INVOCATION_LOG"])
        for name in ("trace.log", "invocations.jsonl", "jobserver_decisions.jsonl"):
            with open(os.path.join(bind, name), "w", encoding="utf-8") as handle:
                handle.writelines(json.dumps({"element": f"e{i}.bst"}) + "\n" for i in range(ROWS))
        return super().__call__(cmd, cwd=cwd, env=env)


class _Armed:
    """SIGINT raises only while armed, so a late one never lands in the test's own code."""

    def __init__(self):
        self.on = False

    def __call__(self, signum, frame):
        if self.on:
            raise KeyboardInterrupt

    def disarm(self):
        while True:
            try:
                self.on = False
                return
            except KeyboardInterrupt:
                continue


def _interrupt():
    os.kill(os.getpid(), signal.SIGINT)


def _captured(tmp_path, monkeypatch, trace=None):
    """The capture under a real SIGINT handler (and `trace`); the exception that reached the caller, or None."""
    out = {name: str(tmp_path / f"{name}.json") for name in STATUS}
    out |= {f"{name}_path": str(tmp_path / f"{name}.out") for name in ("jobserver_ledger", "jobserver_decisions")}
    armed, previous, caught = _Armed(), signal.getsignal(signal.SIGINT), None
    signal.signal(signal.SIGINT, armed)
    try:
        armed.on = True
        sys.settrace(trace)
        try:
            _capture(tmp_path, monkeypatch, _Shim(), invocation_log_path=str(tmp_path / "invocation_log.out"), **out)
        finally:
            sys.settrace(None)
            armed.disarm()
    except BaseException as raised:
        caught = raised
    finally:
        signal.signal(signal.SIGINT, previous)
    return caught


def _refuse(tmp_path, monkeypatch, name):
    """ENOSPC at the one teardown write whose destination is called `name`."""
    if name.endswith(".json"):
        return refuse_a_dump(monkeypatch, str(tmp_path / name))

    def refusing(real):
        def call(source, target, *args, **kw):
            if os.path.basename(target) == name:
                raise OSError(errno.ENOSPC, "No space left on device")
            return real(source, target, *args, **kw)

        return call

    for attr in ("_copy_regular", "write_decisions_with_sandbox_make"):
        monkeypatch.setattr(tracer, attr, refusing(getattr(tracer, attr)))


def _twice(tmp_path, monkeypatch, at_line=None, refuse=None):
    """A SIGINT at the broker's stop and, when `at_line`, a second at that line event after it, and ENOSPC at the
    write called `refuse`; the exception the caller saw and the line events from the first to the last held write."""
    real, lines, span = STEPS["broker"].stop, [None], []
    if refuse:
        _refuse(tmp_path, monkeypatch, refuse)

    def stop(self, *args, **kw):
        lines[0] = 0
        _interrupt()
        return real(self, *args, **kw)

    def trace(frame, event, arg):
        if event == "line" and lines[0] is not None:
            lines[0] += 1
            if lines[0] == at_line:
                _interrupt()
        elif event == "return" and frame.f_code.co_name == "_write_pool_status":
            span.append(lines[0])
        return trace

    monkeypatch.setattr(STEPS["broker"], "stop", stop)
    return _captured(tmp_path, monkeypatch, trace), (span or [None])[-1]


def _assert_the_books_are_out(tmp_path, caught, lost=None):
    """Every book whole but `lost` (the refused write: whole JSON or none) and the writes after it in its group."""
    after = set()
    for group in (WRITES[: len(COPIES)], WRITES[len(COPIES) :]):
        after |= set(group[group.index(lost) :]) if lost in group else set()
    for name in WRITES:
        path = tmp_path / name
        if name == lost and name.endswith(".json") and path.exists():
            json.loads(path.read_text(encoding="utf-8"))  # never half a file
        if name in after:
            continue
        text = path.read_text(encoding="utf-8")
        if name.endswith(".json"):
            assert json.loads(text), f"{name} written"
        elif name == "jobserver_ledger.out":
            finals = [row for row in map(json.loads, filter(None, text.splitlines())) if row.get("event") == "final"]
            assert finals and finals[-1]["source"] == "broker", "the ledger copy ends in the broker's final row"
        else:
            assert len(text.splitlines()) == ROWS, f"{name} whole"
    refused = getattr(caught, "raw_log_refused", None)
    if refused is None:
        assert len((tmp_path / "trace.log").read_text(encoding="utf-8").splitlines()) == ROWS, "the raw log whole"
        return
    kept = re.search(r"kept at (\S+)$", refused)
    assert kept and len(open(kept[1], encoding="utf-8").read().splitlines()) == ROWS, f"a whole kept log: {refused}"


def test_a_second_interrupt_anywhere_in_the_teardown_cuts_at_most_the_raw_log(tmp_path, monkeypatch):
    (tmp_path / "dry").mkdir()
    with monkeypatch.context() as once:
        caught, lines = _twice(tmp_path / "dry", once)
    assert isinstance(caught, tracer.CaptureInterrupted) and (lines or 0) > 100, f"{caught!r} after {lines} events"
    _assert_the_books_are_out(tmp_path / "dry", caught)
    spans = {}  # a refused write shortens the teardown, so each write's own walk is measured
    for lost in WRITES:
        (tmp_path / f"dry-{lost}").mkdir()
        with monkeypatch.context() as once:
            spans[lost] = _twice(tmp_path / f"dry-{lost}", once, refuse=lost)[1]
    for seed in range(SEEDS):
        lost = WRITES[seed % len(WRITES)]
        k = random.Random(seed).randint(1, spans[lost])
        (run := tmp_path / f"seed{seed}").mkdir()
        with monkeypatch.context() as each:
            caught, _ = _twice(run, each, at_line=k, refuse=lost)
        where = f"seed {seed}, line {k}, {lost}: {caught!r}"
        assert isinstance(caught, tracer.CaptureInterrupted), where
        _assert_the_fault_is(caught, lost, where)
        _assert_the_books_are_out(run, caught, lost)


def _assert_the_fault_is(caught, lost, where):
    fault = caught.fault
    assert isinstance(fault, OSError) and fault.errno == errno.ENOSPC and lost in str(fault.filename), where


@pytest.mark.parametrize("lost", WRITES)
def test_a_lone_interrupt_and_a_refused_write_name_the_write(tmp_path, monkeypatch, lost):
    caught, _ = _twice(tmp_path, monkeypatch, refuse=lost)
    assert isinstance(caught, tracer.CaptureInterrupted), repr(caught)
    _assert_the_fault_is(caught, lost, repr(caught))
    _assert_the_books_are_out(tmp_path, caught, lost)


@pytest.mark.parametrize("lost", WRITES[len(COPIES) :])
def test_a_refused_status_dump_with_no_signal_leaves_whole_json_or_none(tmp_path, monkeypatch, lost):
    _refuse(tmp_path, monkeypatch, lost)
    caught = _captured(tmp_path, monkeypatch)
    assert isinstance(caught, OSError) and caught.errno == errno.ENOSPC and lost in str(caught.filename), repr(caught)
    _assert_the_books_are_out(tmp_path, caught, lost)
    assert not list(tmp_path.glob("*.tmp")), "the temp file of a refused dump is removed"


def test_a_second_interrupt_in_the_raw_copy_cuts_it_and_names_the_kept_log(tmp_path, monkeypatch):
    real = tracer._copy_into

    def paced(fd, writer):
        real(fd, writer)
        _interrupt()  # the second Ctrl-C, while the copy is still inside its step

    monkeypatch.setattr(tracer, "_copy_into", paced)
    monkeypatch.setattr(capture_owner, "PAIR_S", 0)  # however fast the pool's joins were, this one is no twin
    caught, _ = _twice(tmp_path, monkeypatch)
    assert isinstance(caught, tracer.CaptureInterrupted) and "interrupted" in (caught.raw_log_refused or ""), caught
    assert not (tmp_path / "trace.log").exists(), "a cut copy is never left to be parsed as the whole trace"
    _assert_the_books_are_out(tmp_path, caught)


def test_a_second_interrupt_at_the_raw_steps_edge_still_leaves_the_raw_log_and_the_books(tmp_path, monkeypatch):
    real = tracer.publish_raw_log

    def edge(*args, **kw):
        _interrupt()  # inside the step, before the publish's own handler is entered
        return real(*args, **kw)

    monkeypatch.setattr(tracer, "publish_raw_log", edge)
    monkeypatch.setattr(capture_owner, "PAIR_S", 0)  # as above
    caught, _ = _twice(tmp_path, monkeypatch)
    assert isinstance(caught, tracer.CaptureInterrupted) and caught.raw_log_refused is None, caught
    _assert_the_books_are_out(tmp_path, caught)


def test_a_second_interrupt_as_the_reader_starts_never_publishes_the_log_again(tmp_path, monkeypatch):
    ready = []

    def reader():
        ready.append((tmp_path / "trace.log").read_bytes())
        if len(ready) == 1:
            _interrupt()  # the second Ctrl-C, as the gzip thread would start reading

    monkeypatch.setattr(progress, "_ON_RAW_LOG_READY", reader)
    caught, _ = _twice(tmp_path, monkeypatch)
    assert isinstance(caught, tracer.CaptureInterrupted) and caught.raw_log_refused is None, caught
    assert len(ready) == 1, f"a log signalled ready is never rewritten under its reader: {len(ready)} publishes"
    assert len(ready[0].splitlines()) == ROWS and (tmp_path / "trace.log").read_bytes() == ready[0]
    _assert_the_books_are_out(tmp_path, caught)


def test_the_raw_log_is_published_before_the_status_and_every_small_copy(tmp_path, monkeypatch):
    order = []

    def recorded(name, real, label=None):
        def call(*args, **kw):
            order.append(label(*args) if label else name)
            return real(*args, **kw)

        monkeypatch.setattr(tracer, name, call)

    recorded("publish_raw_log", tracer.publish_raw_log)
    recorded("_write_pool_status", tracer._write_pool_status)
    recorded("write_decisions_with_sandbox_make", tracer.write_decisions_with_sandbox_make)
    recorded("_copy_regular", tracer._copy_regular, lambda _source, target: os.path.basename(target))
    caught, _ = _twice(tmp_path, monkeypatch)
    assert isinstance(caught, tracer.CaptureInterrupted), caught
    books = {"_write_pool_status", "write_decisions_with_sandbox_make", "jobserver_ledger.out", "invocation_log.out"}
    assert books <= set(order), order
    assert order[0] == "publish_raw_log", f"the raw log first, the one step a second Ctrl-C may cut: {order}"


def test_a_lone_interrupt_over_the_status_write_waits_for_the_books_then_raises(tmp_path, monkeypatch):
    real = tracer._write_pool_status

    def write(*args):
        _interrupt()
        return real(*args)

    monkeypatch.setattr(tracer, "_write_pool_status", write)
    caught = _captured(tmp_path, monkeypatch)
    assert isinstance(caught, tracer.CaptureInterrupted), f"the held interrupt, once the books are out: {caught!r}"
    _assert_the_books_are_out(tmp_path, caught)


def _cut_the_scratch_removal(monkeypatch):
    """A Ctrl-C in the scratch's `rmtree`, once, after the books are out."""
    real, cut = tracer.shutil.rmtree, []

    def rmtree(path, *args, **kw):
        if os.path.basename(str(path)).startswith("trace-") and not cut:
            cut.append(path)
            raise KeyboardInterrupt
        return real(path, *args, **kw)

    monkeypatch.setattr(tracer.shutil, "rmtree", rmtree)
    return cut


def test_a_second_interrupt_in_the_scratch_removal_still_names_the_books(tmp_path, monkeypatch):
    cut = _cut_the_scratch_removal(monkeypatch)
    caught, _ = _twice(tmp_path, monkeypatch, refuse="jobserver_ledger.out")
    assert cut and isinstance(caught, tracer.CaptureInterrupted), repr(caught)
    _assert_the_fault_is(caught, "jobserver_ledger.out", repr(caught))
    _assert_the_books_are_out(tmp_path, caught, "jobserver_ledger.out")


def test_an_interrupt_in_the_scratch_removal_of_an_uninterrupted_capture_is_still_one(tmp_path, monkeypatch):
    cut = _cut_the_scratch_removal(monkeypatch)
    caught = _captured(tmp_path, monkeypatch)
    assert cut and isinstance(caught, tracer.CaptureInterrupted) and caught.fault is None, repr(caught)
    _assert_the_books_are_out(tmp_path, caught)


def _stopped():
    return types.SimpleNamespace(controller_stopped=True, broker=None, admission_grants=0)


def test_a_status_path_that_is_a_fifo_is_written_never_replaced(tmp_path):
    path = tmp_path / "status.fifo"
    os.mkfifo(path)
    reader = os.open(path, os.O_RDONLY | os.O_NONBLOCK)  # the writer's open needs one
    try:
        tracer._write_pool_status(_stopped(), (str(path), None, None), (None, None, None))
        assert stat.S_ISFIFO(os.stat(path).st_mode), "a FIFO the user named is still one"
        assert json.loads(os.read(reader, 4096)) == {"controller_stopped": True}
    finally:
        os.close(reader)


def test_a_status_path_that_is_a_symlink_keeps_its_link_and_updates_what_it_names(tmp_path):
    real, link = tmp_path / "real.json", tmp_path / "status.json"
    real.write_text("{}", encoding="utf-8")
    link.symlink_to(real)
    tracer._write_pool_status(_stopped(), (str(link), None, None), (None, None, None))
    assert link.is_symlink(), "the link is not replaced by a file"
    assert json.loads(real.read_text(encoding="utf-8")) == {"controller_stopped": True}
    assert not list(tmp_path.glob("*.tmp"))


def _dumped(path):
    tracer._write_pool_status(_stopped(), (str(path), None, None), (None, None, None))


def test_a_stale_temp_file_of_the_same_pid_neither_blocks_the_dump_nor_is_removed(tmp_path):
    path = tmp_path / "status.json"
    stale = tmp_path / f"status.json.{os.getpid()}.tmp"
    stale.write_text("not ours", encoding="utf-8")
    _dumped(path)
    assert json.loads(path.read_text(encoding="utf-8")) == {"controller_stopped": True}
    assert stale.read_text(encoding="utf-8") == "not ours"


@pytest.mark.parametrize("mode", [0o600, 0o640, 0o444])
def test_a_replaced_status_file_keeps_its_mode(tmp_path, mode):
    if mode == 0o444 and os.geteuid() != 0:
        pytest.skip("only root may write a 0444 file; elsewhere the dump refuses it as the old write did")
    path = tmp_path / "status.json"
    path.write_text("{}", encoding="utf-8")
    path.chmod(mode)
    _dumped(path)
    assert stat.S_IMODE(path.stat().st_mode) == mode
    assert json.loads(path.read_text(encoding="utf-8")) == {"controller_stopped": True}


def test_a_new_status_file_takes_the_callers_umask(tmp_path):
    old = os.umask(0o027)
    try:
        _dumped(tmp_path / "status.json")
    finally:
        os.umask(old)
    assert stat.S_IMODE((tmp_path / "status.json").stat().st_mode) == 0o640


def test_an_interrupted_open_of_the_dump_leaks_no_fd_and_no_temp_file(tmp_path, monkeypatch):
    def interrupted(*_args, **_kw):
        raise KeyboardInterrupt

    before = len(os.listdir("/proc/self/fd"))
    monkeypatch.setattr(tracer.os, "fdopen", interrupted)
    with pytest.raises(KeyboardInterrupt):
        _dumped(tmp_path / "status.json")
    monkeypatch.undo()
    assert len(os.listdir("/proc/self/fd")) == before, "the temp file's fd is closed"
    assert os.listdir(tmp_path) == [], "no temp file is left"


NOBODY = ("setpriv", "--reuid=65534", "--regid=65534", "--clear-groups")
WRITES_AS_NOBODY = """
import sys
sys.path.insert(0, {repo!r})
import types
from tools import bst_native_build_tracer as tracer
stopped = types.SimpleNamespace(controller_stopped=True, broker=None, admission_grants=0)
tracer._write_pool_status(stopped, ({path!r}, None, None), (None, None, None))
"""


def _nobody_or_skip():
    if os.geteuid() != 0 or not shutil.which("setpriv"):
        pytest.skip("a second uid needs root and setpriv")


def _dumped_as_nobody(path):
    _nobody_or_skip()
    repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(tracer.__file__))))
    script = WRITES_AS_NOBODY.format(repo=repo, path=str(path))
    return subprocess.run([*NOBODY, sys.executable, "-c", script], capture_output=True, text=True)


@pytest.fixture
def world_dir():
    root = tempfile.mkdtemp(dir="/tmp")  # pytest's own tmp_path is 0700, closed to a second uid
    os.chmod(root, 0o755)
    yield root
    subprocess.run(["chmod", "-R", "u+rwx", root], check=False)
    shutil.rmtree(root, ignore_errors=True)


def test_a_status_file_we_may_write_in_a_directory_we_may_not_is_still_written(world_dir):
    _nobody_or_skip()  # before the chown, which a non-root runner is refused
    folder = os.path.join(world_dir, "ro")
    os.mkdir(folder)
    path = os.path.join(folder, "status.json")
    open(path, "w").close()
    os.chown(path, 65534, 65534)
    os.chmod(folder, 0o555)
    done = _dumped_as_nobody(path)
    assert done.returncode == 0, done.stderr[-400:]
    assert json.load(open(path)) == {"controller_stopped": True}


def test_a_status_file_of_another_user_in_a_sticky_directory_is_still_written(world_dir):
    folder = os.path.join(world_dir, "sticky")
    os.mkdir(folder)
    os.chmod(folder, 0o1777)
    path = os.path.join(folder, "status.json")
    open(path, "w").close()  # root's, but writable by everyone
    os.chmod(path, 0o666)
    done = _dumped_as_nobody(path)
    assert done.returncode == 0, done.stderr[-400:]
    assert json.load(open(path)) == {"controller_stopped": True}


def test_a_failed_dump_leaves_no_file_the_ledger_could_read_as_this_runs(tmp_path, monkeypatch):
    from tools.jobserver import ledger

    path = tmp_path / "admission_status.json"
    path.write_text(json.dumps({"pool_size": 8, "wait_total_us": 1, "ranked_grants": 2, "ranking_source": "x"}))
    refuse_a_dump(monkeypatch, str(path))
    with pytest.raises(OSError) as raised:
        _dumped(path)
    assert raised.value.errno == errno.ENOSPC and raised.value.filename == str(path), "a kernel ENOSPC names nothing"
    assert not path.exists(), "the previous run's file is not left to read as this run's"
    assert ledger._admission_pool_block(str(path)) is None


def test_a_root_capture_leaves_a_users_status_file_the_users(world_dir):
    if os.geteuid() != 0:
        pytest.skip("chown to a second uid needs root")
    path = os.path.join(world_dir, "status.json")
    open(path, "w").close()
    os.chown(path, 65534, 65534)
    os.chmod(path, 0o644)
    _dumped(path)
    assert os.stat(path).st_uid == 65534, "the next capture of that user can still write it"
    assert json.load(open(path)) == {"controller_stopped": True}


def test_a_users_capture_replaces_a_status_file_root_left_in_the_users_directory(world_dir):
    _nobody_or_skip()
    folder = os.path.join(world_dir, "mine")
    os.mkdir(folder)
    os.chown(folder, 65534, 65534)
    path = os.path.join(folder, "status.json")
    open(path, "w").close()  # root's, 0644: the user cannot write it, may replace it
    done = _dumped_as_nobody(path)
    assert done.returncode == 0, done.stderr[-400:]
    assert json.load(open(path)) == {"controller_stopped": True}
    assert os.stat(path).st_uid == 65534
