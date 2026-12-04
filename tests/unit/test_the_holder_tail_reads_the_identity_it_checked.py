"""UX-1646: a ledger rewritten in place between `_HolderTail`'s identity check and its read is still caught: after
the read the tail re-reads the bytes it last read, before its old offset, and starts over if they changed. The
Codex review's schedule: an acquire/release pair read, pid 400's acquire appended, the contents replaced by
acquires for pids 200, 300 and 400 just after `_same_file` succeeds.
"""

import json

from tools.jobserver import _io, audit


def _row(event: str, pid: int) -> dict:
    return {"event": event, "tool": "cc", "pid": pid, "tokens": 1, "t": 1.0}


def test_contents_replaced_between_the_check_and_the_read_are_read_whole(tmp_path, monkeypatch):
    path = tmp_path / "ledger.jsonl"
    for row in (_row("acquire", 100), _row("release", 100)):
        assert _io._append_row(str(path), row)
    tail = audit._HolderTail(str(path))
    assert tail.refresh() == {}
    assert _io._append_row(str(path), _row("acquire", 400))
    checked, replaced = audit._HolderTail._same_file, []

    def replace_after_the_check(self, handle, stat):
        same = checked(self, handle, stat)
        if not replaced:
            rows = b"".join(_io._ledger_frame(_row("acquire", pid)) for pid in (200, 300, 400))
            with open(path, "r+b") as rewrite:  # the same inode, its contents replaced
                rewrite.truncate(0)
                rewrite.write(rows)
            replaced.append(same)
        return same

    monkeypatch.setattr(audit._HolderTail, "_same_file", replace_after_the_check)
    holders = {(pid, "", ""): ("cc", 1, "") for pid in (200, 300, 400)}
    assert tail.refresh() == holders and tail.restarts == 1, json.dumps([list(key) for key in tail.outstanding])
    monkeypatch.undo()
    assert replaced == [True]  # the replace landed after a check that passed
    assert tail.forgotten == {}  # no holder was open in what it had read; the rows it read past the check are not
    assert tail.refresh() == holders == audit._HolderTail(str(path)).refresh()
