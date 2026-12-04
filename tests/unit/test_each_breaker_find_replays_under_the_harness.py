"""UX-1640: the breaker finds since round 182 that `tests/jobserver_harness.py` could not reach - an interrupt in
teardown, a decisions file or ledger changed under its reader, the holds report beside the holder tail - each a
named schedule of the real actors. Every one is a still-open row, pinned at the harness's `Violation` naming it and
kept out of the walk by that row's id (`Harness.kept_out`); fixed, its pin is flipped to assert the schedule passes.
"""

import contextlib
import re

import pytest

from tests.jobserver_harness import Harness, Violation

A, AB = ("a.bst",), ("a.bst", "b.bst")


def _harness(tmp_path, monkeypatch, elements=A, **kwargs):
    return Harness(tmp_path, monkeypatch, elements=elements, **{"ceiling": 4, "admission": False} | kwargs)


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


def test_1558_a_sigint_inside_broker_stop_leaves_a_reason_naming_a_row_that_never_comes(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch)
    _holder(harness, tokens=2)

    def at_the_brokers_join(actor):
        return "interrupt" if actor.site == "join" and actor.inside("Broker.stop") else None

    harness.stop(fault=at_the_brokers_join)
    with _open_defect("UX-1558", "defers its verdict to the broker's final row, which never comes"):
        harness.close()
    assert [type(exc) for _name, exc in harness.raised] == [KeyboardInterrupt]


def test_1535_a_second_interrupt_inside_close_leaves_every_fd_open(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch, AB, admission=True)
    harness.stop()
    with _open_defect("UX-1535", r"fds \[\d+(, \d+){4}\] never closed"):
        harness.close(interrupts=(0, 1))  # its identity pass's first `_fd_identity`, then its `finally`'s first close
    assert [where for _name, where in harness.interrupts] == [
        ("PoolShutdown.close", "_fd_identity"),
        ("PoolShutdown.close", "os.close"),
    ]


def test_1535_a_second_interrupt_in_stops_handler_leaves_the_worker_running(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch)

    def twice(actor):  # the controller's own `_stop.set()`, then the handler's set of it
        handler = actor.site == "set" and actor.frame.f_code.co_qualname == "PoolShutdown.stop"
        first = actor.site == "set" and actor.inside("PoolController.stop")
        return "interrupt" if first or handler else None

    harness.stop(fault=twice)
    with _open_defect("UX-1535", "controller runs on 2000 steps after close: no stop reached it"):
        harness.close()
    assert len(harness.interrupts) == 2


def test_1545_a_decisions_file_truncated_then_regrown_past_the_offset_loses_its_rows(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch, AB, ceiling=5)
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    harness.tick("broker")  # a.bst's row read: the offset past it
    harness.run_to("broker", "open", "_read_rows", fault="truncate")  # length 0, the same inode
    harness.start_sandbox("b.bst")
    harness.admit("b.bst", via=None)  # its row at byte 0
    with _open_defect("UX-1545", r"decisions read at offset \d+ skipped \d+ complete row\(s\), the first b.bst's"):
        harness.run_to("broker", "open", "_read_rows", fault="regrow")


def test_1555_a_ledger_rotated_between_the_reports_passes_reads_as_neither_file(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch, solo=True)
    _two_holds_then_the_report_between_its_passes(harness)
    harness.file_fault(harness.ledger, "rotate")
    first = _holder(harness)
    _holder(harness)  # two holds open at once in the new file; the first ends
    harness.finish_client(first)
    with _open_defect(
        "UX-1555", r"peak_holders \{'make': 2\}, each pass's file alone \[\{'make': 1\}, \{'make': 1\}\]"
    ):
        harness.finish("report")


def test_1552_a_reused_pid_in_one_sandbox_reads_closed_in_the_tail_and_open_in_the_summary(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch, ceiling=5)
    harness.kept_out -= {"UX-1552"}
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    harness.tick("broker")  # granted 3
    dead = _holder(harness, "a.bst")
    harness.kill(dead)
    harness.sandboxes["a.bst"].next_pid = dead.pid  # the sandbox's pid namespace hands its pid out again
    reuse = _holder(harness, "a.bst")
    assert reuse.key == dead.key
    harness.exit_sandbox("a.bst")
    harness.tick("broker")  # the `.done`: one `closed` row, the key's 1 token
    with _open_defect("UX-1552", r"reads closed in the holder tail and 1 open in the holds summary"):
        harness.report_check()


def test_1641_a_second_report_pass_that_cannot_open_the_ledger_reads_every_peak_as_0(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch, solo=True)
    _two_holds_then_the_report_between_its_passes(harness)
    with _open_defect("UX-1641", r"peak_holders \{'make': 0\}, each pass's file alone \[\{'make': 1\}, \{\}\]"):
        harness.resume("report", "EIO")
        harness.finish("report")


@pytest.mark.parametrize("kind", ["truncate", "rotate"])
def test_1642_a_ledger_replaced_under_the_audit_drops_a_dead_holder_from_the_final_row(tmp_path, monkeypatch, kind):
    harness = _harness(tmp_path, monkeypatch, solo=True)
    holder = _holder(harness, tokens=2)
    harness.tick("audit")  # its acquire read: the tail holds it
    harness.kill(holder)
    harness.run_to("audit", "open", "refresh", fault=kind)  # the tail starts over on what it finds
    with _open_defect("UX-1642", "a controller final row names 0 of a 2 shortfall"):
        harness.stop()


def test_each_row_kept_out_of_the_walk_has_its_pin():
    pins = [name for name in globals() if name.startswith("test_")]
    unpinned = {row for row in Harness.kept_out if not any(pin.startswith(f"test_{row[3:]}_") for pin in pins)}
    assert unpinned == set(), "a row kept out of the walk needs the schedule that replays it"
