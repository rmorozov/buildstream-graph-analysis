"""UX-1528 review: the trace dir is a rw bind, so a sandbox can replace the ledger (or a shim file) with a FIFO,
a symlink or a directory. No reader or writer blocks on it or follows it: the holder tail answers None (the
unread path), the shim-file scan and the stream read nothing, both appenders refuse the row, and a
controller's stop returns. A FIFO nobody holds (an open that would block), one the test holds open both ways
(a read that would reach a pipe), a symlink to a ledger with an open holder, and a directory.
"""

import os
import subprocess
import threading
import time

import pytest
import token_fault

from tests import jobserver_harness
from tools.jobserver import _io, audit
from tools.jobserver import controller as controller_mod
from tools.jobserver._jsonl import iter_jsonl_rows
from tools.native_trace import bwrap_shim

ROW = {"event": "acquire", "tool": "ld", "pid": 7, "tokens": 2, "t": 1.0}
SHAPES = ("fifo", "fifo-held", "symlink", "dir")


@pytest.fixture(params=SHAPES)
def replaced(request, tmp_path):
    ledger, held = tmp_path / "ledger.jsonl", []
    if request.param.startswith("fifo"):
        os.mkfifo(ledger)
        if request.param == "fifo-held":
            held.append(os.open(ledger, os.O_RDWR | os.O_NONBLOCK))
    elif request.param == "symlink":
        real = tmp_path / "elsewhere.jsonl"
        real.write_bytes(_io._ledger_frame(ROW))
        ledger.symlink_to(real)
    else:
        ledger.mkdir()
    yield ledger
    for fd in held:
        os.close(fd)


def _bounded(call, path, seconds=3.0):
    """`call()` in a thread: its result, or "blocked" - the FIFO then opened both ways so the thread can finish."""
    out = []
    worker = threading.Thread(target=lambda: out.append(call()), daemon=True)
    worker.start()
    worker.join(seconds)
    if worker.is_alive():
        fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        worker.join(seconds)
        os.close(fd)
        return "blocked"
    return out[0]


def test_the_holder_tail_answers_unread(replaced):
    assert _bounded(lambda: audit._HolderTail(str(replaced)).refresh(), replaced) is None


def test_the_shim_file_scan_reads_nothing(replaced):
    assert _bounded(lambda: _io._complete_rows(str(replaced), _io._START), replaced) == ([], _io._START)


def test_the_stream_reads_nothing(replaced):
    assert _bounded(lambda: list(iter_jsonl_rows(str(replaced))), replaced) == []


def test_the_pool_appender_refuses_the_row(replaced):
    assert _bounded(lambda: _io._append_row(str(replaced), ROW), replaced) is False


def test_the_shim_appender_refuses_the_row(replaced):
    assert _bounded(lambda: bwrap_shim._append_framed(str(replaced), ROW), replaced) is False


def test_a_controllers_stop_returns(tmp_path, replaced):
    _fifo, vault, _ = _io.open_jobserver(4, str(tmp_path))
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem"), "broker_owns_audit": False}
    controller = controller_mod.PoolController(vault, 4, None, str(tmp_path / "first.jsonl"), paths)
    controller.ledger_path = str(replaced)  # swapped after the capture created it
    controller._holders = audit._HolderTail(str(replaced))
    started = time.monotonic()
    assert _bounded(lambda: controller.stop() or "returned", replaced) == "returned"
    assert time.monotonic() - started < 3, "stop waited on the replaced ledger"


def test_a_refresh_reads_at_most_its_cap_and_answers_unread_until_caught_up(tmp_path, monkeypatch):
    ledger = tmp_path / "ledger.jsonl"
    frames = [_io._ledger_frame(dict(ROW, pid=pid)) for pid in range(1, 5)]
    ledger.write_bytes(b"".join(frames))
    jobserver_harness.patch_actors(monkeypatch, "_TAIL_MAX", 2 * len(frames[0]))
    tail = audit._HolderTail(str(ledger))
    assert [tail.refresh(), tail.offset] == [None, 2 * len(frames[0])], "the first refresh read past its cap"
    assert sorted(key[0] for key in tail.refresh()) == [1, 2, 3, 4]


@pytest.fixture(scope="module")
def helper():
    built = token_fault.build_helper()
    if built is None:
        pytest.fail("this tree's token.c did not build")
    return built


@pytest.mark.parametrize("shape", ["vault", "fifo", "dir"])
def test_the_helper_writes_no_row_into_what_is_not_a_regular_file(tmp_path, helper, shape):
    """The third review's `mint.py`: the ledger a symlink to the vault FIFO, so `token.c`'s row went into the
    vault (272 of a pool of 4). A link is still followed, but to a regular file only: refused, the tokens go back
    and the vault holds the pool; a FIFO nobody reads and a directory refuse the same way, without blocking."""
    fifo, vault, _ = _io.open_jobserver(5, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    if shape == "vault":
        ledger.symlink_to(fifo)
    elif shape == "fifo":
        os.mkfifo(ledger)
    else:
        ledger.mkdir()
    env = {**os.environ, "MAKEFLAGS": f"-j5 --jobserver-auth=fifo:{fifo}", "BST_TRACE_JOBSERVER_LEDGER": str(ledger)}
    argv = [helper, "run", "--tool", "A", "--cap", "2", "--", "true"]
    run = subprocess.run(argv, env=env | {"BST_TRACE_ELEMENT": "e.bst"}, capture_output=True, text=True, timeout=10)
    assert run.returncode == 0 and _io._readable_tokens(vault) == 4, (run.stderr, _io._readable_tokens(vault))
