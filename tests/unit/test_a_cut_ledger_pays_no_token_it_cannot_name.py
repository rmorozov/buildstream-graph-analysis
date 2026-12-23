"""UX-2613: a ledger truncated or rotated under the broker names no holder, which is no evidence that there is none: an
exit pays nothing for a token that did not come home, and one given back later is that token, not a mint. The harness
checks V + P + H against the pool after every step."""

import pytest

from tests.jobserver_harness import Harness

CUTS = ("truncate", "rotate", "none")


def _started(rig, *keys):
    for key in keys:
        rig.start_sandbox(key)
        rig.run_sandbox(key)


@pytest.mark.parametrize("ticks", [1, 3])
@pytest.mark.parametrize("cut", CUTS)
def test_an_exit_after_a_cut_leaves_a_live_holders_tokens_with_it(tmp_path, monkeypatch, cut, ticks):
    """A host process holds 3 of a.bst's; the ledger is cut, a.bst exits, the holder gives its 3 back."""
    rig = Harness(tmp_path, monkeypatch, elements=("a.bst",), ceiling=4)
    _started(rig, "a.bst")
    rig.tick("broker")
    holder = rig.spawn(None, tagged=False, via="a.bst")
    rig.take(holder, 3)
    rig.acquire(holder)
    rig.tick("broker")
    if cut != "none":
        rig.file_fault(rig.ledger, cut)
    rig.exit_sandbox("a.bst")
    for _ in range(ticks):
        rig.tick("broker")
    rig.finish_client(holder)
    for _ in range(4):
        rig.tick("broker")
    assert (rig.broker.surplus, rig.broker.debt) == (0, {}), "the give-back was not read as the token it is"
    rig.stop()
    rig.close()


def test_a_token_handed_on_after_a_cut_is_not_paid_at_the_first_holders_death(tmp_path, monkeypatch):
    """The breaker's `known.py handover_one`: the exit's look knew `first`, which gave its token to `second` and died."""
    rig = Harness(tmp_path, monkeypatch, elements=("a.bst",), ceiling=4)
    _started(rig, "a.bst")
    rig.tick("broker")
    first, second = (rig.spawn(None, tagged=False, via="a.bst") for _ in range(2))
    rig.take(first, 1)
    rig.acquire(first)
    rig.tick("broker")
    rig.exit_sandbox("a.bst")
    rig.tick("broker")
    rig.file_fault(rig.ledger, "truncate")
    rig.finish_client(first)
    rig.take(second, 1)
    rig.kill(first)
    for _ in range(3):
        rig.tick("broker")
    rig.acquire(second)
    rig.finish_client(second)
    for _ in range(3):
        rig.tick("broker")
    assert (rig.broker.surplus, rig.broker.debt) == (0, {})
    rig.stop()
    rig.close()


@pytest.mark.parametrize("across", [False, True], ids=["idle", "a.bst-running"])
def test_a_sandbox_started_after_the_cut_is_paid_for_as_ever(tmp_path, monkeypatch, across):
    """The breaker's `post_cut.py`: each element's one client dies with a token, its row in the new file; the pool went
    3, 2, 1, 0 and stayed there until the stop. `across`: a.bst also ran at the cut, and all it had came home."""
    elements = ("a.bst", "b.bst", "c.bst", "d.bst")
    rig = Harness(tmp_path, monkeypatch, elements=elements, ceiling=4)
    before = rig.spawn(None, tagged=False)
    rig.take(before, 1)
    rig.acquire(before)
    rig.finish_client(before)
    rig.tick("broker")
    if across:
        _started(rig, "a.bst")
        rig.tick("broker")
    rig.file_fault(rig.ledger, "truncate")
    rig.tick("broker")
    if across:
        _started(rig, "b.bst")
        rig.tick("broker")
        rig.exit_sandbox("b.bst")
        rig.exit_sandbox("a.bst")
        rig.tick("broker")
    for element in elements:
        _started(rig, element)
        rig.tick("broker")
        client = rig.spawn(element)
        rig.take(client, 1)
        rig.acquire(client)
        rig.exit_sandbox(element)
        for _ in range(4):
            rig.tick("broker")
        assert (rig.broker._holders.restarts, rig.broker.debt) == (1, {}), element
    rig.stop()
    rig.close()


@pytest.mark.parametrize("cut", CUTS)
def test_a_give_back_after_both_files_were_cut_is_no_mint(tmp_path, monkeypatch, cut):
    """a.bst#2 is granted 3 and exits while a.bst's client holds them; decisions and ledger are cut; the 3 come back."""
    rig = Harness(tmp_path, monkeypatch, elements=("a.bst",), ceiling=4, twins=("a.bst",))
    _started(rig, "a.bst#2")
    rig.tick("broker")
    _started(rig, "a.bst")
    rig.file_fault(rig.decisions, "truncate")
    rig.tick("broker")
    client = rig.spawn("a.bst")
    rig.take(client, 3)
    rig.acquire(client)
    rig.exit_sandbox("a.bst#2")
    rig.tick("broker")
    if cut != "none":
        rig.file_fault(rig.ledger, cut)
    rig.finish_client(client)
    rig.exit_sandbox("a.bst")
    rig.tick("broker")
    rig.stop()
    rig.close()
    assert rig.broker.surplus == 0, "nobody minted a token"
