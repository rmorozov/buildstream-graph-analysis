"""UX-1642: a host wrapper takes 2 and acquires, the audit's tail reads it, the wrapper dies, then the ledger is
truncated or rotated before the next refresh. The tail starts over, so the holder is not refilled; the final row
names the restart and the forgotten holder, and its books are unknown, never a silent unbalanced verdict.
"""

import os
import shutil
import subprocess

import pytest

from tools.jobserver import _io, audit
from tools.jobserver import broker as broker_mod
from tools.jobserver import controller as controller_mod
from tools.jobserver._jsonl import iter_jsonl_rows

WIDTH = 5


def _replace(ledger, kind: str) -> None:
    if kind == "truncate":
        os.truncate(ledger, 0)
    else:
        rotated = ledger.with_name("ledger.new")
        rotated.write_bytes(b"")
        os.replace(rotated, ledger)  # a new inode in the old one's place


def _forgotten_holder(tmp_path, kind: str, broker_owns_audit: bool):
    """The pool, its vault 2 short to a dead host wrapper the tail read before the ledger was replaced."""
    _fifo, vault, _ = _io.open_jobserver(WIDTH, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem")}
    paths["broker_owns_audit"] = broker_owns_audit
    controller = controller_mod.PoolController(vault, WIDTH, None, str(ledger), paths)
    wrapper = subprocess.Popen(["true"])
    wrapper.wait()  # its pid is gone: the holder is dead
    assert len(_io._read_tokens(vault, 2)) == 2
    assert _io._append_row(str(ledger), {"event": "acquire", "tool": "cc", "pid": wrapper.pid, "tokens": 2, "t": 1.0})
    tail = controller._holders if not broker_owns_audit else None
    if tail is not None:
        assert tail.refresh() == {(wrapper.pid, "", ""): ("cc", 2, "")}  # the audit's tail read it
    return vault, ledger, controller, wrapper.pid


def _final(ledger, source: str) -> dict:
    return [row for row in iter_jsonl_rows(str(ledger)) if row.get("event") == "final" and row["source"] == source][-1]


@pytest.mark.parametrize("kind", ["truncate", "rotate"])
def test_the_controller_names_the_holder_a_replaced_ledger_made_it_forget(tmp_path, kind):
    vault, ledger, controller, pid = _forgotten_holder(tmp_path, kind, False)
    _replace(ledger, kind)
    controller.stop()
    final = _final(ledger, "controller")
    assert (final["vault"], final["balanced"], final["unknown"]) == (WIDTH - 3, None, _io._FORGOTTEN), final
    assert final["restarted"] == 1
    assert final["forgotten"] == [{"pid": pid, "tool": "cc", "tokens": 2, "element": ""}]


@pytest.mark.parametrize("kind", ["truncate", "rotate"])
def test_the_broker_names_the_holder_a_replaced_ledger_made_it_forget(tmp_path, kind):
    vault, ledger, controller, pid = _forgotten_holder(tmp_path, kind, True)
    broker = broker_mod.Broker(vault, {}, {}, ledger_path=str(ledger))
    assert broker._holders.refresh() == {(pid, "", ""): ("cc", 2, "")}
    _replace(ledger, kind)
    controller.stop()
    broker.stop()
    final = _final(ledger, "broker")
    assert (final["vault"], final["balanced"], final["unknown"]) == (WIDTH - 3, None, _io._FORGOTTEN), final
    assert (final["restarted"], [row["pid"] for row in final["forgotten"]]) == (1, [pid])


def test_a_ledger_never_replaced_names_no_restart(tmp_path):
    vault, ledger, controller, _pid = _forgotten_holder(tmp_path, "none", False)
    controller.stop()
    final = _final(ledger, "controller")
    assert (final["balanced"], final["unknown"], "restarted" in final) == (True, None, False), final


def test_a_restart_with_no_holder_open_still_makes_the_books_unknown(tmp_path):
    """The verifier's order (harness seed 259), rotated: the tail reads the empty ledger, an acquire lands, and the
    ledger is replaced by an empty file before the tail reads it - no holder was open, the restart still counts."""
    _fifo, vault, _ = _io.open_jobserver(WIDTH, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem"), "broker_owns_audit": False}
    controller = controller_mod.PoolController(vault, WIDTH, None, str(ledger), paths)
    assert controller._holders.refresh() == {}
    wrapper = subprocess.Popen(["true"])
    wrapper.wait()
    assert len(_io._read_tokens(vault, 2)) == 2
    assert _io._append_row(str(ledger), {"event": "acquire", "tool": "cc", "pid": wrapper.pid, "tokens": 2, "t": 1.0})
    (tmp_path / "next").write_bytes(b"")
    os.replace(tmp_path / "next", ledger)
    controller.stop()
    final = _final(ledger, "controller")
    assert (final["balanced"], final["unknown"], final["restarted"]) == (None, _io._FORGOTTEN, 1), final


def test_a_holder_forgotten_on_each_of_several_restarts_is_named_once(tmp_path):
    path = tmp_path / "ledger.jsonl"
    _io._append_row(str(path), {"event": "acquire", "tool": "cc", "pid": 42, "tokens": 2, "t": 1.0})
    tail = audit._HolderTail(str(path))
    tail.refresh()
    for _ in range(3):
        shutil.copy(path, tmp_path / "next")
        os.replace(tmp_path / "next", path)
        tail.refresh()
    named = audit._forgotten_fields(tail)
    assert (named["restarted"], named["forgotten"]) == (3, [{"pid": 42, "tool": "cc", "tokens": 2, "element": ""}])
