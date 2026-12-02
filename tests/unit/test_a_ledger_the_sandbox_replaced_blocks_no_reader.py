"""UX-1528 review: the trace dir is a rw bind, so a sandbox can replace the ledger (or a shim file) with a FIFO,
a symlink or a directory. No reader or writer blocks on it or follows it: the holder tail answers None (the
unread path), the shim-file scan and the stream read nothing, both appenders refuse the row, and a
controller's stop returns. A FIFO nobody holds (an open that would block), one the test holds open both ways
(a read that would reach a pipe), a symlink to a ledger with an open holder, and a directory.
"""

import os
import threading
import time

import pytest

from tools.jobserver import pool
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
        real.write_bytes(pool._ledger_frame(ROW))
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
    assert _bounded(lambda: pool._HolderTail(str(replaced)).refresh(), replaced) is None


def test_the_shim_file_scan_reads_nothing(replaced):
    assert _bounded(lambda: pool._complete_rows(str(replaced), 0), replaced) == ([], 0)


def test_the_stream_reads_nothing(replaced):
    assert _bounded(lambda: list(iter_jsonl_rows(str(replaced))), replaced) == []


def test_the_pool_appender_refuses_the_row(replaced):
    assert _bounded(lambda: pool._append_row(str(replaced), ROW), replaced) is False


def test_the_shim_appender_refuses_the_row(replaced):
    assert _bounded(lambda: bwrap_shim._append_framed(str(replaced), ROW), replaced) is False


def test_a_controllers_stop_returns(tmp_path, replaced):
    _fifo, vault, _ = pool.open_jobserver(4, str(tmp_path))
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem"), "broker_owns_audit": False}
    controller = pool.PoolController(vault, 4, None, str(tmp_path / "first.jsonl"), paths)
    controller.ledger_path = str(replaced)  # swapped after the capture created it
    controller._holders = pool._HolderTail(str(replaced))
    started = time.monotonic()
    assert _bounded(lambda: controller.stop() or "returned", replaced) == "returned"
    assert time.monotonic() - started < 3, "stop waited on the replaced ledger"


def test_a_refresh_reads_at_most_its_cap_and_answers_unread_until_caught_up(tmp_path, monkeypatch):
    ledger = tmp_path / "ledger.jsonl"
    frames = [pool._ledger_frame(dict(ROW, pid=pid)) for pid in range(1, 5)]
    ledger.write_bytes(b"".join(frames))
    monkeypatch.setattr(pool, "_TAIL_MAX", 2 * len(frames[0]))
    tail = pool._HolderTail(str(ledger))
    assert [tail.refresh(), tail.offset] == [None, 2 * len(frames[0])], "the first refresh read past its cap"
    assert sorted(key[0] for key in tail.refresh()) == [1, 2, 3, 4]
