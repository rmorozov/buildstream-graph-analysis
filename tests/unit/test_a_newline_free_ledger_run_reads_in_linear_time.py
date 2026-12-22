"""UX-1541: a `_HolderTail` refresh over a newline-free run of the ledger is linear in its size, the run past
`_LINE_MAX` is one malformed line, and the next framed row still reads.
"""

import json

import linear

from tools.jobserver import audit
from tools.jobserver._io import _ledger_frame

MiB = 1 << 20
ROW = {"event": "acquire", "tool": "cc", "pid": 7, "tokens": 2, "t": 1.0, "inv": "i", "element": "e.bst"}


def _run_of(tmp_path, size: int) -> tuple:
    """A timer of one refresh over `size` newline-free bytes, what each read, and a check of the framed row after it."""
    path = tmp_path / f"run-{size}.jsonl"
    path.write_bytes(b"x" * size)
    seen, tails = [], []

    def timed():
        tail = audit._HolderTail(str(path))
        held = []
        spent = linear.cpu(lambda: held.append(tail.refresh()))
        # past the cap: one line lost, never held
        seen.append((None if held[0] is None else dict(held[0]), tail.malformed, tail.offset == size))
        tails[:] = [tail]
        return spent

    def after():
        with open(path, "ab") as handle:
            handle.write(_ledger_frame(ROW))
        (tail,) = tails
        return tail.refresh(), tail.malformed, tail.offset == path.stat().st_size

    return timed, seen, after


def test_a_newline_free_run_reads_in_linear_time(tmp_path):
    (small, read_small, after_small), (large, read_large, after_large) = (
        _run_of(tmp_path, 16 * MiB),
        _run_of(tmp_path, 64 * MiB),
    )
    ratio, small_s, large_s = linear.ratio(small, large, bound=8)
    assert ratio < 8, json.dumps({"16MiB_s": small_s, "64MiB_s": large_s, "ratio": ratio})
    assert set(map(str, read_small)) == set(map(str, read_large)) == {str(({}, 1, True))}
    assert after_small() == after_large() == ({(7, "i", ""): ("cc", 2, "e.bst")}, 1, True)


def test_a_run_under_the_cap_is_held_and_reads_once_it_lands(tmp_path):
    path = tmp_path / "ledger.jsonl"
    framed = _ledger_frame(ROW)
    path.write_bytes(framed[:-1] + b" " * (MiB - len(framed)))  # one row, padded, its newline unwritten
    tail = audit._HolderTail(str(path))
    assert tail.refresh() == {(7, "i", ""): ("cc", 2, "e.bst")}  # landed through its `}`
    assert tail.malformed == 0 and tail.offset == path.stat().st_size
