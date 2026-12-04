"""UX-1544: the walk's class H (seeds 94, 1133, 1717 at 6e27c8abf; 2211, 2573 at 25727897d) is UX-1534's: a
vault-bound sandbox's dead holder, its `(pid, inv, pidns)` reused whole by the next sandbox's first wrapper.
Each wrapper's start time keeps the two holders apart: the dead one is refunded and the books balance.
"""

import types

from tests import jobserver_harness


def _reused_whole(harness, reuser, held):
    """a.bst binds the vault; its holder of `held` dies with it, and `reuser` gets its host pid and namespace."""
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    dead = harness.spawn("a.bst")
    harness.take(dead, held)
    harness.acquire(dead)
    harness.exit_sandbox("a.bst")
    harness.rng = types.SimpleNamespace(random=lambda: 0.0, choice=lambda freed: freed[0])
    harness.start_sandbox(reuser)
    harness.rng = None
    return dead


def _reuse_and_release(harness, dead, reuser, granter=None):
    harness.admit(reuser, via=None)
    if granter:
        harness.tick(granter)  # the decision read: the reuser's proxy granted
    holder = harness.spawn(reuser)
    assert holder.key[:3] == dead.key[:3]
    harness.take(holder, 1)
    assert holder.held == 1
    harness.acquire(holder)
    harness.finish_client(holder)  # its release closes its own acquire alone


def test_an_audit_ticking_while_the_reuser_admits_refunds_the_dead_holder(tmp_path, monkeypatch):
    """Seed 94's shape: no broker; the reuser still admitting, its namespace has no member in sight."""
    harness = jobserver_harness.Harness(
        tmp_path, monkeypatch, solo=True, elements=("a.bst", "b.bst"), ceiling=6, unproxied=("a.bst", "b.bst")
    )
    dead = _reused_whole(harness, "b.bst", 3)
    for _ in range(3):
        harness.tick("audit")
    assert harness.refund.get(dead.unit, 0) == 0
    _reuse_and_release(harness, dead, "b.bst")
    harness.exit_sandbox("b.bst")
    for _ in range(3):
        harness.tick("audit")
    harness.stop()
    assert harness.count(harness.vault) == harness.controller.pool
    assert harness.final_rows()[-1]["balanced"] is True


def test_a_proxied_reuser_granted_on_a_blind_scan_leaves_the_dead_holder_owed(tmp_path, monkeypatch):
    """Seed 1717's shape: the broker audits, and grants the reuser its proxy's token on a scan that reads its
    pid 1 non-dumpable - `*`, so the dead holder is not judged before its key is taken."""
    harness = jobserver_harness.Harness(
        tmp_path, monkeypatch, elements=("a.bst", "b.bst"), ceiling=6, admission=False, unproxied=("a.bst",)
    )
    dead = _reused_whole(harness, "b.bst", 2)
    harness.tick("broker")
    harness.nondumpable.add(harness.sandboxes["b.bst"].init)
    _reuse_and_release(harness, dead, "b.bst", granter="broker")
    assert harness.refund.get(dead.unit, 0) == 0
    harness.nondumpable.clear()
    harness.exit_sandbox("b.bst")
    for _ in range(jobserver_harness.DRAIN_POLLS):
        harness.tick("broker")
    harness.stop()
    assert harness.count(harness.vault) == harness.controller.pool
    assert harness.final_rows()[-1]["balanced"] is True
