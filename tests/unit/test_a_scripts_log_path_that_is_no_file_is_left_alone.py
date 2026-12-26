"""UX-3022: a script's `--wrapped-log` at a path that is no regular file is refused before anything starts, and stays."""

import os
import pathlib
import socket
import stat
import subprocess
import sys

import pytest

from tests.capture_cells import REPO, Cell
from tools import bst_run_wrapped

SCRIPT = '#!/bin/sh\n: > "$CELL_MARK.ran"\nbst build core.bst\n'


def _socket(path):
    where = os.getcwd()
    os.chdir(path.parent)  # a socket's name is at most 108 bytes
    try:
        with socket.socket(socket.AF_UNIX) as sock:
            sock.bind(path.name)
    finally:
        os.chdir(where)


MAKES = {"a FIFO": os.mkfifo, "a directory": os.mkdir, "a socket": _socket}


def _stands(tmp_path, what: str, linked: bool) -> pathlib.Path:
    """The path to name: `what` itself, or a link to it. A device is only ever linked to: a test as root could take one."""
    real = pathlib.Path(os.devnull) if what == "a device" else tmp_path / "it"
    if what != "a device":
        MAKES[what](real)
    if not linked:
        return real
    (tmp_path / "link").symlink_to(real)
    return tmp_path / "link"


KINDS = [(what, linked) for what in MAKES for linked in (False, True)] + [("a device", True)]


@pytest.mark.parametrize("what, linked", KINDS)
def test_a_capture_refuses_it_and_changes_nothing(tmp_path, what, linked):
    path = _stands(tmp_path, what, linked)
    earlier = tmp_path / "invocations"
    earlier.write_text("old\n")
    before = os.lstat(path), os.stat(path)
    with Cell(tmp_path, wrapper=SCRIPT, extra=("--invocation-log", str(earlier)), CELL_SECONDS="0.1") as cell:
        cell.argv[cell.argv.index("--wrapped-log") + 1] = str(path)
        cell.out.write_text("old\n")
        cell.start()
        assert cell.wait() == bst_run_wrapped.NO_BST_BUILD_EXIT, cell.said()
        assert f"{path} is {what}" in cell.said() and "Traceback" not in cell.said()
        assert not pathlib.Path(f"{cell.mark}.ran").exists(), "no command was started"
        assert earlier.read_text() == cell.out.read_text() == "old\n" and cell.left() == {}
    after = os.lstat(path), os.stat(path)
    assert [(row.st_ino, row.st_mode) for row in after] == [(row.st_ino, row.st_mode) for row in before]


@pytest.mark.parametrize("what, linked", KINDS)
def test_so_does_the_wrapper_alone(tmp_path, what, linked):
    path = _stands(tmp_path, what, linked)
    argv = [
        sys.executable,
        "-m",
        "tools.bst_run_wrapped",
        str(tmp_path),
        str(path),
        "--",
        "touch",
        str(tmp_path / "ran"),
    ]
    done = subprocess.run(argv, cwd=REPO, capture_output=True, text=True, timeout=60)
    assert done.returncode == bst_run_wrapped.NO_BST_BUILD_EXIT and f"{path} is {what}" in done.stderr, done.stderr
    assert os.path.exists(path) and not stat.S_ISREG(os.stat(path).st_mode) and not (tmp_path / "ran").exists()


@pytest.mark.parametrize("leads", ["a file", "nowhere"])
def test_a_link_to_a_file_or_to_none_is_replaced(tmp_path, leads):
    """As before: an earlier build's log is never read as this one's."""
    if leads == "a file":
        (tmp_path / "other").write_text("old\n")
    with Cell(tmp_path, wrapper=SCRIPT, CELL_SECONDS="0.1") as cell:
        cell.log.symlink_to(tmp_path / "other")
        cell.start()
        assert cell.wait() == 0 and "Pipeline Summary" in cell.log.read_text(), cell.said()
        assert leads == "nowhere" or (tmp_path / "other").read_text() == "old\n"


def test_a_link_to_the_callers_own_output_stays_a_link(tmp_path):
    """UX-3800: as `/dev/stdout` is where the output goes to a file; root took the machine's away."""
    with Cell(tmp_path, wrapper=SCRIPT, CELL_SECONDS="0.1") as cell, (tmp_path / "ci.log").open("a") as ours:
        cell.log.symlink_to(tmp_path / "ci.log")
        cell.start(stdout=ours)
        assert cell.wait() == 0, cell.said()
        assert cell.log.is_symlink() and "Pipeline Summary" in (tmp_path / "ci.log").read_text()


def test_one_that_came_after_the_check_is_not_removed(tmp_path, monkeypatch):
    write = bst_run_wrapped.write_bst_shim
    log = tmp_path / "log"

    def late(*args, **more):
        os.mkfifo(log)
        return write(*args, **more)

    monkeypatch.setattr(bst_run_wrapped, "write_bst_shim", late)
    with pytest.raises(bst_run_wrapped.LogIsNoFile):
        bst_run_wrapped.run_wrapper_command(str(tmp_path), ["touch", str(tmp_path / "ran")], str(log))
    assert stat.S_ISFIFO(os.stat(log).st_mode) and not (tmp_path / "ran").exists()
