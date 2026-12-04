"""UX-1545 Codex review: a copy of a shim file holding N identical lines, renamed over it, is re-read in time linear
in N - each copy takes the next untaken one, never rescanning the taken. 8,000 lines against 2,000 take under 8x
(linear is 4x, the rescan 16x), the fastest of three runs each, then every copy is read once and a new one is new.
"""

import json
import time

from tools.jobserver import _io

TORN = b'\n{"element": "a.bst", "'  # two shims' requests for one element torn before their `pid`


def _replay_s(tmp_path, n: int) -> float:
    best = float("inf")
    for attempt in range(3):
        path, copy = tmp_path / f"requests-{n}-{attempt}.jsonl", tmp_path / "copy.jsonl"
        path.write_bytes(TORN * n + b"\n")
        rows, cursor = _io._complete_rows(str(path), _io._START)
        assert rows == [None] * n
        copy.write_bytes(TORN * (n + 1) + b"\n")  # the copy, plus one more torn line
        copy.rename(path)
        start = time.perf_counter()
        later, _cursor = _io._complete_rows(str(path), cursor)
        best = min(best, time.perf_counter() - start)
        assert later == [None]  # the n copies applied before, the extra one new
    return best


def test_replaying_identical_lines_is_linear(tmp_path):
    small, large = _replay_s(tmp_path, 2_000), _replay_s(tmp_path, 8_000)
    assert large < 8 * small, json.dumps({"2000_s": small, "8000_s": large, "ratio": large / small})
