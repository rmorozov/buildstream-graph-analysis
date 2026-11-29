"""UX-1434: the raw log leaves the capture scratch by a rename where one
filesystem holds both, and the step is a timed phase of its own.

`shutil.copyfile` of 1.9 GB from page cache: 2.2 s; at ~10 GB, ~12 s
that `tail.json` charged to no phase.
"""

import ast
import errno
import inspect
import os
import textwrap

from tools import bst_native_build_tracer as tracer


def test_one_filesystem_is_a_rename(tmp_path):
    source = tmp_path / "scratch" / "trace.log"
    source.parent.mkdir()
    source.write_bytes(b"START pid=1\n" * 1000)
    inode = source.stat().st_ino
    target = tmp_path / "snap" / "plane2.log"
    target.parent.mkdir()
    tracer.move_out(str(source), str(target))
    assert target.stat().st_ino == inode, "the log was copied, not moved"
    assert not source.exists()


def test_two_filesystems_fall_back_to_a_copy(tmp_path, monkeypatch):
    source = tmp_path / "trace.log"
    source.write_bytes(b"END pid=1\n" * 1000)

    def cross_device(*_):
        raise OSError(errno.EXDEV, "Invalid cross-device link")

    monkeypatch.setattr(tracer.os, "replace", cross_device)
    target = tmp_path / "plane2.log"
    tracer.move_out(str(source), str(target))
    assert target.read_bytes() == b"END pid=1\n" * 1000


def test_the_copy_out_is_a_timed_phase():
    """The move runs inside `progress.timed("raw log copy-out")`, so `tail.json` carries it."""
    tree = ast.parse(textwrap.dedent(inspect.getsource(tracer.run_traced_build)))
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
    assert timed, "no `raw log copy-out` phase in run_traced_build"
    calls = [n.func.id for n in ast.walk(timed[0]) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
    assert "move_out" in calls


def test_an_existing_private_destination_stays_private(tmp_path):
    source = tmp_path / "trace.log"
    source.write_bytes(b"START pid=1\n")
    source.chmod(0o644)
    target = tmp_path / "plane2.log"
    target.write_bytes(b"")
    target.chmod(0o600)
    tracer.move_out(str(source), str(target))
    assert target.stat().st_mode & 0o777 == 0o600
    assert target.read_bytes() == b"START pid=1\n"


def test_a_new_destination_takes_the_callers_umask(tmp_path):
    source = tmp_path / "trace.log"
    source.write_bytes(b"END pid=1\n")
    source.chmod(0o644)
    inode = source.stat().st_ino
    target = tmp_path / "plane2.log"
    old = os.umask(0o077)
    try:
        tracer.move_out(str(source), str(target))
    finally:
        os.umask(old)
    assert target.stat().st_mode & 0o777 == 0o600
    assert target.stat().st_ino == inode, "a new path is still a rename"


def test_a_symlinked_destination_gets_the_capture_through_the_link(tmp_path):
    source = tmp_path / "trace.log"
    source.write_bytes(b"START pid=2\n")
    real = tmp_path / "out" / "capture.log"
    real.parent.mkdir()
    real.write_bytes(b"stale\n")
    link = tmp_path / "raw.log"
    link.symlink_to(real)
    tracer.move_out(str(source), str(link))
    assert link.is_symlink()
    assert real.read_bytes() == b"START pid=2\n"


def test_a_symlinked_source_is_refused_and_its_target_untouched(tmp_path):
    """The scratch is sandbox-writable: a link there must not steer a host `chmod` or publish another file."""
    unrelated = tmp_path / "host-secret"
    unrelated.write_bytes(b"not a trace\n")
    unrelated.chmod(0o600)
    source = tmp_path / "trace.log"
    source.symlink_to(unrelated)
    target = tmp_path / "plane2.log"
    target.write_bytes(b"")
    target.chmod(0o644)
    assert tracer.move_out(str(source), str(target)) is False
    assert unrelated.stat().st_mode & 0o777 == 0o600
    assert target.read_bytes() == b""


def test_the_destination_keeps_its_group(tmp_path, monkeypatch):
    """A setgid directory's group, faked on the stat so no root is needed; the `fchown` is what is checked."""
    source = tmp_path / "trace.log"
    source.write_bytes(b"START pid=3\n")
    target = tmp_path / "plane2.log"
    target.write_bytes(b"")
    real_stat, chowned = os.stat, []

    def stat_with_another_group(path, *args, **kwargs):
        result = real_stat(path, *args, **kwargs)
        if str(path) == str(target):
            fields = list(result)
            fields[5] = result.st_gid + 4321
            return os.stat_result(fields)
        return result

    monkeypatch.setattr(tracer.os, "stat", stat_with_another_group)
    monkeypatch.setattr(tracer.os, "fchown", lambda fd, uid, gid: chowned.append((uid, gid)))
    tracer.move_out(str(source), str(target))
    assert chowned == [(-1, real_stat(target).st_gid + 4321)]
    assert target.read_bytes() == b"START pid=3\n"


def test_the_destination_keeps_its_extended_attributes(tmp_path):
    """A named ACL is an xattr (`system.posix_acl_access`); `user.*` stands in where ACLs are off."""
    import pytest

    source = tmp_path / "trace.log"
    source.write_bytes(b"START pid=4\n")
    target = tmp_path / "plane2.log"
    target.write_bytes(b"")
    try:
        os.setxattr(target, "user.bga.reader", b"team")
    except OSError:
        pytest.skip("no user xattrs on this filesystem")
    tracer.move_out(str(source), str(target))
    assert os.getxattr(target, "user.bga.reader") == b"team"
    assert target.read_bytes() == b"START pid=4\n"


def test_a_destination_owned_by_someone_else_is_written_in_place(tmp_path, monkeypatch):
    source = tmp_path / "trace.log"
    source.write_bytes(b"END pid=5\n")
    target = tmp_path / "plane2.log"
    target.write_bytes(b"")
    monkeypatch.setattr(tracer.os, "geteuid", lambda: os.stat(target).st_uid + 1)
    inode = target.stat().st_ino
    tracer.move_out(str(source), str(target))
    assert target.stat().st_ino == inode, "the owner's inode was replaced"
    assert target.read_bytes() == b"END pid=5\n"


def test_a_source_that_is_not_a_regular_file_is_refused(tmp_path):
    source = tmp_path / "trace.log"
    source.mkdir()
    target = tmp_path / "plane2.log"
    target.write_bytes(b"")
    assert tracer.move_out(str(source), str(target)) is False
    assert target.is_file() and source.is_dir()
