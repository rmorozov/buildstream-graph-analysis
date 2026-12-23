"""UX-2731: the seeded walk stops moving, and each dead holder's token is home but for the residuals a row names."""

import collections

import pytest

from tests import jobserver_harness as harness
from tools.jobserver import broker, controller

#: `python3 -m tests.jobserver_harness 0 2001 --quiet` walks the row's whole range.
_SEEDS = range(80)


def _walked(tmp_path, seed):
    with pytest.MonkeyPatch.context() as patch:
        return harness.walk(tmp_path / str(seed), patch, seed, quiet=True)


@pytest.mark.parametrize("part", range(4))
def test_every_dead_holders_token_is_home_or_waits_for_a_named_reason(part, tmp_path):
    counts = collections.Counter()
    for seed in _SEEDS[part::4]:
        counts.update(_walked(tmp_path, seed).quiet)
    named = {"owed"} | {why for why in counts if why.startswith("UX-")}
    assert set(counts) == named
    assert counts["owed"] >= 20, counts  # the tokens no residual excuses: what this walk can red on
    assert counts["owed"] > sum(counts.values()) / 6, counts  # UX-2613: a cut excuses more, 21% owed at least


@pytest.mark.parametrize("seed", [478, 636, 1286])  # 478 its element runs again; the others a decisions restart
def test_an_untagged_hold_closed_for_a_later_exit_waits_by_name(seed, tmp_path):
    """UX-1832: the audit closes it unpaid, its element having exited once; the next exit, or the stop, pays."""
    counts = _walked(tmp_path, seed).quiet
    assert any(why.startswith("UX-1832") for why in counts), counts


@pytest.mark.parametrize(
    "owner, name, broken, seed",
    [
        (broker.Broker, "_pay_dead", lambda *_: False, 102),
        (broker.Broker, "_expire", lambda *_: None, 6),
        (broker.Broker, "_stale", lambda *_: False, 180),
        (controller.PoolController, "audit_leaks", lambda *_, **__: [], 4),
    ],
)
def test_a_broken_refund_reds_a_named_seed(owner, name, broken, seed, tmp_path, monkeypatch):
    monkeypatch.setattr(owner, name, broken)
    with pytest.raises(harness.Violation, match="never came home"):
        _walked(tmp_path, seed)
