"""UX-1646: `_HolderTail.refresh` looks at the file it opened once, and records the identity it checked. A row
cut away right after that look is then seen as a cut by the next refresh, never recorded as the size the tail
had already read.
"""

import os

from tools.jobserver import _io, audit


def test_a_row_cut_away_after_the_tails_look_is_a_restart_next_refresh(tmp_path, monkeypatch):
    path = tmp_path / "ledger.jsonl"
    assert _io._append_row(str(path), {"event": "release", "tool": "cc", "pid": 7, "tokens": 1, "t": 1.0})
    tail = audit._HolderTail(str(path))
    assert tail.refresh() == {}
    read = path.stat().st_size
    assert _io._append_row(str(path), {"event": "acquire", "tool": "cc", "pid": 8, "tokens": 2, "t": 2.0})
    fstat, sizes = os.fstat, []

    def cut_after_the_tails_look(fd):
        stat = fstat(fd)
        sizes.append(stat.st_size)
        if len(sizes) == 2:  # the first is `regular_file`'s, at open; the second the tail's own look
            os.truncate(path, read)
        return stat

    monkeypatch.setattr(os, "fstat", cut_after_the_tails_look)
    tail.refresh()
    monkeypatch.undo()
    assert sizes[0] == sizes[1] > read  # both looks saw the acquire
    assert tail.refresh() == {} and tail.restarts == 1, f"the cut acquire left no trace: fstat sizes {sizes}"
