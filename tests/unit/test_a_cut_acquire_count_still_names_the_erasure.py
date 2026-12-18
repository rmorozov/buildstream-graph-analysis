"""UX-1665: `<ledger>.acquires` exists only once a counted row made it, and the tail keeps the most it ever read, so
a count truncated or unlinked beside its ledger still names the acquire rows the ledger lost (`_ERASED`) - never
`balanced: false` with a shortfall nothing explains. A count cut with its ledger intact costs nothing: `true`.
The walk excuses an erased acquire only when the tail never read its own byte (`UX-1820`).
"""

import errno
import os
import subprocess

import pytest

from tests.jobserver_harness import Harness
from tools.jobserver import _io
from tools.jobserver import audit as audit_mod
from tools.jobserver import controller as controller_mod
from tools.jobserver._jsonl import iter_jsonl_rows

WIDTH = 5
PATHS = {"broker_owns_audit": False}


class _CutAndUnlink:
    """`_erase`'s two draws in a walk: the count cut, and unlinked."""

    def random(self):
        return 0.1


def _eio(_path, _flags, dir_fd=None):
    raise OSError(errno.EIO, "injected")


def _final(tmp_path, monkeypatch, cut):
    """The last `final` row after a dead wrapper's 2-token acquire, then `cut(ledger, controller)`."""
    _fifo, vault, _ = _io.open_jobserver(WIDTH, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem")} | PATHS
    controller = controller_mod.PoolController(vault, WIDTH, None, str(ledger), paths)
    assert not os.path.exists(f"{ledger}{_io._ACQUIRES}"), "no row counted, no count"
    wrapper = subprocess.Popen(["true"])
    wrapper.wait()
    assert len(_io._read_tokens(vault, 2)) == 2
    assert _io._append_row(str(ledger), {"event": "acquire", "tool": "cc", "pid": wrapper.pid, "tokens": 2, "t": 1.0})
    cut(ledger, controller, monkeypatch)
    controller.stop()
    final = [row for row in iter_jsonl_rows(str(ledger)) if row.get("event") == "final"][-1]
    return final["balanced"], final["unknown"], final.get("erased")


def _ledger(ledger, _controller, _patch):
    os.truncate(ledger, 0)


def _count(ledger, _controller, _patch):
    os.truncate(f"{ledger}{_io._ACQUIRES}", 0)


def _both(ledger, controller, patch):
    _ledger(ledger, controller, patch)
    _count(ledger, controller, patch)


def _both_after_an_unread_refresh(ledger, controller, patch):
    """The count read by a refresh whose ledger open failed; then the ledger truncated and the count unlinked."""
    with patch.context() as eio:
        eio.setattr(audit_mod, "regular_file", _eio)
        assert controller._holders.refresh() is None
    _ledger(ledger, controller, patch)
    os.unlink(f"{ledger}{_io._ACQUIRES}")


@pytest.mark.parametrize(
    ("cut", "want"),
    [
        (_ledger, (None, _io._ERASED, 1)),
        (_count, (True, None, None)),
        (_both, (None, _io._ERASED, 1)),
        (_both_after_an_unread_refresh, (None, _io._ERASED, 1)),
    ],
    ids=["ledger alone", "count alone", "both", "both, after a refresh that read only the count"],
)
def test_a_cut_count_beside_a_cut_ledger_still_names_the_erasure(tmp_path, monkeypatch, cut, want):
    assert _final(tmp_path, monkeypatch, cut) == want


def test_a_second_controller_built_on_the_ledger_before_the_first_unlinks_its_count(tmp_path, monkeypatch):
    _fifo, vault, _ = _io.open_jobserver(WIDTH, str(tmp_path))
    ledger, real, second = str(tmp_path / "ledger.jsonl"), os.unlink, []

    def unlink(path, *args, **kwargs):
        if not second:  # between the first controller's create and its unlink
            second.append(None)  # its own unlink passes straight through
            second[0] = controller_mod.PoolController(os.dup(vault), WIDTH, None, ledger, PATHS)
        return real(path, *args, **kwargs)

    monkeypatch.setattr(controller_mod.os, "unlink", unlink)
    first = controller_mod.PoolController(vault, WIDTH, None, ledger, PATHS)
    assert isinstance(second[0], controller_mod.PoolController) and first.ledger_path == ledger
    assert not os.path.exists(f"{ledger}{_io._ACQUIRES}")


def test_the_walk_excuses_only_an_erased_acquire_whose_own_byte_no_tail_read(tmp_path, monkeypatch):
    """One byte read by a refresh whose ledger open failed, one never read; both rows truncated, the count unlinked."""
    harness = Harness(tmp_path, monkeypatch, solo=True, ceiling=10, admission=False)
    read = harness.spawn()
    harness.take(read, 1)
    harness.acquire(read)
    with monkeypatch.context() as eio:
        eio.setattr(audit_mod, "regular_file", _eio)
        assert harness.controller._holders.refresh() is None
    unread = harness.spawn()
    harness.take(unread, 1)
    harness.acquire(unread)
    for client in (read, unread):
        harness.kill(client)
    harness.rng = _CutAndUnlink()
    harness.file_fault(harness.ledger, "truncate")
    harness.rng = None
    assert (read.erased, unread.erased) == ("UX-1643", "UX-1820")
    harness.stop()
    finals = [(row["balanced"], row["unknown"], row["erased"]) for row in harness.final_rows()]
    assert finals == [(None, _io._ERASED, 1)]
    assert harness.violations == []
