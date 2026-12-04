"""UX-1545: a shim file truncated and regrown past the reader's old offset is read from its start. The regrow
probe: 200 rows, one scan, truncate, 400 different rows, one scan - all 400 read, by `_complete_rows` and by
both of its pool readers (the broker's decisions, the admission broker's requests).
"""

import json

import pytest

from tools.jobserver import _io
from tools.jobserver import admission as admission_mod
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
    path = tmp_path / "decisions.jsonl"
    _write(path, "a", 3)
    rows, cursor = _io._complete_rows(str(path), _io._START)
    _write(tmp_path / "next.jsonl", "a", 3)
    _write(tmp_path / "next.jsonl", "c", 1, "a")
    (tmp_path / "next.jsonl").rename(path)  # a new inode, its bytes up to the offset the ones read
    later, _cursor = _io._complete_rows(str(path), cursor)
    assert [row["element"] for row in later] == ["a0.bst", "a1.bst", "a2.bst", "c0.bst"]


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


def test_the_admission_broker_reads_every_regrown_request(tmp_path, vault):
    path = tmp_path / "requests.jsonl"
    admission = admission_mod.AdmissionBroker(vault, {}, {}, str(path), str(tmp_path / "ledger.jsonl"))

    def scan() -> int:
        pending = len(admission._pending)
        admission._scan_requests()
        return len(admission._pending) - pending

    assert _regrown(path, scan) == (200, 400)
