"""UX-1723: `PoolController.stop`'s last audit could not read the ledger, so no holder in it was judged; the final
row's own read may not then book a dead holder as live - the books are unknown (`_UNTAILED`), never balanced.
"""

import os

import pytest

from tests.jobserver_harness import Harness
from tools.jobserver import _io


def _killed_holder_then_stop(tmp_path, monkeypatch, fail):
    """`fail`: None, "EIO" at the stop audit's ledger open, or "ENOENT" - the ledger moved away for that open alone."""
    harness = Harness(tmp_path, monkeypatch, solo=True, ceiling=10, admission=False)
    client = harness.spawn()
    harness.take(client, 1)
    harness.acquire(client)
    harness.kill(client)
    opens, away = [], f"{harness.ledger}.away"

    def at_the_stop_audits_open(actor):
        if actor.site == "open" and actor.inside("_HolderTail.refresh"):
            opens.append(actor.inside("PoolController.audit_leaks"))
            if fail == "ENOENT" and len(opens) == 1:
                os.rename(harness.ledger, away)  # the audit's open finds no ledger
            elif fail == "ENOENT" and len(opens) == 2:
                os.rename(away, harness.ledger)  # the final row's finds it back, its holder unjudged
            return "EIO" if len(opens) == 1 and fail == "EIO" else None
        return None

    harness.stop(fault=at_the_stop_audits_open)
    assert opens[0], "the first ledger open at stop is its audit's"
    assert fail != "ENOENT" or not opens[1], "the ledger is back for the final row's open"
    return harness


@pytest.mark.parametrize("fail", ["EIO", "ENOENT"])
def test_a_stop_audit_that_could_not_open_the_ledger_leaves_the_controllers_books_unknown(tmp_path, monkeypatch, fail):
    harness = _killed_holder_then_stop(tmp_path, monkeypatch, fail)
    assert [(row["balanced"], row["unknown"]) for row in harness.final_rows()] == [(None, _io._UNTAILED)]
    assert harness.violations == []


def test_a_stop_audit_that_read_the_ledger_refunds_the_dead_holder_and_balances(tmp_path, monkeypatch):
    harness = _killed_holder_then_stop(tmp_path, monkeypatch, fail=None)
    assert [(row["balanced"], row["unknown"]) for row in harness.final_rows()] == [(True, None)]
    assert harness.violations == []
