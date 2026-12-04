"""UX-1646: `_HolderTail.refresh` looks at the file it opened once: the identity `_same_file` checks is the one it
records and the size it reads to. Counted on the opened fd: `regular_file`'s look at open, then the tail's own.
"""

import os

from tools.jobserver import _io, audit


def test_a_refresh_looks_at_the_file_it_opened_once(tmp_path, monkeypatch):
    path = tmp_path / "ledger.jsonl"
    assert _io._append_row(str(path), {"event": "release", "tool": "cc", "pid": 7, "tokens": 1, "t": 1.0})
    tail = audit._HolderTail(str(path))
    assert tail.refresh() == {}
    assert _io._append_row(str(path), {"event": "acquire", "tool": "cc", "pid": 8, "tokens": 2, "t": 2.0})
    fstat, looks = os.fstat, []

    def counted(fd):
        looks.append(fd)
        return fstat(fd)

    monkeypatch.setattr(os, "fstat", counted)
    assert tail.refresh() == {(8, "", ""): ("cc", 2, "")}
    monkeypatch.undo()
    assert len(looks) == 2, f"{len(looks)} looks at the opened file: the identity checked is not the one recorded"
