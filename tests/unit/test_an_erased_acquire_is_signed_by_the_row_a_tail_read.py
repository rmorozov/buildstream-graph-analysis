"""UX-1647: `Harness._erase` signs an erased acquire by whether a tail's offset passed its row, never by holder key:
an unstamped host pid reused after a held holder shares that holder's key."""

import pytest

from tests.jobserver_harness import Harness


def _reused(tmp_path, monkeypatch, stamped, read):
    """A held and read by the tail, killed and reaped; B at A's host pid acquires; then the ledger is truncated."""
    harness = Harness(tmp_path, monkeypatch, ceiling=4, admission=False, solo=True, stamped=stamped)
    first = harness.spawn()
    harness.take(first, 2)
    harness.acquire(first)
    harness.tick("audit")  # the tail holds A's key
    harness.kill(first)
    harness.reap(first)
    second = harness.spawn(pid=first.pid)
    harness.take(second, 2)
    harness.acquire(second)
    if read:
        harness.tick("audit")  # the tail reads B's own row
    harness.file_fault(harness.ledger, "truncate")
    harness.file_fault(harness.ledger, "create")
    harness.kill(second)
    return harness, first, second


@pytest.mark.parametrize("stamped", [False, True])
def test_a_reused_pids_unread_acquire_is_signed_ux_1643(tmp_path, monkeypatch, stamped):
    harness, first, second = _reused(tmp_path, monkeypatch, stamped, read=False)
    assert (first.key == second.key) is not stamped  # unstamped, the tail cannot tell them apart by key
    assert second.erased == "UX-1643"
    harness.stop()
    assert harness.violations == []


def test_a_reused_pids_read_acquire_is_signed_ux_1642(tmp_path, monkeypatch):
    harness, _first, second = _reused(tmp_path, monkeypatch, stamped=False, read=True)
    assert second.erased == "UX-1642"
    harness.stop()
    assert harness.violations == []


def test_a_tail_still_on_the_rotated_file_has_not_read_the_new_ones_row(tmp_path, monkeypatch):
    """The tail's offset is into the file it last read: past a new file's row by length alone, it read none of it."""
    harness = Harness(tmp_path, monkeypatch, ceiling=4, admission=False, solo=True)
    for _ in range(2):
        old = harness.spawn()
        harness.take(old, 1)
        harness.acquire(old)
    harness.tick("audit")  # the tail two rows into the first file
    harness.file_fault(harness.ledger, "rotate")
    harness.file_fault(harness.ledger, "create")
    client = harness.spawn()
    harness.take(client, 1)
    harness.acquire(client)
    assert client.row_end < harness.controller._holders.offset
    harness.file_fault(harness.ledger, "truncate")
    assert client.erased == "UX-1643"


def test_a_tail_on_the_truncated_file_has_not_read_the_new_generations_row(tmp_path, monkeypatch):
    """Codex on #394: truncated, the same inode keeps the tail's old offset until it reads again."""
    harness = Harness(tmp_path, monkeypatch, ceiling=4, admission=False, solo=True)
    for _ in range(2):
        old = harness.spawn()
        harness.take(old, 1)
        harness.acquire(old)
    harness.tick("audit")  # the tail two rows into the first generation
    harness.file_fault(harness.ledger, "truncate")
    client = harness.spawn()
    harness.take(client, 1)
    harness.acquire(client)
    assert client.row_end < harness.controller._holders.offset
    harness.file_fault(harness.ledger, "truncate")
    assert client.erased == "UX-1643"
