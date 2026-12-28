"""UX-1831: bytes drained while the ledger cannot be read wait for the next good read, which books them: given back
within the proxy's room, a mint past it. `twin.py`'s exit: a.bst owes 2 unclaimed, its holder gives them back."""

import json
import os

import pytest

from tests.unit import test_the_pool_never_holds_more_than_its_ceiling as pool_test
from tools.jobserver import _io
from tools.jobserver import audit as audit_mod
from tools.jobserver import broker as broker_mod

TAIL_ROWS = 4 * 130  # bytes: a tail this long is read over several refreshes


def _fail_opens(monkeypatch, ledger, at):
    """The `at`th opens of the ledger from here meet EIO; the list counts them."""
    real, seen = audit_mod.regular_file, [0]

    def flaky(path, flags):
        if str(path) == str(ledger):
            seen[0] += 1
            if seen[0] in at:
                raise OSError(5, "EIO")
        return real(path, flags)

    monkeypatch.setattr(audit_mod, "regular_file", flaky)
    return seen


def _row(ledger, **fields):
    with open(ledger, "a") as out:
        out.write(json.dumps(fields) + "\n")


@pytest.mark.parametrize("early", [False, True], ids=["row-at-the-drain", "row-before-the-park"])
@pytest.mark.parametrize("at", [(1,), (2,), (3,), (4,), (1, 2), (1, 2, 3, 4)], ids=str)
def test_a_give_back_across_a_failed_read_goes_home_whole(tmp_path, monkeypatch, at, early):
    """Open 1 is the drain's count before its first byte, 2 the one after its last."""
    broker, vault, client, ledger, (holder,) = pool_test._twin_exit_after_a_decisions_restart(
        tmp_path, [("3012", 2, 2)], released=(0,) * early
    )
    seen = _fail_opens(monkeypatch, ledger, at)
    pool_test._give_back(tmp_path, broker, client, ledger, holder, early)
    assert broker.surplus == 0, "an unread ledger called a give-back a mint"
    for _ in range(3):
        broker.poll()
    assert seen[0] >= max(at) and broker.debt == {}
    broker.stop()
    final = pool_test._rows(ledger, "final")[-1]
    assert (final["surplus"], _io._readable_tokens(vault)) == (0, 3), final


@pytest.mark.parametrize("burst", [8, 40])
def test_a_give_back_behind_a_long_tail_goes_home_whole(tmp_path, monkeypatch, burst):
    broker, vault, client, ledger, (holder,) = pool_test._twin_exit_after_a_decisions_restart(
        tmp_path, [("3012", 2, 2)]
    )
    for _ in range(burst):
        _row(ledger, event="release", tokens=0, t=1.5, tool="make", pid=1, inv="9", pidns="x", element="b.bst")
    monkeypatch.setattr(audit_mod, "_TAIL_MAX", TAIL_ROWS)
    pool_test._give_back(tmp_path, broker, client, ledger, holder, False)
    assert broker.surplus == 0
    if burst == 40:
        assert broker.debt == {"a.bst": {"undecided": 2}}, "the tail was read whole: this cell shows nothing"
    for _ in range(40):
        broker.poll()
    assert (broker.surplus, broker.debt, _io._readable_tokens(vault)) == (0, {}, 3)


@pytest.mark.parametrize("lives", [True, False], ids=["live", "gone"])
@pytest.mark.parametrize("ends", ["a tick", "stop"])
def test_a_mint_behind_a_failed_read_is_named_by_the_next_good_one(tmp_path, monkeypatch, ends, lives):
    """Two holders take 1 each; the first's row gives back 1 and 2 bytes come: one is a mint, and the second's token
    is still out, paid at the stop or at its death."""
    monkeypatch.setattr(broker_mod, "_holder_lives", lambda key: lives)
    broker, vault, client, ledger, (first, _second) = pool_test._twin_exit_after_a_decisions_restart(
        tmp_path, [("3012", 1, 1), ("3013", 1, 1)]
    )
    _fail_opens(monkeypatch, ledger, (1, 2))
    _row(ledger, event="release", tokens=1, t=2.0, **first)
    os.write(client, b"++")
    broker._drain_proxy("a.bst", broker.proxy_fds["a.bst"])
    assert (broker.surplus, broker.debt) == (0, {"a.bst": {"undecided": 2}}), "an unread ledger decided a byte"
    if ends == "a tick":
        broker.tick()
        assert (broker.surplus, broker.debt) == (1, {"a.bst": {"unclaimed": 1}})
    broker.stop()
    assert (broker.surplus, broker.debt, _io._readable_tokens(vault)) == (1, {}, 3)


def test_a_ledger_never_read_again_names_the_parked_bytes_at_the_stop(tmp_path, monkeypatch):
    """No good read ever places them: the safe side, surplus, and the tokens they stood for go home once."""
    broker, vault, client, ledger, (holder,) = pool_test._twin_exit_after_a_decisions_restart(
        tmp_path, [("3012", 2, 2)]
    )
    _fail_opens(monkeypatch, ledger, range(1, 10_000))
    pool_test._give_back(tmp_path, broker, client, ledger, holder, False)
    for _ in range(5):
        broker.poll()
    assert (broker.surplus, broker.debt) == (0, {"a.bst": {"undecided": 2}})
    broker.stop()
    assert (broker.surplus, broker.debt, _io._readable_tokens(vault)) == (2, {}, 3)


def test_a_byte_past_every_token_owed_is_a_mint_whatever_the_ledger_says(tmp_path, monkeypatch):
    broker, vault, client, ledger, (holder,) = pool_test._twin_exit_after_a_decisions_restart(
        tmp_path, [("3012", 2, 2)]
    )
    _fail_opens(monkeypatch, ledger, (1, 2))
    _row(ledger, event="release", tokens=2, t=2.0, **holder)
    os.write(client, b"+++")
    broker._drain_proxy("a.bst", broker.proxy_fds["a.bst"])
    assert (broker.surplus, broker.debt) == (1, {"a.bst": {"undecided": 2}})
    broker.stop()
    assert (broker.surplus, broker.debt, _io._readable_tokens(vault)) == (1, {}, 3)
