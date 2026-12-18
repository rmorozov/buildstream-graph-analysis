"""UX-1541: a `_HolderTail` refresh over a newline-free run of the ledger is linear in its size, the run past
`_LINE_MAX` is one malformed line, and the next framed row still reads.
"""

import json
import time

from tools.jobserver import audit
from tools.jobserver._io import _ledger_frame

MiB = 1 << 20
ROW = {"event": "acquire", "tool": "cc", "pid": 7, "tokens": 2, "t": 1.0, "inv": "i", "element": "e.bst"}


def _refresh_s(tmp_path, size: int) -> tuple[float, list]:
    """The fastest of three refreshes over `size` newline-free bytes, and what each read, then the framed row after it."""
    path = tmp_path / f"run-{size}.jsonl"
    path.write_bytes(b"x" * size)
    best, seen = float("inf"), []
    for _ in range(3):
        tail = audit._HolderTail(str(path))
        start = time.perf_counter()
        held = tail.refresh()
        best = min(best, time.perf_counter() - start)
        seen.append(
            (None if held is None else dict(held), tail.malformed, tail.offset == size)
        )  # past the cap: one line lost, never held
    with open(path, "ab") as handle:
        handle.write(_ledger_frame(ROW))
    seen.append((tail.refresh(), tail.malformed, tail.offset == path.stat().st_size))
    return best, seen


def test_a_newline_free_run_reads_in_linear_time(tmp_path):
    (small, read_small), (large, read_large) = _refresh_s(tmp_path, 16 * MiB), _refresh_s(tmp_path, 64 * MiB)
    assert large < 8 * small, json.dumps({"16MiB_s": small, "64MiB_s": large, "ratio": large / small})
    assert read_small == read_large == [({}, 1, True)] * 3 + [({(7, "i", ""): ("cc", 2, "e.bst")}, 1, True)]


def test_a_run_under_the_cap_is_held_and_reads_once_it_lands(tmp_path):
    path = tmp_path / "ledger.jsonl"
    framed = _ledger_frame(ROW)
    path.write_bytes(framed[:-1] + b" " * (MiB - len(framed)))  # one row, padded, its newline unwritten
    tail = audit._HolderTail(str(path))
    assert tail.refresh() == {(7, "i", ""): ("cc", 2, "e.bst")}  # landed through its `}`
    assert tail.malformed == 0 and tail.offset == path.stat().st_size
