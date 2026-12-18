"""UX-1555: the hold report reads the ledger twice; an append or a rotation between the passes reads the
snapshot the first pass fixed - the open file, bounded to its first size - so `peak_holders` is that file's 1."""

import json
import os
import time

import pytest

from tools.jobserver.ledger import LedgerRows, summarize_jobserver_holds


def _row(event, pid, t):
    return {"event": event, "tool": "ninja", "pid": pid, "tokens": 1, "t": t, "inv": "", "element": "e.bst"}


GROW3 = [_row("acquire", 1, 1.0), _row("release", 1, 2.0), _row("acquire", 2, 3.0), _row("release", 2, 4.0)]


def _write(path, rows, mode="w"):
    with open(path, mode, encoding="utf-8") as handle:
        handle.writelines(json.dumps(row) + "\n" for row in rows)


def _append(path):
    _write(path, [_row("acquire", 1, 0.5)], "a")


def _rotate(path):
    os.rename(path, f"{path}.1")
    _write(path, [GROW3[0], *GROW3[2:]])  # pid 1 never released: alone, this file also reads 1


class _ChangedAfterThePass(LedgerRows):
    """The real reader, the file changed by `change` once its first pass has been read to the end."""

    def __init__(self, path, change):
        super().__init__(path)
        self.change, self.passes = change, 0

    def __iter__(self):
        yield from super().__iter__()
        self.passes += 1
        if self.passes == 1:
            self.change(self.path)


@pytest.mark.parametrize("change", [_append, _rotate], ids=["append", "rotate"])
def test_a_change_between_the_passes_reads_the_first_snapshot(tmp_path, change):
    path = str(tmp_path / "ledger.jsonl")
    _write(path, GROW3)
    rows = _ChangedAfterThePass(path, change)
    with rows:
        holds = summarize_jobserver_holds(rows)
    assert rows.passes == 2, rows.passes
    ninja = holds["by_tool"]["ninja"]
    assert (ninja["peak_holders"], ninja["holds"], ninja["open"]) == (1, 2, 0), ninja
    for alone in (path, f"{path}.1"):
        if os.path.exists(alone):  # each file read by itself, untouched, reads 1
            with LedgerRows(alone) as single:
                assert summarize_jobserver_holds(single)["by_tool"]["ninja"]["peak_holders"] == 1


def _truncate(path):
    os.truncate(path, 0)


def _rewrite(path):
    """Truncated, then two overlapping holds written as long as the first file: the size alone cannot tell."""
    _truncate(path)
    _write(path, [_row("acquire", 7, 1.0), _row("acquire", 8, 1.5), _row("release", 7, 2.0), _row("release", 8, 4.0)])


@pytest.mark.parametrize("change", [_truncate, _rewrite], ids=["truncate", "truncate-rewrite"])
def test_a_file_cut_under_the_snapshot_reads_unreadable_never_a_peak(tmp_path, change):
    path = str(tmp_path / "ledger.jsonl")
    _write(path, GROW3)
    with _ChangedAfterThePass(path, change) as rows:
        holds = summarize_jobserver_holds(rows)
    assert holds.get("unreadable") == "peaks" and holds["by_tool"] == {}, holds


def test_a_file_cut_inside_the_first_pass_reads_unreadable(tmp_path, monkeypatch):
    """Cut after the first pass's first chunk: both passes read the same short bytes, so only the early end tells."""
    path = str(tmp_path / "ledger.jsonl")
    _write(path, GROW3 * 600)  # past one 64 KiB chunk
    real, reads = os.pread, []

    def cut(fd, size, at):
        reads.append(at)
        if len(reads) == 2:
            os.truncate(path, at)
        return real(fd, size, at)

    monkeypatch.setattr(os, "pread", cut)
    with LedgerRows(path) as rows:
        holds = summarize_jobserver_holds(rows)
    assert holds.get("unreadable") == "durations" and holds["by_tool"] == {}, holds


def _seconds(path):
    best = float("inf")
    for _ in range(3):
        start = time.perf_counter()
        with LedgerRows(path) as rows:
            assert list(rows) == []
        best = min(best, time.perf_counter() - start)
    return best


def test_a_newline_free_run_reads_in_linear_time(tmp_path):
    """One 4 and one 16 MiB line: a quadratic join reads the second ~16x slower (3.6 s), a linear one ~4x."""
    small, large = tmp_path / "small", tmp_path / "large"
    small.write_bytes(b"\0" * (4 << 20) + b"\n")
    large.write_bytes(b"\0" * (16 << 20) + b"\n")
    took = _seconds(str(small)), _seconds(str(large))
    assert took[1] < max(8 * took[0], 0.5), took
