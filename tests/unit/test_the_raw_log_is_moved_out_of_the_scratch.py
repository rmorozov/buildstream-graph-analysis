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

    def test_the_build_raises_the_refusal_after_its_salvage(self):
        """`run_traced_build` raises `RawLogRefused` once `copy_out` has run; `main` prints it, Plane 1 on disk."""
        source = textwrap.dedent(inspect.getsource(tracer.run_traced_build))
        raises = [
            node
            for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.Raise) and "RawLogRefused" in ast.unparse(node)
        ]
        assert raises, "a refused raw log is never reported"
        assert issubclass(tracer.RawLogRefused, tracer.TraceError)
