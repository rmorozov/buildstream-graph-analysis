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


def _capture(path):
    return {
        "jobserver": 4,
        "jobserver_seed": 4,
        "jobserver_auth": "fd",
        "jobserver_pool_mode": "dynamic",
        "capacity": 4,
        "jobserver_ledger_path": path,
        "jobserver_status_path": None,
        "plan_path": None,
        "broker_status_path": None,
        "element_kinds_present": True,
        "jobserver_decisions_path": None,
        "jobserver_wrappers": [],
    }


UNKNOWN = {
    "jobserver_tokens_by_element": None,
    "jobserver_tokens_unmapped": None,
    "jobserver_admission_wait_by_element": None,
    "jobserver_rows_rejected": None,
}


def _eio(*_args):
    raise OSError(errno.EIO, "input/output error")


@pytest.mark.parametrize("fault", ["open", "read"])
def test_every_reduction_of_an_unreadable_ledger_is_unknown_not_zero(tmp_path, monkeypatch, fault):
    path = _ledger(tmp_path)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write('{"event":"admission_wait","element":"e.bst","pid":1,"wait_us":100,"t":1.0}\n')
    monkeypatch.setattr(*((ledger, "regular_file") if fault == "open" else (os, "pread")), _eio)
    block = ledger.report_block(_capture(path))
    assert {key: block[key] for key in UNKNOWN} == UNKNOWN, block
    assert block["jobserver_shares"]["unreadable"] == "reductions" and block["jobserver_shares"]["ticks"] is None
    assert block["jobserver_waits"]["unreadable"] == "waits" and block["jobserver_waits"]["unmeasured"] is None
    assert block["jobserver_holds"]["unreadable"] == "durations" and block["jobserver_holds"]["by_tool"] == {}


def test_a_readable_ledger_reports_every_reduction(tmp_path):
    block = ledger.report_block(_capture(_ledger(tmp_path)))
    assert block["jobserver_tokens_by_element"]["e.bst"]["tokens_held_max"] == 1, block
    assert "unreadable" not in block["jobserver_shares"] and block["jobserver_rows_rejected"] is not None, block
    assert "unreadable" not in block["jobserver_waits"] and "unreadable" not in block["jobserver_holds"], block


def test_a_pass_over_a_closed_snapshot_is_a_failure_never_another_file(tmp_path):
    path, other = tmp_path / "long.jsonl", tmp_path / "other.jsonl"
    path.write_text("".join(json.dumps(_row("acquire", n % 100, 1.0)) + "\n" for n in range(3000)))  # > one chunk
    other.write_text("".join(json.dumps(_row("release", 100 + n, 1.0)) + "\n" for n in range(2000)))
    rows = LedgerRows(path)
    live = iter(rows)
    next(live)
    rows.close()
    reused = os.open(other, os.O_RDONLY)  # the closed fd's number, free for another file
    try:
        rest, later = list(live), list(rows)
    finally:
        os.close(reused)
    assert all(row["pid"] < 100 for row in rest) and later == [], (rest, later)
    assert rows.failures == 2, rows.failures


def _ticks(path, pool, n):
    with open(path, "w", encoding="utf-8") as handle:
        handle.writelines(
            json.dumps({"action": "hold", "busy_cores": 1.0, "pool": pool, "t_us": 1000 + i}) + "\n" for i in range(n)
        )


def test_a_file_rewritten_inside_the_first_pass_publishes_no_reduction(tmp_path, monkeypatch):
    """Rewritten in place, past its size, between pass 1's first and second chunk: `ledger_reductions` ran whole on
    mixed bytes and saw no failure; a later pass's CRC differs, so the report withholds every reduction."""
    path = str(tmp_path / "ledger.jsonl")
    _ticks(path, 3, 2000)  # past one 64 KiB chunk
    real, calls = os.pread, []

    def rewrite(fd, size, at):
        calls.append(at)
        if len(calls) == 2:
            _ticks(path, 5, 4000)
        return real(fd, size, at)

    monkeypatch.setattr(os, "pread", rewrite)
    block = ledger.report_block(_capture(path))
    assert block["jobserver_shares"]["unreadable"] and block["jobserver_shares"]["ticks"] is None, block
    assert block["jobserver_pool_series"] == [] and block["jobserver_rows_rejected"] is None, block
    assert {key: block[key] for key in UNKNOWN} == UNKNOWN, block
    assert block["jobserver_holds"]["unreadable"] and block["jobserver_waits"]["unreadable"], block
