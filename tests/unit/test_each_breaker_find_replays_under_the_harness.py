"""UX-1640: the breaker finds since round 182 that `tests/jobserver_harness.py` could not reach - an interrupt in
teardown, a decisions file or ledger changed under its reader, the holds report beside the holder tail - each a
named schedule of the real actors. Every one is a still-open row, pinned at the harness's `Violation` naming it and
kept out of the walk by that row's signature (`Harness.kept_out`), which its pin releases; fixed, the pin is flipped
to assert the schedule passes.
"""

import contextlib
import re

import pytest

from tests import jobserver_harness
from tests.jobserver_harness import Harness, Violation
from tests.unit import test_the_pool_never_holds_more_than_its_ceiling as walk_tests

A, AB = ("a.bst",), ("a.bst", "b.bst")


def _harness(tmp_path, monkeypatch, row, elements=A, **kwargs):
    """A harness with `row`'s keep-out released: its pin judges what the walk excuses."""
    harness = Harness(tmp_path, monkeypatch, elements=elements, **{"ceiling": 4, "admission": False} | kwargs)
    harness.kept_out -= {row}
    return harness


@contextlib.contextmanager
def _open_defect(row, match):
    """The schedule inside raises the harness's `Violation` matching `match`: `row`'s defect, still open."""
    try:
        yield
    except Violation as exc:
        assert re.search(match, str(exc)), f"{row}'s schedule raised another Violation: {exc}"
    else:
        pytest.fail(f"{row} fixed? Its schedule passes: flip this pin to assert it does, and drop {row} from kept_out")


def _holder(harness, element=None, tokens=1):
    client = harness.spawn(element)
    harness.take(client, tokens)
    harness.acquire(client)
    harness.clock += 1.0  # a hold lasts: one that starts and ends at the same `t` is never open at once with another
    return client


def _two_holds_then_the_report_between_its_passes(harness):
    """Two holds one after the other (peak 1), then the report parked at its second pass's open."""
    for _ in range(2):
        harness.finish_client(_holder(harness))
    harness.start_report()
    harness.run_to("report", "open")
    harness.run_to("report", "open")
    assert len(harness.snapshots) == 1


def test_1558_a_sigint_inside_broker_stop_leaves_a_final_row_naming_itself(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch, "UX-1558")
    _holder(harness, tokens=2)

    def at_the_brokers_join(actor):
        return "interrupt" if actor.site == "join" and actor.inside("Broker.stop") else None

    harness.stop(fault=at_the_brokers_join)
    harness.close()
    assert [type(exc) for _name, exc in harness.raised] == [KeyboardInterrupt]


def test_1535_a_second_interrupt_inside_close_still_closes_every_fd(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch, "UX-1535", AB, admission=True)
    harness.stop()
    harness.close(interrupts=(0, 5))  # its identity pass's first `_fd_identity`, then the first of its five closes
    assert [where for _name, where in harness.interrupts] == [
        ("PoolShutdown._close", "_fd_identity"),
        ("PoolShutdown._close", "os.close"),
    ]
    assert [type(exc) for _name, exc in harness.raised] == [KeyboardInterrupt]  # deferred to the close's end


def test_1535_a_second_interrupt_in_stops_handler_still_stops_the_worker(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch, "UX-1535")

    def twice(actor):  # a double Ctrl-C: the controller's own `_stop.set()`, then the handler's set of it
        handler = actor.site == "set" and actor.frame.f_code.co_qualname == "_completed"
        first = actor.site == "set" and actor.inside("PoolController.stop")
        return "interrupt" if (first or handler) and len(harness.interrupts) < 2 else None

    harness.stop(fault=twice)
    harness.close()
    assert len(harness.interrupts) == 2


@pytest.mark.parametrize("where", ["at the read", "between two polls"])
def test_1545_a_decisions_file_truncated_then_regrown_past_the_offset_loses_its_rows(tmp_path, monkeypatch, where):
    harness = _harness(tmp_path, monkeypatch, "UX-1545", AB, ceiling=5)
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    harness.tick("broker")  # a.bst's row read: the offset past it
    if where == "at the read":
        harness.run_to("broker", "open", "_read_rows", fault="truncate")  # length 0, the same inode
    else:
        harness.file_fault(harness.decisions, "truncate")  # no read sees it shorter than its offset
    harness.start_sandbox("b.bst")
    harness.admit("b.bst", via=None)  # its row at byte 0
    with _open_defect("UX-1545", r"decisions read at offset \d+ skipped \d+ complete row\(s\), the first b.bst's"):
        if where == "at the read":
            harness.run_to("broker", "open", "_read_rows", fault="regrow")
        else:
            harness.file_fault(harness.decisions, "regrow")
            harness.tick("broker")


def test_1555_a_ledger_rotated_between_the_reports_passes_reads_as_neither_file(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch, "UX-1555", solo=True)
    _two_holds_then_the_report_between_its_passes(harness)
    harness.file_fault(harness.ledger, "rotate")  # renamed away: the next row makes the path again
    first = _holder(harness)
    _holder(harness)  # two holds open at once in the new file; the first ends
    harness.finish_client(first)
    with _open_defect(
        "UX-1555", r"peak_holders \{'make': 2\}, each pass's file alone \[\{'make': 1\}, \{'make': 1\}\]"
    ):
        harness.finish("report")


@pytest.mark.parametrize("end", ["closed", "release"])
def test_1552_a_reused_pid_in_one_sandbox_reads_alike_in_the_tail_and_the_summary(tmp_path, monkeypatch, end):
    """Fixed: both readers close the oldest holds a closing row's tokens cover, so they agree per key."""
    harness = _harness(tmp_path, monkeypatch, "UX-1552", ceiling=5, stamped=False)  # start-less: the key reused whole
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    harness.tick("broker")  # granted 3
    dead = _holder(harness, "a.bst")
    harness.kill(dead)
    harness.reap(dead)  # a kernel hands out a reaped pid only
    harness.sandboxes["a.bst"].reaped.remove(dead.pid)
    harness.sandboxes["a.bst"].next_pid = dead.pid  # the sandbox's pid namespace hands its pid out again
    reuse = _holder(harness, "a.bst")
    assert reuse.key == dead.key
    if end == "closed":
        harness.exit_sandbox("a.bst")
        harness.tick("broker")  # the `.done`: one `closed` row, both holds' 2 tokens
    else:
        harness.finish_client(reuse)  # walk seed 110: two acquires, one release
    harness.report_check()
    assert harness.violations == []
    held = {reuse.key: ("make", 1, "a.bst")} if end == "release" else {}  # the dead holder's 1 stays open
    assert jobserver_harness._audit._HolderTail(harness.ledger).refresh() == held


def test_1641_a_second_report_pass_that_cannot_open_the_ledger_reads_every_peak_as_0(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch, "UX-1641", solo=True)
    _two_holds_then_the_report_between_its_passes(harness)
    with _open_defect("UX-1641", r"peak_holders \{'make': 0\}, each pass's file alone \[\{'make': 1\}, \{\}\]"):
        harness.resume("report", "EIO")
        harness.finish("report")


@pytest.mark.parametrize("kind", ["truncate", "rotate"])
def test_1642_a_ledger_replaced_under_the_audit_drops_a_dead_holder_from_the_final_row(tmp_path, monkeypatch, kind):
    harness = _harness(tmp_path, monkeypatch, "UX-1642", solo=True)
    holder = _holder(harness, tokens=2)
    harness.tick("audit")  # its acquire read: the tail holds it
    harness.kill(holder)
    harness.run_to("audit", "open", "refresh", fault=kind)  # the tail meets it shorter, or missing
    harness.file_fault(harness.ledger, "create")
    assert holder.erased == "UX-1642"
    with _open_defect("UX-1642", "a controller final row names 0 of a 2 shortfall"):
        harness.stop()


@pytest.mark.parametrize("kind", ["truncate", "rotate"])
def test_1643_an_acquire_erased_before_any_tail_read_it_leaves_an_unexplained_shortfall(tmp_path, monkeypatch, kind):
    harness = _harness(tmp_path, monkeypatch, "UX-1643", solo=True)
    holder = _holder(harness, tokens=2)
    harness.file_fault(harness.ledger, kind)  # its acquire row gone before the tail read it: no restart drops it
    harness.file_fault(harness.ledger, "create")
    harness.kill(holder)
    assert holder.erased == "UX-1643"
    with _open_defect("UX-1643", "a controller final row names 0 of a 2 shortfall"):
        harness.stop()


def test_1642_a_release_row_a_truncate_took_is_never_refunded(tmp_path, monkeypatch):
    """Walk seed 294 under a fix that keeps the tail's holders across a restart: one that released is paid again."""
    harness = _harness(tmp_path, monkeypatch, "UX-1642", solo=True)
    holder = _holder(harness, tokens=2)
    harness.tick("audit")  # its acquire read: the tail holds it
    harness.finish_client(holder)  # its release row, its tokens home, its exit
    harness.file_fault(harness.ledger, "truncate")  # the release row gone before the tail read it
    harness.tick("audit")
    harness.stop()
    assert harness.refund == {}, "UX-1642's fix may not keep a holder whose release row the truncate took"


def test_each_row_kept_out_of_the_walk_has_its_pin():
    pins = [name for module in (globals(), vars(walk_tests)) for name in module if name.startswith("test_")]
    unpinned = {row for row in Harness.kept_out if not any(pin.startswith(f"test_{row[3:]}_") for pin in pins)}
    assert unpinned == set(), "a row kept out of the walk needs the schedule that replays it"


_REPORTS = {
    "true": (lambda r: r, False),
    "dropped, no reason": (lambda r: r | {"by_tool": {}, "by_element": {}}, True),
    "dropped, unreadable": (lambda r: r | {"by_tool": {}, "by_element": {}, "unreadable": True}, True),
    "peak wrong, unreadable": (lambda r: r | {"by_tool": {"make": r["by_tool"]["make"] | {"peak_holders": 9}}}, True),
}


@pytest.mark.parametrize("case", list(_REPORTS))
def test_an_unreadable_reason_excuses_a_dropped_group_only_when_a_pass_failed(tmp_path, monkeypatch, case):
    harness = _harness(tmp_path, monkeypatch, "UX-1555", solo=True)
    real, (edit, wrong) = jobserver_harness._ledger.summarize_jobserver_holds, _REPORTS[case]
    mine = harness._me
    monkeypatch.setattr(
        jobserver_harness._ledger,
        "summarize_jobserver_holds",
        lambda rows: edit(real(rows)) if mine() is not None and mine().name == "report" else real(rows),
    )
    for _ in range(2):
        harness.finish_client(_holder(harness))
    harness.start_report()
    with pytest.raises(Violation, match="reads as no file") if wrong else contextlib.nullcontext():
        harness.finish("report")
        harness._judge_ends()
    assert all(data is not None for data, _gen in harness.snapshots)
