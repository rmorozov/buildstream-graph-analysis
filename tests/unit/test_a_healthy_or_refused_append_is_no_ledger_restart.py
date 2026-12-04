"""UX-1642 review 4: only a shorter file, another inode or changed bytes restart the holder tail. A healthy
append-only ledger (its `mtime` moves before its size) and an append the disk refused (`mtime` moves, size not) are
no restart, so the audit keeps refunding, and refunds a dead holder exactly once.
"""

import multiprocessing
import os
import subprocess
import time

from tools.jobserver import _io, audit
from tools.jobserver import controller as controller_mod

WIDTH = 8
POOL = WIDTH - 1


def _writer(path: str, stop_at: float) -> None:
    n = 0
    while time.time() < stop_at:
        _io._append_row(path, {"event": "tick", "n": n, "pad": "x" * 200, "t": time.time()})
        n += 1


def test_a_healthy_append_only_ledger_never_restarts_the_tail(tmp_path):
    """The breaker's `append_race.py`: one writer appending framed rows, the tail refreshing as fast as it can."""
    path = tmp_path / "ledger.jsonl"
    path.write_bytes(b"")
    tail = audit._HolderTail(str(path))
    stop_at = time.time() + 1.0
    writer = multiprocessing.get_context("fork").Process(target=_writer, args=(str(path), stop_at))
    writer.start()
    refreshes = 0
    while time.time() < stop_at:
        tail.refresh()
        refreshes += 1
    writer.join(10)
    tail.refresh()
    assert (tail.restarts, tail.offset) == (0, path.stat().st_size), f"{refreshes} refreshes"


def test_an_mtime_moved_without_a_byte_is_no_restart(tmp_path):
    path = tmp_path / "ledger.jsonl"
    assert _io._append_row(str(path), {"event": "tick", "t": 1.0})
    tail = audit._HolderTail(str(path))
    tail.refresh()
    time.sleep(0.01)
    os.utime(path)  # what a refused append, or one whose size has not landed yet, leaves
    tail.refresh()
    assert tail.restarts == 0


def test_a_refused_append_neither_restarts_nor_refunds_twice(tmp_path, monkeypatch):
    """The breaker's `enospc_double_refund.py`: the dead holder's `leaked` row and every later row refused."""
    _fifo, vault, _ = _io.open_jobserver(WIDTH, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem"), "broker_owns_audit": False}
    controller = controller_mod.PoolController(vault, WIDTH, None, str(ledger), paths)
    holder = subprocess.Popen(["true"])
    holder.wait()
    assert len(_io._read_tokens(vault, 2)) == 2
    assert _io._append_row(str(ledger), {"event": "acquire", "tool": "make", "pid": holder.pid, "tokens": 2, "t": 1.0})
    monkeypatch.setattr(controller_mod, "_append_row", lambda *_args, **_kwargs: False)  # the disk is full
    assert [row["tokens"] for row in controller.audit_leaks()] == [2]
    for _ in range(2):
        time.sleep(0.01)
        os.utime(ledger)  # a refused append moves `mtime`, not size
        assert controller.audit_leaks() == []
    assert (_io._readable_tokens(vault), controller._holders.restarts) == (POOL, 0)
