"""UX-1545: a shim file truncated and regrown past the reader's old offset is read from its start. The regrow
probe: 200 rows, one scan, truncate, 400 different rows, one scan - all 400 read, by `_complete_rows` and by
its pool reader, the broker's decisions. UX-1645: whatever the regrown size - shorter, the same, or longer.
"""

import json
import os

import pytest

from tools.jobserver import _io
from tools.jobserver import broker as broker_mod

WIDTH = 5


def _write(path, generation: str, n: int, mode: str = "w") -> None:
    rows = [json.dumps({"element": f"{generation}{i}.bst", "pid": 1000 + i, "t": float(i)}) for i in range(n)]
    with open(path, mode, encoding="utf-8") as handle:
        handle.write("".join(f"\n{row}\n" for row in rows))


def _regrown(path, scan) -> tuple[int, int]:
    """Rows read by the scan after 200, then by the scan after a truncate and 400 new ones."""
    _write(path, "a", 200)
    before = scan()
    offset = path.stat().st_size
    _write(path, "b", 400)  # opened `w`: truncated, then regrown
    assert path.stat().st_size > offset
    return before, scan()


def test_complete_rows_reads_every_regrown_row(tmp_path):
    path, cursor = tmp_path / "decisions.jsonl", _io._START

    def scan() -> int:
        nonlocal cursor
        rows, cursor = _io._complete_rows(str(path), cursor)
        assert None not in rows
        return len(rows)

    assert _regrown(path, scan) == (200, 400)
    assert cursor.offset == path.stat().st_size


def test_a_replaced_file_is_read_from_its_start(tmp_path):
    path, other = tmp_path / "decisions.jsonl", tmp_path / "next.jsonl"
    _write(path, "a", 3)
    rows, cursor = _io._complete_rows(str(path), _io._START)
    _write(other, "b", 1)
    with open(other, "a", encoding="utf-8") as handle:
        handle.write(path.read_text(encoding="utf-8").split("\n", 2)[2])  # a1, a2: the bytes at the offset match
    _write(other, "c", 1, "a")
    other.rename(path)  # a new inode: only its identity tells it apart
    later, _cursor = _io._complete_rows(str(path), cursor)
    assert [row["element"] for row in later] == ["b0.bst", "c0.bst"]  # a1, a2 applied already


@pytest.fixture()
def vault(tmp_path):
    _fifo, fd, _ = _io.open_jobserver(WIDTH, str(tmp_path))
    return fd


def test_the_broker_reads_every_regrown_decision(tmp_path, vault):
    path = tmp_path / "decisions.jsonl"
    broker = broker_mod.Broker(vault, {}, {}, str(tmp_path / "ledger.jsonl"), {"decisions": str(path)})

    def scan() -> int:
        read = broker._decisions_read
        assert broker._scan_decisions()
        return broker._decisions_read - read

    assert _regrown(path, scan) == (200, 400)


@pytest.mark.parametrize("after", [2, 4, 9], ids=["shorter", "same-size", "longer"])
def test_every_row_written_after_a_truncate_is_read_once(tmp_path, after):
    path = tmp_path / "decisions.jsonl"
    _write(path, "a", 4)
    _rows, cursor = _io._complete_rows(str(path), _io._START)
    _write(path, "b", after)
    rows, _cursor = _io._complete_rows(str(path), cursor)
    assert [row["element"] for row in rows] == [f"b{i}.bst" for i in range(after)]


def test_rows_read_before_a_restart_are_never_applied_again(tmp_path):
    """The verifier's two shapes: a copy of the rows read plus one new, renamed over the file; and a truncate
    that keeps the first two rows, then three new ones."""
    copied, cut = tmp_path / "copied.jsonl", tmp_path / "cut.jsonl"
    cursors = []
    for path in (copied, cut):
        _write(path, "a", 3)
        cursors.append(_io._complete_rows(str(path), _io._START)[1])
    _write(tmp_path / "next.jsonl", "a", 3)
    _write(tmp_path / "next.jsonl", "c", 1, "a")
    (tmp_path / "next.jsonl").rename(copied)
    _write(tmp_path / "two.jsonl", "a", 2)
    os.truncate(cut, (tmp_path / "two.jsonl").stat().st_size)  # the first two rows kept
    _write(cut, "z", 3, "a")
    later = [_io._complete_rows(str(path), cursor)[0] for path, cursor in zip((copied, cut), cursors)]
    assert [[row["element"] for row in rows] for rows in later] == [["c0.bst"], ["z0.bst", "z1.bst", "z2.bst"]]


def test_identical_lines_each_count_once_and_a_restart_counts_only_the_new_copy(tmp_path):
    """Two shims' rows for one element torn before their `pid` leave byte-identical malformed lines."""
    path, other = tmp_path / "decisions.jsonl", tmp_path / "next.jsonl"
    torn = b'\n{"element": "a.bst", "'
    path.write_bytes(torn * 2 + b"\n")
    rows, cursor = _io._complete_rows(str(path), _io._START)
    assert rows == [None, None]
    other.write_bytes(torn * 3 + b"\n")
    other.rename(path)  # a copy of the lines read plus a third torn one
    later, _cursor = _io._complete_rows(str(path), cursor)
    assert later == [None]


def test_every_earlier_file_is_remembered_across_restarts(tmp_path):
    path, other, cursor, read = tmp_path / "decisions.jsonl", tmp_path / "next.jsonl", _io._START, []
    for generation in "abc":  # each file a copy of the last plus one generation, renamed over it
        _write(other, generation, 2, "a")
        other.write_bytes((path.read_bytes() if path.exists() else b"") + other.read_bytes())
        other.rename(path)
        rows, cursor = _io._complete_rows(str(path), cursor)
        read.append([row["element"] for row in rows])
    assert read == [["a0.bst", "a1.bst"], ["b0.bst", "b1.bst"], ["c0.bst", "c1.bst"]]
