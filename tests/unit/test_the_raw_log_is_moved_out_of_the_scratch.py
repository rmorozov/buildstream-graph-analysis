"""UX-1434: the raw log leaves the capture scratch into the destination's own
inode, by a kernel copy where it can be one, in a timed phase of its own.

A rename over the destination dropped its ACLs, group, hard links and
symlink in four reviews on #355; writing into it keeps every one.
"""

import ast
import inspect
import os
import textwrap
import threading

import pytest

from bga import progress
from tools import bst_native_build_tracer as tracer


def _scratch_log(tmp_path, data=b"START pid=1\n" * 1000):
    source = tmp_path / "scratch" / "trace.log"
    source.parent.mkdir(exist_ok=True)
    source.write_bytes(data)
    return source


def test_the_destination_keeps_its_inode(tmp_path):
    source = _scratch_log(tmp_path)
    target = tmp_path / "plane2.log"
    target.write_bytes(b"")  # run_traced_build's up-front placeholder
    inode = target.stat().st_ino
    assert tracer.move_out(str(source), str(target)) is True
    assert target.stat().st_ino == inode
    assert target.read_bytes() == source.read_bytes()


def test_a_hard_linked_destination_fills_every_name(tmp_path):
    source = _scratch_log(tmp_path, b"START pid=7\n")
    target = tmp_path / "plane2.log"
    target.write_bytes(b"")
    alias = tmp_path / "archive.log"
    os.link(target, alias)
    tracer.move_out(str(source), str(target))
    assert target.read_bytes() == alias.read_bytes() == b"START pid=7\n"


def test_a_kernel_copy_that_fails_falls_back_to_chunks(tmp_path, monkeypatch):
    source = _scratch_log(tmp_path, b"END pid=1\n" * 1000)

    def refused(*_):
        raise OSError(18, "Invalid cross-device link")

    monkeypatch.setattr(tracer.os, "copy_file_range", refused)
    target = tmp_path / "plane2.log"
    tracer.move_out(str(source), str(target))
    assert target.read_bytes() == b"END pid=1\n" * 1000


def test_the_copy_out_is_a_timed_phase():
    """The move runs inside `progress.timed("raw log copy-out")`, so `tail.json` carries it."""
    tree = ast.parse(textwrap.dedent(inspect.getsource(tracer.publish_raw_log)))
    timed = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.With)
        and any(
            isinstance(item.context_expr, ast.Call)
            and getattr(item.context_expr.func, "attr", "") == "timed"
            and item.context_expr.args
            and getattr(item.context_expr.args[0], "value", None) == "raw log copy-out"
            for item in node.items
        )
    ]
    assert timed, "no `raw log copy-out` phase in publish_raw_log"
    calls = [n.func.id for n in ast.walk(timed[0]) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
    assert "move_out" in calls
    assert "publish_raw_log" in inspect.getsource(tracer.run_traced_build)


def test_an_existing_private_destination_stays_private(tmp_path):
    source = _scratch_log(tmp_path)
    source.chmod(0o644)
    target = tmp_path / "plane2.log"
    target.write_bytes(b"")
    target.chmod(0o600)
    tracer.move_out(str(source), str(target))
    assert target.stat().st_mode & 0o777 == 0o600


def test_a_new_destination_takes_the_callers_umask(tmp_path):
    source = _scratch_log(tmp_path)
    source.chmod(0o644)
    target = tmp_path / "plane2.log"
    old = os.umask(0o077)
    try:
        tracer.move_out(str(source), str(target))
    finally:
        os.umask(old)
    assert target.stat().st_mode & 0o777 == 0o600


def test_a_symlinked_destination_gets_the_capture_through_the_link(tmp_path):
    source = _scratch_log(tmp_path, b"START pid=2\n")
    real = tmp_path / "out" / "capture.log"
    real.parent.mkdir()
    real.write_bytes(b"stale\n")
    link = tmp_path / "raw.log"
    link.symlink_to(real)
    tracer.move_out(str(source), str(link))
    assert link.is_symlink()
    assert real.read_bytes() == b"START pid=2\n"


def test_the_destination_keeps_its_extended_attributes(tmp_path):
    """A named ACL is an xattr (`system.posix_acl_access`); `user.*` stands in where ACLs are off."""
    source = _scratch_log(tmp_path, b"START pid=4\n")
    target = tmp_path / "plane2.log"
    target.write_bytes(b"")
    try:
        os.setxattr(target, "user.bga.reader", b"team")
    except OSError:
        pytest.skip("no user xattrs on this filesystem")
    tracer.move_out(str(source), str(target))
    assert os.getxattr(target, "user.bga.reader") == b"team"


class TestASourceThatIsNotARegularFile:
    """The scratch is sandbox-writable: what sits at `trace.log` is checked, never trusted."""

    def test_a_symlink_is_refused_and_its_target_untouched(self, tmp_path):
        unrelated = tmp_path / "host-secret"
        unrelated.write_bytes(b"not a trace\n")
        unrelated.chmod(0o600)
        source = tmp_path / "trace.log"
        source.symlink_to(unrelated)
        target = tmp_path / "plane2.log"
        target.write_bytes(b"")
        assert tracer.move_out(str(source), str(target)) is False
        assert unrelated.stat().st_mode & 0o777 == 0o600
        assert target.read_bytes() == b""

    def test_a_directory_is_refused(self, tmp_path):
        source = tmp_path / "trace.log"
        source.mkdir()
        target = tmp_path / "plane2.log"
        target.write_bytes(b"")
        assert tracer.move_out(str(source), str(target)) is False

    def test_a_fifo_with_no_writer_is_refused_at_once(self, tmp_path):
        source = tmp_path / "trace.log"
        os.mkfifo(source)
        target = tmp_path / "plane2.log"
        result = []
        worker = threading.Thread(target=lambda: result.append(tracer.move_out(str(source), str(target))), daemon=True)
        worker.start()
        worker.join(5)
        if worker.is_alive():  # unblock the open so the thread can end
            os.close(os.open(source, os.O_WRONLY | os.O_NONBLOCK))
        assert result == [False], "the open waited for a writer"


class TestARefusalIsNotAnEmptyCapture:
    def test_the_placeholder_goes_and_the_reason_comes_back(self, tmp_path, monkeypatch):
        source = tmp_path / "trace.log"
        source.mkdir()
        target = tmp_path / "plane2.log"
        target.write_bytes(b"")
        ready = []
        monkeypatch.setattr(progress, "raw_log_ready", lambda: ready.append(1))
        reason = tracer.publish_raw_log(str(source), str(target))
        assert reason and "no Plane 2 trace was captured" in reason
        assert not target.exists(), "the empty placeholder would read as a capture of zero processes"
        assert ready == []

    def test_a_moved_log_signals_ready(self, tmp_path, monkeypatch):
        source = _scratch_log(tmp_path)
        target = tmp_path / "plane2.log"
        ready = []
        monkeypatch.setattr(progress, "raw_log_ready", lambda: ready.append(1))
        assert tracer.publish_raw_log(str(source), str(target)) is None
        assert ready == [1]

    def test_the_build_raises_the_refusal_after_its_salvage(self, tmp_path, monkeypatch):
        """A FIFO where the scratch log should be: `run_traced_build` raises `RawLogRefused` after `copy_out`."""
        project, raw_log = _stub_build(tmp_path, monkeypatch, os.mkfifo, lambda: None)
        with pytest.raises(tracer.RawLogRefused):
            tracer.run_traced_build(str(project), ["bst", "build", "x.bst"], str(raw_log))
        assert not raw_log.exists()


def _stub_build(tmp_path, monkeypatch, make_log, then):
    """`run_traced_build` with no hook or sandbox: the build makes the scratch log with `make_log`, then calls `then`."""
    project = tmp_path / "proj"
    project.mkdir(exist_ok=True)
    monkeypatch.setattr(tracer, "compile_hook", lambda d: None)
    monkeypatch.setattr(tracer, "compile_token", lambda d: None)
    monkeypatch.setattr(tracer, "compile_jsgate", lambda d: None)
    monkeypatch.setattr(tracer, "install_bwrap_shim", lambda d: "/usr/bin/bwrap")
    monkeypatch.setattr(tracer, "write_bwrap_shim", lambda d: os.path.join(d, "bwrap"))
    monkeypatch.setattr(tracer, "probe_bwrap_shim", lambda p: None)

    def fake_build(cmd, cwd=None, env=None, **kwargs):
        make_log(os.path.join(env["BST_TRACE_BIND_SRC"], "trace.log"))
        then()

        class _Done:
            def wait(self):
                return 0

        return _Done()

    monkeypatch.setattr(tracer.subprocess, "Popen", fake_build)
    return project, tmp_path / "plane2.log"


def _interrupt():
    raise KeyboardInterrupt


class TestAnInterruptedBuildWithNoPlane2:
    def test_the_interrupt_carries_the_refusal(self, tmp_path, monkeypatch):
        project, raw_log = _stub_build(tmp_path, monkeypatch, os.mkfifo, _interrupt)
        with pytest.raises(tracer.CaptureInterrupted) as caught:
            tracer.run_traced_build(str(project), ["bst", "build", "x.bst"], str(raw_log))
        assert caught.value.raw_log_refused and "not a regular file" in caught.value.raw_log_refused
        assert not raw_log.exists()

    def test_an_interrupt_with_a_trace_carries_none(self, tmp_path, monkeypatch):
        def write(path):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("START pid=1\n")

        project, raw_log = _stub_build(tmp_path, monkeypatch, write, _interrupt)
        with pytest.raises(tracer.CaptureInterrupted) as caught:
            tracer.run_traced_build(str(project), ["bst", "build", "x.bst"], str(raw_log))
        assert caught.value.raw_log_refused is None
        assert raw_log.read_text() == "START pid=1\n"

    def test_main_reports_both_and_parses_nothing(self, tmp_path, capsys, monkeypatch):
        import sys

        def refused_and_interrupted(*_args, **_kwargs):
            raise tracer.CaptureInterrupted("interrupted", raw_log_refused="the scratch log was a FIFO")

        def must_not_parse(*_args, **_kwargs):
            raise AssertionError("Plane 2 was parsed from a log that does not exist")

        log = tmp_path / "build.log"
        log.write_text("[wrapper] INFO: Executing command: bst build a.bst\n")
        monkeypatch.setattr(tracer, "run_traced_build", refused_and_interrupted)
        monkeypatch.setattr(tracer, "load_and_summarize", must_not_parse)
        argv = ["bga-capture", "run", "--wrapped-log", str(log), str(tmp_path), str(tmp_path / "out.json")]
        monkeypatch.setattr(sys, "argv", argv + ["--", "bst", "build", "a.bst"])
        assert tracer.main() == 130
        err = capsys.readouterr().err
        assert "Interrupted" in err and "the scratch log was a FIFO" in err, err


def _no_space(*_args):
    raise OSError(28, "No space left on device")


class TestAFullDestinationKeepsTheTrace:
    def test_no_space_is_not_retried_by_chunks(self, tmp_path, monkeypatch):
        source = _scratch_log(tmp_path)
        chunked = []
        monkeypatch.setattr(tracer.os, "copy_file_range", _no_space)
        monkeypatch.setattr(tracer.shutil, "copyfileobj", lambda *a, **k: chunked.append(1))
        with pytest.raises(OSError):
            tracer.move_out(str(source), str(tmp_path / "plane2.log"))
        assert chunked == []

    def test_the_complete_trace_is_kept_in_its_scratch(self, tmp_path, monkeypatch):
        data = b"START pid=3\n" * 7509
        source = _scratch_log(tmp_path, data)
        target = tmp_path / "out" / "plane2.log"
        target.parent.mkdir()
        target.write_bytes(b"")
        ready = []
        monkeypatch.setattr(progress, "_ON_RAW_LOG_READY", lambda: ready.append(1))
        monkeypatch.setattr(tracer.os, "copy_file_range", _no_space)
        monkeypatch.setattr(tracer.shutil, "copyfileobj", _no_space)
        reason = tracer.publish_raw_log(str(source), str(target), scratch=str(tmp_path / "scratch"))
        kept = tmp_path / "scratch" / "plane2.log"
        assert reason and str(kept) in reason and "No space left" in reason, reason
        assert kept.read_bytes() == data
        assert not target.exists(), "a partial copy must not be parsed as the trace"
        assert ready == []
        tracer._KEPT_SCRATCH.clear()


def _kept_path(message):
    return message.split("the complete trace is kept at ", 1)[1].split()[0]


def _failed_capture(tmp_path, monkeypatch, body, raw_log=None, fail=_no_space):
    def write(path):
        with open(path, "wb") as handle:
            handle.write(body)
        os.chmod(path, 0o644)  # the hook's mode: private only while its directory is

    monkeypatch.setattr(tracer.os, "copy_file_range", fail)
    monkeypatch.setattr(tracer.shutil, "copyfileobj", _no_space)
    project, default_log = _stub_build(tmp_path, monkeypatch, write, lambda: None)
    raw_log = raw_log or default_log
    try:
        tracer.run_traced_build(str(project), ["bst", "build", "x.bst"], str(raw_log))
    except (tracer.RawLogRefused, tracer.CaptureInterrupted) as stop:
        return stop, raw_log
    except KeyboardInterrupt:
        pytest.fail("a Ctrl-C in the copy-out escaped as a bare KeyboardInterrupt")
    pytest.fail("the failed capture raised nothing")


class TestAnUnpublishedTraceKeepsItsScratch:
    def test_the_scratch_keeps_only_the_trace_owner_only(self, tmp_path, monkeypatch):
        refusal, raw_log = _failed_capture(tmp_path, monkeypatch, b"START pid=9\n" * 100)
        kept = _kept_path(str(refusal))
        assert open(kept, "rb").read() == b"START pid=9\n" * 100
        assert (refusal.kept, refusal.returncode) == (kept, 0), "what the report is read from"
        assert os.stat(kept).st_mode & 0o777 == 0o600
        scratch = os.path.dirname(kept)
        assert os.stat(scratch).st_mode & 0o777 == 0o700
        assert os.listdir(scratch) == [os.path.basename(kept)], "the shim, hook and records leave with the scratch"
        assert not raw_log.exists()

    def test_the_system_temp_scratch_keeps_it_across_filesystems(self, tmp_path, monkeypatch):
        """The project's `.bga/tmp` unavailable, the destination on another mount: no rename leaves the scratch."""
        systmp = tmp_path / "systmp"
        systmp.mkdir()
        monkeypatch.setattr(tracer.tempfile, "tempdir", str(systmp))
        real_makedirs, real_rename = os.makedirs, os.rename

        def no_project_scratch(path, *args, **kwargs):
            if ".bga" in str(path):
                raise OSError(13, "Permission denied")
            return real_makedirs(path, *args, **kwargs)

        def cross_device(src, dst):
            if not (src.startswith(str(systmp)) and dst.startswith(str(systmp))):
                raise OSError(18, "Invalid cross-device link")
            real_rename(src, dst)

        monkeypatch.setattr(tracer.os, "makedirs", no_project_scratch)
        monkeypatch.setattr(tracer.os, "rename", cross_device)
        refusal, _ = _failed_capture(tmp_path, monkeypatch, b"START pid=4\n" * 50)
        kept = _kept_path(str(refusal))
        assert kept.startswith(str(systmp)), kept
        assert open(kept, "rb").read() == b"START pid=4\n" * 50

    def test_a_second_failed_capture_keeps_the_first(self, tmp_path, monkeypatch):
        raw_log = tmp_path / "shared-out.log"
        first, _ = _failed_capture(tmp_path, monkeypatch, b"START pid=1\n" * 7509, raw_log=raw_log)
        second, _ = _failed_capture(tmp_path, monkeypatch, b"START pid=2\n", raw_log=raw_log)
        one, two = _kept_path(str(first)), _kept_path(str(second))
        assert one != two
        assert open(one, "rb").read() == b"START pid=1\n" * 7509
        assert open(two, "rb").read() == b"START pid=2\n"


class TestCtrlCDuringTheCopyOut:
    def test_the_source_is_kept_and_the_partial_copy_removed(self, tmp_path, monkeypatch):
        body = b"START pid=5\n" * 7509

        def four_bytes_then_ctrl_c(src_fd, dst_fd, count):
            os.write(dst_fd, b"STAR")
            raise KeyboardInterrupt

        stop, raw_log = _failed_capture(tmp_path, monkeypatch, body, fail=four_bytes_then_ctrl_c)
        assert isinstance(stop, tracer.CaptureInterrupted), stop
        assert stop.raw_log_refused and "interrupted" in stop.raw_log_refused, stop.raw_log_refused
        assert open(_kept_path(stop.raw_log_refused), "rb").read() == body
        assert not raw_log.exists(), "four bytes must not be parsed as the trace"
