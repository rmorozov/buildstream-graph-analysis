"""UX-1643: a dead holder's acquire erased before any tail read it leaves the final row's books unknown, never
`balanced: false` with a shortfall nothing explains. A rotate is a restart (`_FORGOTTEN`); a truncate to the size the
tail read leaves no trace in the file, so the writers' count beside it (`<ledger>.acquires`) names it (`_ERASED`).
A token taken with no row at all is not counted, and still reads `balanced: false`.
"""

import os
import subprocess

import pytest
import token_fault

from tools.jobserver import _io
from tools.jobserver import broker as broker_mod
from tools.jobserver import controller as controller_mod
from tools.jobserver._jsonl import iter_jsonl_rows

WIDTH = 5


def _erase(ledger, kind):
    if kind == "truncate":
        os.truncate(ledger, 0)
    else:
        (ledger.parent / "next").write_bytes(b"")
        os.replace(ledger.parent / "next", ledger)


def _final(tmp_path, owner, write):
    """The last `final` row after `write(ledger, wrapper pid)` with a dead wrapper holding 2 tokens."""
    _fifo, vault, _ = _io.open_jobserver(WIDTH, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    paths = {
        "cpu": str(tmp_path / "no-psi"),
        "memory": str(tmp_path / "no-mem"),
        "broker_owns_audit": owner == "broker",
    }
    controller = controller_mod.PoolController(vault, WIDTH, None, str(ledger), paths)
    broker = broker_mod.Broker(vault, {}, {}, ledger_path=str(ledger)) if owner == "broker" else None
    wrapper = subprocess.Popen(["true"])
    wrapper.wait()
    assert len(_io._read_tokens(vault, 2)) == 2
    write(ledger, wrapper.pid)
    controller.stop()
    if broker:
        broker.stop()
    final = [row for row in iter_jsonl_rows(str(ledger)) if row.get("event") == "final"][-1]
    assert final["source"] == owner and final["vault"] == WIDTH - 3, final
    return final


@pytest.mark.parametrize("owner", ["controller", "broker"])
@pytest.mark.parametrize("kind", ["truncate", "rotate"])
def test_an_acquire_erased_before_any_read_leaves_the_books_unknown(tmp_path, owner, kind):
    def write(ledger, pid):
        assert _io._append_row(str(ledger), {"event": "acquire", "tool": "cc", "pid": pid, "tokens": 2, "t": 1.0})
        _erase(ledger, kind)

    final = _final(tmp_path, owner, write)
    want = (None, _io._FORGOTTEN) if kind == "rotate" else (None, _io._ERASED)
    assert (final["balanced"], final["unknown"]) == want, final
    assert kind == "rotate" or final["erased"] == 1, final


@pytest.mark.parametrize("owner", ["controller", "broker"])
def test_a_token_taken_with_no_row_still_reads_unbalanced(tmp_path, owner):
    final = _final(tmp_path, owner, lambda _ledger, _pid: None)
    assert (final["balanced"], final["unknown"], "erased" in final) == (False, None, False), final


def test_the_real_helper_counts_each_acquire_row_it_landed(tmp_path):
    helper = token_fault.build_helper()
    if helper is None:
        pytest.fail("this tree's token.c did not build")
    vault, ledger = tmp_path / "vault", tmp_path / "ledger.jsonl"
    os.mkfifo(vault)
    fd = os.open(vault, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"++")
    env = {"PATH": os.environ["PATH"], "MAKEFLAGS": f"-j4 --jobserver-auth=fifo:{vault}"}
    env.update(BST_TRACE_JOBSERVER_LEDGER=str(ledger), BST_TRACE_ELEMENT="e.bst")
    try:
        argv = [helper, "run", "--tool", "ninja", "--cap", "4", "--budget-ms", "10", "--", "true"]
        assert subprocess.run(argv, env=env, check=False).returncode == 0
    finally:
        os.close(fd)
    acquires = [row for row in iter_jsonl_rows(str(ledger)) if row.get("event") == "acquire"]
    assert len(acquires) == 1 and acquires[0]["tokens"] > 0, acquires
    assert _io._acquires_landed(str(ledger)) == 1


def test_a_link_planted_at_the_count_is_no_count(tmp_path):
    """The round-196 breaker: a sandbox links `<ledger>.acquires` to a 5000-byte file; it counts nothing."""
    ledger, target = tmp_path / "ledger.jsonl", tmp_path / "big"
    target.write_bytes(b"." * 5000)
    os.symlink(target, str(ledger) + _io._ACQUIRES)
    assert _io._append_row(str(ledger), {"event": "acquire", "tool": "cc", "pid": 1, "tokens": 1, "t": 1.0})
    assert (_io._acquires_landed(str(ledger)), target.stat().st_size) == (0, 5000)
