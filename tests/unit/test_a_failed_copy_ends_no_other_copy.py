"""UX-1827/UX-1836/UX-2650: a copy, a reader or a sampler that fails is named and costs only itself; the build's report still lands."""

import contextlib
import errno
import json
import os
import resource
import shutil
import subprocess
import threading
from types import SimpleNamespace

import pytest

from bga import cli, progress
from bga.correlate import compute_jobserver_block, jobserver_decisions_lost
from tests.unit.test_an_interrupted_pool_stop_still_copies_the_books_out import (
    WRITES,
    _assert_the_books_are_out,
    _captured,
    _refuse,
    _Shim,
)
from tests.unit.test_the_pool_owns_its_fds_from_open_to_close import _capture
from tools import bga_snapshot
from tools import bst_native_build_tracer as tracer
from tools.jobserver.ledger import report_block

NO_THREAD = "can't start new thread"


@pytest.fixture(autouse=True)
def _no_fingerprint(monkeypatch):
    """The fingerprint runs `uname`, `bwrap` and `bst`, which a stand-in for the build cannot answer."""
    monkeypatch.setattr(tracer, "capture_fingerprint", lambda: {"record": "fingerprint"})


@pytest.fixture
def device(tmp_path, monkeypatch):
    """A link to the null device, beside a list of what was removed or replaced on it: said here, never done, since a
    copy that gets this wrong as root takes the device from the host."""
    path, taken = tmp_path / "device", []
    path.symlink_to(os.devnull)
    remove, replace = os.remove, os.replace

    def guarded(real, target, *args):
        if os.path.realpath(target) == os.devnull:
            return taken.append(str(target))
        return real(*args, target)

    monkeypatch.setattr(os, "remove", lambda target, **_kw: guarded(remove, target))
    monkeypatch.setattr(os, "replace", lambda source, target, **_kw: guarded(replace, target, source))
    return path, taken


def _raising(error):
    def refused(*_args, **_kw):
        raise error

    return refused


def _refuse_threads(monkeypatch, *targets):
    """`Thread.start` as at a host's thread limit, for a thread whose target is one of `targets`."""
    real = threading.Thread.start

    def start(self):
        if getattr(self, "_target", None) is not None and self._target.__qualname__ in targets:
            raise RuntimeError(NO_THREAD)
        return real(self)

    monkeypatch.setattr(threading.Thread, "start", start)


@pytest.mark.parametrize("lost", WRITES)
def test_every_other_book_lands_when_one_is_refused(tmp_path, monkeypatch, capsys, lost):
    _refuse(tmp_path, monkeypatch, lost)
    caught = _captured(tmp_path, monkeypatch)
    assert isinstance(caught, tracer.BookRefused) and caught.returncode == 0, repr(caught)
    assert caught.errno == errno.ENOSPC and lost in str(caught.filename)
    _assert_the_books_are_out(tmp_path, caught, lost)
    assert not (tmp_path / lost).exists(), "no part of the refused one is left to read as the whole"
    said = capsys.readouterr().err
    assert said.count("a record of this capture was lost") == 1 and lost in said


def test_every_refused_book_is_named_and_the_first_is_raised(tmp_path, monkeypatch, capsys):
    for lost in WRITES:
        _refuse(tmp_path, monkeypatch, lost)
    caught = _captured(tmp_path, monkeypatch)
    assert isinstance(caught, tracer.BookRefused) and WRITES[0] in str(caught.filename)
    said = capsys.readouterr().err
    assert all(lost in said for lost in WRITES)
    assert (tmp_path / "trace.log").stat().st_size, "the raw log is out"


SIDE = {"argv_log_path": "argv", "diagnostics_path": "diag", "jsgate_state_path": "gate"}


@pytest.mark.parametrize("lost", SIDE.values())
def test_the_books_the_sweep_does_not_write_are_guarded_too(tmp_path, monkeypatch, lost):
    """`WRITES` holds none of these three; each is refused at its own copy and the invocation log after it lands."""
    real = tracer._copy_regular

    def refusing(source, target):
        if os.path.basename(target) == lost:
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(source, target)

    monkeypatch.setattr(tracer, "_copy_regular", refusing)

    class Build(_Shim):
        def __call__(self, cmd, cwd=None, env=None, **kw):
            for name in ("bwrap-argv.jsonl", "jsgate_state", "capture-diagnostics.jsonl"):
                with open(os.path.join(os.path.dirname(env["BST_TRACE_INVOCATION_LOG"]), name), "w") as handle:
                    handle.write("{}\n")
            return super().__call__(cmd, cwd=cwd, env=env)

    (tmp_path / lost).write_text("an earlier run's")
    out = {key: str(tmp_path / name) for key, name in SIDE.items()}
    failed = []
    with pytest.raises(tracer.BookRefused):
        _capture(tmp_path, monkeypatch, Build(), invocation_log_path=str(tmp_path / "inv"), lost_books=failed, **out)
    assert [target for target, _ in failed] == [str(tmp_path / lost)]
    assert not (tmp_path / lost).exists(), "nor an earlier run's in its place"
    assert (tmp_path / "inv").stat().st_size and all((tmp_path / name).exists() for name in set(SIDE.values()) - {lost})


@pytest.mark.parametrize("stopped", [RuntimeError("POOL LOST 2 TOKENS"), tracer.ModelRefusal("no model")])
def test_a_pool_that_fails_to_stop_beside_a_refused_book_is_said(tmp_path, monkeypatch, capsys, stopped):
    _refuse(tmp_path, monkeypatch, WRITES[0])
    real = tracer.Pool.stop

    def stop(self):
        real(self)
        raise stopped

    monkeypatch.setattr(tracer.Pool, "stop", stop)
    caught = _captured(tmp_path, monkeypatch)
    if isinstance(stopped, tracer.ModelRefusal):
        assert caught is stopped, "a refused model is no capture that lost a record"
    else:
        assert isinstance(caught, tracer.BookRefused)
        assert "teardown failed: RuntimeError: POOL LOST 2 TOKENS" in capsys.readouterr().err


def test_an_error_that_is_no_os_error_ends_no_other_copy(tmp_path, monkeypatch):
    def broken(*_args, **_kw):
        raise RecursionError("too deep")

    monkeypatch.setattr(tracer, "_copy_invocation_log", broken)
    caught = _captured(tmp_path, monkeypatch)
    assert isinstance(caught, tracer.BookRefused) and "RecursionError: too deep" in str(caught)
    _assert_the_books_are_out(tmp_path, caught, WRITES[0])


def test_the_note_names_no_errno_that_is_not_one():
    stop = tracer.CaptureInterrupted("stopped", fault=tracer.BookRefused(RecursionError("too deep"), None))
    note = tracer._books_note(stop, "plane2.json")
    assert "too deep" in note and "errno" not in note


def test_a_copy_cut_part_way_leaves_nothing_but_a_device_alone(tmp_path, monkeypatch, device):
    source, target = tmp_path / "source", tmp_path / "target"
    source.write_text("a row\n" * 8)

    def short(reader, writer):
        writer.write(reader.read(9))
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(tracer.shutil, "copyfileobj", short)
    for path in (target, device[0]):
        with pytest.raises(OSError):
            tracer._copy_regular(str(source), str(path))
    assert not target.exists() and device[1] == []


def test_a_source_no_fd_is_left_for_is_a_failed_copy(tmp_path, monkeypatch):
    def none_left(path, flags):
        raise OSError(errno.EMFILE, "Too many open files", path)

    monkeypatch.setattr(tracer, "regular_file", none_left)
    with pytest.raises(OSError):
        tracer._copy_regular(str(tmp_path / "source"), str(tmp_path / "target"))


@pytest.fixture
def no_reader(monkeypatch):
    def ready():
        raise RuntimeError(NO_THREAD)

    progress.set_on_raw_log_ready(ready)
    yield
    progress.set_on_raw_log_ready(None)


def test_a_reader_that_cannot_start_costs_no_copy(tmp_path, monkeypatch, capsys, no_reader):
    assert _captured(tmp_path, monkeypatch) is None
    _assert_the_books_are_out(tmp_path, None)
    assert NO_THREAD in capsys.readouterr().err


def test_a_reader_that_cannot_start_costs_an_interrupted_capture_no_copy(tmp_path, monkeypatch, no_reader):
    from tests.unit.test_an_interrupted_pool_stop_still_copies_the_books_out import _interrupted_in_broker

    _interrupted_in_broker(monkeypatch)
    caught = _captured(tmp_path, monkeypatch)
    assert isinstance(caught, tracer.CaptureInterrupted) and caught.raw_log_refused is None
    assert all((tmp_path / name).exists() for name in WRITES[:3])


def test_a_compressor_refused_its_thread_compresses_after_the_report(tmp_path, monkeypatch):
    plain = tmp_path / bga_snapshot.RAW_LOG_NAME[:-3]
    _refuse_threads(monkeypatch, "RawLogCompressor._compress")

    def capture(_argv):
        plain.write_text("START\n")
        tracer.progress.raw_log_signals()
        with pytest.raises(RuntimeError):
            progress.raw_log_ready()
        return 0

    assert bga_snapshot._run_capture(capture, [], str(tmp_path), keep_raw=True) == 0
    assert (tmp_path / bga_snapshot.RAW_LOG_NAME).exists() and not plain.exists()


def test_a_sampler_refused_its_thread_leaves_the_build_running(tmp_path, monkeypatch, capsys):
    _refuse_threads(monkeypatch, "HostSampler._run", "ElementCpuSampler._run")
    host, cpu = tmp_path / "host.jsonl", tmp_path / "cpu.jsonl"
    ran = []
    element = tracer.ElementCpuSampler(str(cpu), str(tmp_path / "none"))
    with tracer.HostSampler(str(host)), element:
        element._write({"kind": "another writer's row"})
        ran.append(True)
    assert ran and tracer.read_host_samples(str(host))["samples"] == []
    assert "another writer's row" in cpu.read_text(), "the file stays open for its other writers"
    said = capsys.readouterr().err
    assert said.count(NO_THREAD) == 2 and "host CPU and memory" in said and "per-element CPU" in said


def _jobserver_report(tmp_path, **lost):
    paths = {
        name: str(tmp_path / name)
        for name in ("jobserver_ledger_path", "jobserver_status_path", "broker_status_path", "jobserver_decisions_path")
    }
    capture = {"jobserver": 4, "jobserver_seed": 3, "jobserver_auth": "fifo", "jobserver_pool_mode": "dynamic"}
    capture |= {"capacity": 4, "plan_path": None, "element_kinds_present": True, "jobserver_wrappers": None}
    return report_block(capture | paths | {"lost": {paths[name] for name in lost}, "psi_withdraw_counter": len})


def test_no_figure_is_read_from_a_lost_ledger(tmp_path):
    block = _jobserver_report(tmp_path, jobserver_ledger_path=1, jobserver_status_path=1, jobserver_decisions_path=1)
    assert block["jobserver_shares"]["ticks"] is None and block["jobserver_shares"]["unreadable"] == "lost"
    assert block["jobserver_holds"]["unreadable"] == block["jobserver_waits"]["unreadable"] == "lost"
    assert block["jobserver_tokens_by_element"] is None and block["jobserver_decisions"] is None
    pool = block["jobserver_pool"]
    assert [pool[key] for key in ("moves", "leaks", "pool_max", "controller_stopped")] == [None] * 4
    assert pool["memory"]["rss_withheld"] is None and pool["memory"]["psi_memory_withdraws"] is None
    whole = _jobserver_report(tmp_path)
    assert whole["jobserver_shares"]["ticks"] == 0 and whole["jobserver_decisions"] == [], "none written is no loss"


def test_a_refused_stderr_tree_ends_no_other_copy_and_says_why(tmp_path, monkeypatch, capsys):
    """`shutil.Error` carries a list and no errno."""
    monkeypatch.setattr(tracer.shutil, "copytree", _raising(shutil.Error([("a", "b", "No space left on device")])))

    class Build(_Shim):
        def __call__(self, cmd, cwd=None, env=None, **kw):
            os.mkdir(os.path.join(os.path.dirname(env["BST_TRACE_INVOCATION_LOG"]), "capture-diagnostics.jsonl.stderr"))
            return super().__call__(cmd, cwd=cwd, env=env)

    out = {"invocation_log_path": str(tmp_path / "inv"), "diagnostics_path": str(tmp_path / "diag")}
    with pytest.raises(tracer.BookRefused):
        _capture(tmp_path, monkeypatch, Build(), **out)
    assert (tmp_path / "inv").stat().st_size and (tmp_path / "diag").exists()
    said = capsys.readouterr().err
    assert "No space left on device" in said and "None" not in said.split("lost: ")[1].splitlines()[0]


def test_a_short_file_the_disk_refuses_at_its_flush_leaves_no_empty_one(tmp_path):
    source, target = tmp_path / "source", tmp_path / "target"
    source.write_text("a row shorter than the write buffer")
    soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, hard))
    try:
        with pytest.raises(OSError):
            tracer._copy_regular(str(source), str(target))
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))
    assert not target.exists()


def _analyzed(decisions, holds, **lost):
    """`analyze`'s jobserver block over four elements: a holder, one that drew, one the pool was offered to, a pin."""
    report = {"jobserver": 4, "jobserver_pool": {}, "project_max_jobs": 4, "jobserver_decisions": decisions}
    report |= {"jobserver_admission_wait_by_element": {}, "jobserver_pool_series": [], "jobserver_rows_rejected": {}}
    report["jobserver_shares"] = {"tokens_idle_share": 0.0, "tokens_starved_share": 0.0, "ticks": 1}
    peaks = {"held.bst": 2, "drew.bst": 7, "idle.bst": 2, "pin.bst": 1}
    report["per_element_parallelism"] = [{"element": uid, "peak_work_concurrency": n} for uid, n in peaks.items()]
    report |= lost
    return report, compute_jobserver_block(report, list(peaks), tokens_by_element=holds)["per_element"]


def test_a_lost_file_changes_no_verdict_but_to_none():
    joined = {"kind": "make", "max_jobs": 4, "decision": "joined"}
    decisions = [joined | {"element": uid} for uid in ("held.bst", "drew.bst", "idle.bst")]
    decisions.append(joined | {"element": "pin.bst", "decision": "pinned", "max_jobs": 1})
    holds = {"held.bst": {"tokens_held_max": 3}}
    shares = {"tokens_idle_share": None, "tokens_starved_share": None, "ticks": None, "unreadable": "lost"}
    _, whole = _analyzed(decisions, holds)
    assert [whole[uid]["verdict"] for uid in sorted(whole)] == ["drew", "held", "offered, not drawn", "pinned"]
    report, no_decisions = _analyzed(None, holds)
    _, no_ledger = _analyzed(decisions, None, jobserver_shares=shares)
    for uid, row in whole.items():
        assert [no_decisions[uid][key] for key in ("joined", "verdict", "max_jobs")] == [None] * 3, uid
        kept = (row["joined"], row["verdict"]) if uid == "pin.bst" else (None, None)
        assert (no_ledger[uid]["joined"], no_ledger[uid]["verdict"]) == kept, uid
        assert no_ledger[uid]["max_jobs"] == row["max_jobs"]
    assert jobserver_decisions_lost(report)
    assert not jobserver_decisions_lost({"jobserver": 4}) and not jobserver_decisions_lost(
        {"jobserver_decisions": None}
    )


@pytest.mark.parametrize("decisions, refused", [(None, True), ([], False)])
def test_no_width_is_advised_when_the_pins_were_lost(monkeypatch, decisions, refused):
    row = {"element": "a.bst", "recommended_max_jobs": 8, "max_jobs_change": 4, "refusal": None}
    monkeypatch.setattr("bga.correlate.compute_max_jobs_advice", lambda *_a, **_kw: {"elements": [dict(row)]})
    analyzer = SimpleNamespace(
        read_host_samples=lambda: {"samples": [1]}, graph=SimpleNamespace(elements=[]), normalized_tasks=[]
    )
    [said] = cli._max_jobs_advice(analyzer, {"jobserver": 4, "jobserver_decisions": decisions})["elements"]
    assert (said["recommended_max_jobs"], said["max_jobs_change"]) == ((None, None) if refused else (8, 4))
    assert bool(said["refusal"]) == refused


def test_a_refused_report_is_said_and_no_half_of_it_is_kept(tmp_path, capsys, monkeypatch, device):
    out = tmp_path / "plane2.json"
    out.write_text('{"earlier": 1}')

    def half(report, handle, **_kw):
        handle.write('{"proc')
        raise OSError(errno.ENOSPC, "No space left on device")

    with monkeypatch.context() as patch:
        patch.setattr(tracer.json, "dump", half)
        assert tracer._report_kept(str(out), {}, None, again=True) is False
        assert "could not be written" in capsys.readouterr().err
        assert out.read_text() == '{"earlier": 1}', "this run's first report, when only the rewrite is refused"
        assert tracer._report_kept(str(out), {}, None) is False
    assert os.listdir(tmp_path) == ["device"], "an earlier run's report is not this one's"
    assert tracer._report_kept(str(device[0]), {"a": 1}, None) and device[1] == [], "a device is written in place"
    assert tracer._report_kept(str(out), {"a": 1}, None) and json.loads(out.read_text()) == {"a": 1}


def test_a_refused_file_that_cannot_be_removed_is_emptied(tmp_path, monkeypatch):
    out = tmp_path / "plane2.json"
    out.write_text('{"proc')
    monkeypatch.setattr(tracer.os, "remove", _raising(PermissionError(errno.EACCES, "not our directory")))
    tracer._discard(str(out))
    assert out.read_text() == ""


def test_a_report_keeps_the_mode_the_link_and_the_long_name_it_was_given(tmp_path):
    real, link, long = tmp_path / "real.json", tmp_path / "p.json", tmp_path / ("n" * 246 + ".json")
    real.write_text("{}")
    real.chmod(0o600)
    link.symlink_to(real)
    assert tracer._report_kept(str(link), {"a": 1}, None) and tracer._report_kept(str(long), {"a": 1}, None)
    assert link.is_symlink() and json.loads(real.read_text()) == {"a": 1} == json.loads(long.read_text())
    assert real.stat().st_mode & 0o777 == 0o600


def test_a_report_reaches_a_pipe_named_by_its_descriptor():
    """`>(cmd)`'s shape: `/dev/fd/N`, whose real path names no file."""
    reader, writer = os.pipe()
    try:
        assert tracer._report_kept(f"/dev/fd/{writer}", {"a": 1}, None)
        assert json.loads(os.read(reader, 100)) == {"a": 1}
    finally:
        os.close(reader)
        os.close(writer)


def test_the_archive_has_its_name_only_once_whole(tmp_path, monkeypatch):
    plain, packed = tmp_path / bga_snapshot.RAW_LOG_NAME[:-3], tmp_path / bga_snapshot.RAW_LOG_NAME
    plain.write_text("START\n")
    seen = []
    monkeypatch.setattr(bga_snapshot.shutil, "copyfileobj", lambda *_a, **_k: seen.append(packed.exists()))
    bga_snapshot._compress_raw_log(str(tmp_path))
    assert seen == [False] and packed.exists() and not plain.exists()


BST = """#!/bin/sh
trap 'echo stopped; exit 130' INT
echo one; echo two
[ "$2" = short.bst ] && exit 0
while :; do echo filling; sleep 0.01; done
"""


def _logged(tmp_path, monkeypatch, target, limit):
    """A real build under a log the kernel refuses past `limit` bytes (`RLIMIT_FSIZE`), beside what was said lost."""
    script = tmp_path / "bst"
    script.write_text(BST)
    script.chmod(0o755)
    log, failed = tmp_path / "build.log", []
    monkeypatch.setattr("tools.bst_run_wrapped._to_stderr", lambda _line: None)  # pytest's own capture is a file too
    soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (limit, hard))
    try:
        returncode = tracer._logged_build(str(tmp_path), [str(script), "build", target], str(log), failed)
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))
    return returncode, log, failed


def test_a_log_refused_mid_build_is_a_lost_record_and_the_build_is_stopped(tmp_path, monkeypatch):
    returncode, log, [(target, error)] = _logged(tmp_path, monkeypatch, "long.bst", 2000)
    assert (returncode, target, error.stopped, error.errno) == (130, str(log), True, errno.EFBIG)
    assert log.stat().st_size == 2000 and "INFO: two" in log.read_text(), "what it had is kept"


def test_a_log_refused_at_its_last_line_leaves_the_build_finished(tmp_path, monkeypatch):
    returncode, log, failed = _logged(tmp_path, monkeypatch, "short.bst", resource.RLIM_INFINITY)
    assert (returncode, failed) == (0, []) and "Return code: 0" in log.read_text()
    returncode, log, [(_target, error)] = _logged(tmp_path, monkeypatch, "short.bst", log.stat().st_size - 10)
    assert (returncode, error.stopped, error.errno) == (0, False, errno.EFBIG)


def test_a_log_refused_at_its_first_line_starts_no_build_and_is_a_lost_record(tmp_path, monkeypatch):
    monkeypatch.setattr("tools.bst_run_wrapped.start_build", lambda *_a, **_kw: pytest.fail("a build with no log"))
    returncode, _log, [(_target, error)] = _logged(tmp_path, monkeypatch, "long.bst", 5)
    assert (returncode, error.stopped, error.errno) == (1, True, errno.EFBIG)


def test_an_interrupt_outlives_a_close_the_full_disk_refuses(tmp_path, monkeypatch):
    def cut(_project, _cmd, out_f, **_how):
        out_f.write("x" * 100)  # owed, and refused at the close
        raise KeyboardInterrupt

    monkeypatch.setattr(tracer, "run_wrapped", cut)
    with pytest.raises(KeyboardInterrupt):
        _logged(tmp_path, monkeypatch, "long.bst", 10)


def test_a_log_that_cannot_be_opened_starts_no_build(tmp_path, monkeypatch):
    monkeypatch.setattr(tracer, "run_wrapped", lambda *_a, **_kw: pytest.fail("a build with no log"))
    failed = []
    with pytest.raises(FileNotFoundError):
        tracer._logged_build(str(tmp_path), ["bst", "build", "a.bst"], str(tmp_path / "no" / "log"), failed)
    assert failed == []


def test_a_refused_log_ends_no_copy_and_the_build_is_reported(tmp_path, monkeypatch):
    log, failed = str(tmp_path / "build.log"), []
    refused = tracer.LogRefused(OSError(errno.ENOSPC, "No space left on device"), 130, stopped=True)
    monkeypatch.setattr(tracer, "run_wrapped", _raising(refused))
    out = {"wrapped_log_path": log, "jobserver_status_path": str(tmp_path / "status")}
    with pytest.raises(tracer.BookRefused) as raised:
        _capture(tmp_path, monkeypatch, _Shim(), lost_books=failed, **out)
    assert raised.value.returncode == 130 and failed == [(log, refused)]
    assert (tmp_path / "trace.log").exists() and (tmp_path / "status").exists()


@pytest.mark.parametrize("stopped, said", [(True, "The build was stopped (130)"), (False, "The build finished (130)")])
def test_the_report_of_a_build_with_a_refused_log_says_which(tmp_path, monkeypatch, capsys, stopped, said):
    refused = tracer.LogRefused(OSError(errno.ENOSPC, "No space left on device"), 130, stopped=stopped)
    monkeypatch.setattr(tracer, "read_cache_key_set_from_plane1_log", lambda _path: {"elements": 1})
    (tmp_path / "build.log").write_text("")
    extracted = []
    monkeypatch.setattr("tools.bst_extract_run.extract_run", lambda *_a, **kw: extracted.append(kw["interrupted"]))
    out, _exited = _stub_run(monkeypatch, tmp_path, 130, (str(tmp_path / "build.log"), refused))
    report, told = json.loads(out.read_text()), capsys.readouterr().err
    assert said in told and ("re-run with --diagnose" in told) != stopped, "the cause is known"
    assert extracted == [stopped], "a build bga stopped is an unfinished one, and no later run's baseline"
    assert report["lost_records"] == ["build.log", "trace.log"] and report["cache_key_set"] is None, (
        "a cut block has fewer keys"
    )


def _stub_run(monkeypatch, tmp_path, returncode, lost=None):
    """`main run` over a build that leaves a whole trace and one refused record: `lost`, a build log, or the argv log."""

    def build(_project, _cmd, raw_log_path, **_kw):
        with open(raw_log_path, "w", encoding="utf-8") as handle:
            handle.write("START pid=2 ppid=1 ts=1.0 element=a.bst cmd=/usr/bin/cc\n")
        refused = OSError(errno.ENOSPC, "No space left on device", "argv.jsonl")
        _kw["lost_books"].append(lost or ("out/argv.jsonl", refused))
        raise tracer.BookRefused(refused, returncode)

    monkeypatch.setattr(tracer, "run_traced_build", build)
    (tmp_path / "project.conf").write_text("name: p\n")
    out = tmp_path / "plane2.json"
    logged = ["--wrapped-log", lost[0], "--run-dir", str(tmp_path / "run")] if lost else []
    return out, tracer.main(["run", *logged, str(tmp_path), str(out), "--", "bst", "build", "a.bst"])


@pytest.mark.parametrize("returncode, status", [(0, 1), (255, 255)])
def test_a_finished_build_that_lost_a_record_still_reports(tmp_path, monkeypatch, capsys, returncode, status):
    out, exited = _stub_run(monkeypatch, tmp_path, returncode)
    report = json.loads(out.read_text())
    assert exited == status and report["process_count"] == 1
    assert report["lost_records"] == ["argv.jsonl", "trace.log"] and "argv.jsonl" in tracer._format_text(report)
    assert report["wrapped_command_exit_code"] == returncode, "the build's own status, not the capture's"
    assert ("The wrapped build failed" in capsys.readouterr().err) == bool(returncode)
    assert bga_snapshot._lost_a_record(exited) == (True, returncode)
    assert bga_snapshot._lost_a_record(77) == (False, 77)


_REFUSED = """
def refused(source, target, real=t._copy_regular):
    if target.endswith("diagnostics.jsonl"):
        raise OSError(28, "No space left on device")
    return real(source, target)
t._copy_regular = refused
from tools import bga_snapshot
"""


def test_a_no_inject_snapshot_that_lost_its_only_record_says_so_and_exits_1(tmp_path, monkeypatch):
    from tests.unit import test_a_sigterm_snapshot_reads_as_an_interrupt as snapshots

    driver = snapshots._DRIVER.replace("from tools import bga_snapshot\n", _REFUSED.replace("{", "{{"))
    monkeypatch.setattr(snapshots, "_DRIVER", driver.replace("main(sys", "main(['--no-inject'] + sys"))
    proc, *_rest = snapshots._start(tmp_path, FAKE_BST_EXIT="0")
    assert proc.wait(60) == 1
    said = (tmp_path / "err").read_text()
    assert "a record of this capture was lost" in said and "The build exited 0" in " ".join(said.split())
    assert "how often the bwrap shim ran is not known" in said and "ran 0 times" not in said


@pytest.mark.parametrize(
    "build, short, stopped, exits", [(0, True, False, 1), (0, True, True, 1), (3, True, False, 3), (0, False, False, 0)]
)
def test_an_analyzed_snapshot_that_lost_a_record_exits_1_over_a_good_build(
    tmp_path, monkeypatch, capsys, build, short, stopped, exits
):
    def capture(argv):
        os.makedirs(os.path.join(os.path.dirname(argv[argv.index("--wrapped-log") + 1]), bga_snapshot.RUN_SUBDIR))
        monkeypatch.setattr(tracer, "last_short_build_exit", build if short else None)
        monkeypatch.setattr(tracer, "last_build_stopped", stopped)
        return build or int(short)

    (tmp_path / "project.conf").write_text("name: p\nmin-version: 2.0\n")
    (tmp_path / "bst").write_text("#!/bin/sh\n")
    (tmp_path / "bst").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(tracer, "last_short_build_exit", None)
    monkeypatch.setattr(tracer, "last_build_stopped", False)
    monkeypatch.setattr(tracer, "main", capture)
    seen = []
    monkeypatch.setattr(bga_snapshot, "_analyze", lambda *_a, **kw: (seen.append(kw["build_exit"]), None))
    assert bga_snapshot.main(["--project", str(tmp_path), "--no-progress", "--", "bst", "build", "t.bst"]) == exits
    said = capsys.readouterr().err
    assert seen == [build]
    assert ("The build succeeded, but this capture lost a record" in said) == (short and not build and not stopped)
    assert ("The build was stopped when its log was refused" in said) == stopped, "whatever exit it gave"
    assert ("bst exited 3" in said) == (build == 3)


def test_the_next_capture_does_not_inherit_the_loss(tmp_path, monkeypatch):
    _stub_run(monkeypatch, tmp_path, 0)
    monkeypatch.setattr(tracer, "run_traced_build", lambda *_a, **_k: (_ for _ in ()).throw(tracer.TraceError("no")))
    assert tracer.main(["run", str(tmp_path), str(tmp_path / "again.json"), "--", "bst", "build", "a.bst"]) == 1
    assert bga_snapshot._lost_a_record(1) == (False, 1)


def test_the_disk_is_really_full(tmp_path):
    """The copies onto a real full filesystem: each names itself, none leaves half a file."""
    script = tmp_path / "run.py"
    script.write_text(
        "import os, sys\n"
        f"sys.path.insert(0, {str(os.path.dirname(os.path.dirname(tracer.__file__)))!r})\n"
        "from tools import bst_native_build_tracer as t\n"
        "failed = []\n"
        "rows = '{\"element\": \"a.bst\"}\\n' * 4000\n"
        "for name in 'abc':\n"
        "    with t._book(f'{sys.argv[1]}/{name}', failed):\n"
        "        t._copy_regular(sys.argv[2], f'{sys.argv[1]}/{name}')\n"
        "def half(path, out):\n"
        "    with open(out, 'w') as handle: handle.write(rows)\n"
        "with t._book(sys.argv[1] + '/d', failed): half(None, sys.argv[1] + '/d')\n"
        "print(len(failed), sorted(os.listdir(sys.argv[1])), {e.errno for _, e in failed})\n"
    )
    full, source = tmp_path / "full", tmp_path / "source"
    full.mkdir()
    source.write_bytes(b"x" * 64 * 1024)
    done = subprocess.run(
        ["unshare", "-rm", "sh", "-c", 'mount -t tmpfs -o size=16k none "$1" && exec python3 "$2" "$1" "$3"', "sh"]
        + [str(full), str(script), str(source)],
        capture_output=True,
        text=True,
    )
    if "mount" in done.stderr or "unshare" in done.stderr:
        pytest.skip("this host refuses an unprivileged user namespace (unshare -Urm)")
    assert done.stdout.strip() == f"4 [] {{{errno.ENOSPC}}}", done.stdout + done.stderr


@pytest.mark.parametrize("returncode, status", [(0, 1), (255, 255)])
def test_a_trace_kept_where_it_was_is_reported_from_there(tmp_path, monkeypatch, capsys, returncode, status):
    """UX-2682: a disk with no room for a second copy of the trace."""
    kept, out = tmp_path / "kept.log", tmp_path / "plane2.json"
    kept.write_text("START pid=2 ppid=1 ts=1.0 element=a.bst cmd=/usr/bin/cc\n")
    (tmp_path / "project.conf").write_text("name: p\n")
    monkeypatch.setattr(tracer, "run_traced_build", _raising(tracer.RawLogRefused("no room", str(kept), returncode)))
    exited = tracer.main(["run", str(tmp_path), str(out), "--", "bst", "build", "a.bst"])
    report, said = json.loads(out.read_text()), capsys.readouterr().err
    assert (exited, report["process_count"], report["wrapped_command_exit_code"]) == (status, 1, returncode)
    assert "Error: no room" in said and "its report follows." in said and "lost_records" not in report
    assert bga_snapshot._lost_a_record(exited) == (True, returncode) and kept.exists()


def test_no_trace_kept_is_no_report(tmp_path, monkeypatch):
    (tmp_path / "project.conf").write_text("name: p\n")
    monkeypatch.setattr(tracer, "run_traced_build", _raising(tracer.RawLogRefused("a FIFO", None, 0)))
    assert tracer.main(["run", str(tmp_path), str(tmp_path / "out.json"), "--", "bst", "build", "a.bst"]) == 1
    assert not (tmp_path / "out.json").exists()


@pytest.mark.parametrize("cut", [False, True])
def test_an_interrupted_capture_reads_the_trace_its_disk_had_no_room_to_copy(tmp_path, monkeypatch, cut):
    """UX-2682: a refused copy keeps the trace for the report; one the user cut is analyzed as nothing."""
    from tests.unit.test_an_interrupted_pool_stop_still_copies_the_books_out import _interrupted_in_broker

    def refused(captured, _published, scratch=None):
        tracer.keep_scratch_log(captured, scratch, "trace.log")
        if cut:
            raise tracer.PublishInterrupted("cut")
        return "no room"

    monkeypatch.setattr(tracer, "publish_raw_log", refused)
    _interrupted_in_broker(monkeypatch)
    caught = _captured(tmp_path, monkeypatch)
    assert isinstance(caught, tracer.CaptureInterrupted) and caught.raw_log_refused
    assert (caught.kept is None) == cut and (cut or os.path.exists(caught.kept))


def test_the_report_of_an_interrupted_capture_reads_the_kept_trace(tmp_path, monkeypatch, capsys):
    kept, out = tmp_path / "kept.log", tmp_path / "plane2.json"
    kept.write_text("START pid=2 ppid=1 ts=1.0 element=a.bst cmd=/usr/bin/cc\n")
    (tmp_path / "project.conf").write_text("name: p\n")
    stop = tracer.CaptureInterrupted("stopped", raw_log_refused="no room", kept=str(kept))
    monkeypatch.setattr(tracer, "run_traced_build", _raising(stop))
    exited = tracer.main(["run", str(tmp_path), str(out), "--", "bst", "build", "a.bst"])
    assert (exited, json.loads(out.read_text())["process_count"]) == (130, 1)
    assert "Error: no room" in capsys.readouterr().err


@pytest.mark.parametrize("code, short", [(errno.ENOSPC, True), (errno.EDQUOT, True), (errno.EIO, False)])
def test_a_full_trace_disk_names_the_trace_too(tmp_path, monkeypatch, code, short):
    """UX-2682: the hook drops a refused line unsaid, so a book refused for space on that disk is its witness."""
    lost = (str(tmp_path / "argv.jsonl"), OSError(code, "refused"))
    asked = []
    real = tracer.load_and_summarize
    monkeypatch.setattr(tracer, "load_and_summarize", lambda *a, **k: asked.append(k["trace_short"]) or real(*a, **k))
    out, _exited = _stub_run(monkeypatch, tmp_path, 0, lost)
    assert asked == [short] and (len(json.loads(out.read_text())["lost_records"]) == 2) == short


def test_a_full_disk_the_trace_is_not_on_says_nothing_of_it(tmp_path, monkeypatch):
    """The trace's disk is the one its scratch was made on, `TMPDIR`'s when the project refused it."""
    lost = [(str(tmp_path / "argv.jsonl"), OSError(errno.ENOSPC, "refused"))]
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    monkeypatch.setattr(tracer.tempfile, "tempdir", None)
    with tracer.capture_scratch("/proc", "trace-") as scratch:
        assert scratch.startswith(str(tmp_path))
    assert tracer._trace_disk_filled(lost, "/proc")
    assert not tracer._trace_disk_filled([("/proc/argv.jsonl", lost[0][1])], "/proc")


def test_a_short_trace_gives_no_element_a_read_set(tmp_path, monkeypatch):
    log, seen = tmp_path / "trace.log", []
    log.write_text("START pid=2 ppid=1 ts=1.0 element=a.bst cmd=/usr/bin/cc\n")
    monkeypatch.setattr(tracer.OpensReader, "finish", lambda self, _r: seen.append(self.unnamed_cuts) or {})
    tracer.load_and_summarize(str(log))
    tracer.load_and_summarize(str(log), trace_short=True)
    assert seen == [0, 1]


def test_a_signal_after_a_stopped_build_does_not_call_it_completed(tmp_path, monkeypatch, capsys):
    refused = tracer.LogRefused(OSError(errno.ENOSPC, "No space left on device"), 0, stopped=True)
    monkeypatch.setattr(tracer, "load_and_summarize", _raising(KeyboardInterrupt()))
    with contextlib.suppress(FileNotFoundError):
        _stub_run(monkeypatch, tmp_path, 0, (str(tmp_path / "build.log"), refused))
    said = capsys.readouterr().err
    assert "The build did not finish either" in said and "build itself completed" not in said


def test_a_log_refused_under_a_wrapper_is_the_captures_lost_record(tmp_path, monkeypatch):
    log, failed = str(tmp_path / "build.log"), []
    error = tracer.LogRefused(OSError(errno.ENOSPC, "No space left on device"), 0, stopped=True)

    monkeypatch.setattr(tracer, "is_bst_command", lambda _cmd: False)

    def build(*_args, **_kw):
        tracer.capture_owner.current().began = True
        raise error

    monkeypatch.setattr(tracer, "run_wrapper_command", build)
    with pytest.raises(tracer.BookRefused) as raised:
        _capture(tmp_path, monkeypatch, _Shim(), lost_books=failed, wrapped_log_path=log)
    assert raised.value.returncode == 0 and failed == [(log, error)]


def test_a_signal_whose_stop_found_the_log_refused_says_the_log_is_short(tmp_path, monkeypatch):
    def stopped(*_args, **_kw):
        tracer.capture_owner.current().began = True
        raise KeyboardInterrupt from OSError(errno.ENOSPC, "No space left on device")

    log, failed = str(tmp_path / "build.log"), []
    monkeypatch.setattr(tracer, "run_wrapped", stopped)
    with pytest.raises(tracer.CaptureInterrupted):
        _capture(tmp_path, monkeypatch, _Shim(), lost_books=failed, wrapped_log_path=log)
    [(target, error)] = failed
    assert (target, error.errno, error.stopped) == (log, errno.ENOSPC, True)


@pytest.mark.parametrize("refused, status", [("rewrite", 1), ("extraction", 1), ("no bst", 0), (None, 0)])
def test_a_disk_that_fills_after_the_first_report_is_in_the_exit_status(tmp_path, monkeypatch, capsys, refused, status):
    """Codex on PR 462: the resolved widths' rewrite, or the run directory, refused after a good build and a good report."""

    def build(_project, _cmd, raw_log_path, **_kw):
        with open(raw_log_path, "w", encoding="utf-8") as handle:
            handle.write("START pid=2 ppid=1 ts=1.0 element=a.bst cmd=/usr/bin/cc\n")
        return 0

    def dump(*args):
        writes.append(args)
        if refused == "rewrite" and len(writes) == 2:
            raise OSError(errno.ENOSPC, "No space left on device")
        real(*args)

    def extract(*_args, **_kw):
        if refused in ("extraction", "no bst"):
            raise OSError(errno.ENOSPC if refused == "extraction" else errno.ENOENT, "refused")

    writes, real = [], tracer._dump_report
    monkeypatch.setattr(tracer, "run_traced_build", build)
    monkeypatch.setattr(tracer, "_dump_report", dump)
    monkeypatch.setattr("tools.bst_extract_run.extract_run", extract)
    monkeypatch.setattr("bga.plane2.resolved_widths", lambda _path: {"a.bst": 2})
    monkeypatch.setattr("bga.plane2.apply_resolved_widths", lambda *_a: True)
    (tmp_path / "project.conf").write_text("name: p\n")
    (tmp_path / "build.log").write_text("")
    out = tmp_path / "plane2.json"
    log, run = str(tmp_path / "build.log"), str(tmp_path / "run")
    argv = ["run", "--wrapped-log", log, "--run-dir", run, str(tmp_path), str(out), "--", "bst", "build", "a.bst"]
    assert tracer.main(argv) == status and json.loads(out.read_text())["process_count"] == 1
    assert bga_snapshot._lost_a_record(status) == (bool(status), 0)
