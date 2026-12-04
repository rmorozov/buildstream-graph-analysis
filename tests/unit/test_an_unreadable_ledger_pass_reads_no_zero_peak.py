"""UX-1641: a hold report whose ledger cannot be read on a later pass never reads a completed hold's peak as 0 -
the ledger is opened once for every pass, and a read that fails says `unreadable` with no group at all."""

import errno
import json
import os

import pytest

from tools.jobserver import _jsonl, ledger
from tools.jobserver.ledger import LedgerRows, ledger_reductions, summarize_jobserver_holds


def _row(event, pid, t):
    return {"event": event, "tool": "ninja", "pid": pid, "tokens": 1, "t": t, "inv": "", "element": "e.bst"}


def _ledger(tmp_path):
    path = tmp_path / "ledger.jsonl"
    rows = [_row("acquire", 1, 1.0), _row("release", 1, 2.0), _row("acquire", 2, 3.0), _row("release", 2, 4.0)]
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    return str(path)


def _holds(path):
    with LedgerRows(path) as rows:
        return summarize_jobserver_holds(rows)


def test_an_open_that_fails_after_the_first_reads_the_first(tmp_path, monkeypatch):
    path, opens = _ledger(tmp_path), []
    real = _jsonl.regular_file

    def once(name, flags):
        opens.append(name)
        if len(opens) > 1:
            raise OSError(errno.EACCES, "denied", name)
        return real(name, flags)

    monkeypatch.setattr(_jsonl, "regular_file", once)
    monkeypatch.setattr(ledger, "regular_file", once, raising=False)
    ninja = _holds(path)["by_tool"]["ninja"]
    assert (ninja["holds"], ninja["peak_holders"]) == (2, 1), ninja


def test_a_read_that_fails_on_the_second_pass_is_unreadable_not_zero(tmp_path, monkeypatch):
    path, starts = _ledger(tmp_path), []
    real = os.pread

    def flaky(fd, size, at):
        starts.extend([at] if at == 0 else [])
        if len(starts) > 1:
            raise OSError(errno.EIO, "input/output error")
        return real(fd, size, at)

    monkeypatch.setattr(os, "pread", flaky)
    holds = _holds(path)
    assert len(starts) == 2, starts  # the second pass started, and failed
    assert holds.get("unreadable") == "peaks" and holds["by_tool"] == holds["by_element"] == {}, holds


@pytest.mark.parametrize("earlier", [False, True], ids=["first", "after-another-reduction"])
def test_an_open_that_fails_first_is_unreadable_durations(tmp_path, monkeypatch, earlier):
    def denied(name, flags):
        raise OSError(errno.EIO, "input/output error", name)

    monkeypatch.setattr(ledger, "regular_file", denied)
    with LedgerRows(_ledger(tmp_path)) as rows:
        if earlier:  # `report_block` shares one snapshot: another reduction met the failed open first
            ledger_reductions(rows, 4)
        holds = summarize_jobserver_holds(rows)
    assert holds.get("unreadable") == "durations" and holds["unpaired"] is None, holds


def test_a_ledger_read_whole_or_absent_says_nothing_of_unreadable(tmp_path):
    holds, absent = _holds(_ledger(tmp_path)), _holds(str(tmp_path / "none.jsonl"))
    assert "unreadable" not in holds and holds["by_tool"]["ninja"]["peak_holders"] == 1, holds
    assert "unreadable" not in absent and absent["by_tool"] == {}, absent
