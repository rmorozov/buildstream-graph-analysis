"""A pool whose clients are all plain make writes no acquire row: C3 reads the vault at close, never `unjudged` (UX-2335)."""

import pytest

from tools.vcpu import checks

MAKE_ONLY = [{"event": "control", "action": "add", "pool": 5}, {"event": "final", "vault": 5, "balanced": True}]


@pytest.mark.parametrize("arm", ["auto", "patched", "fixed"])
def test_every_token_home_reads_pass_from_the_vault_plane(arm):
    out = checks.c3(MAKE_ONLY, arm, seed=4, vault_close=5)
    assert out["verdict"] == "pass" and out["plane"].startswith("vault at close") and out["acquire_rows"] == 0


def test_a_planted_lost_token_reds_it():
    out = checks.c3(MAKE_ONLY, "auto", seed=4, vault_close=4)
    assert out["verdict"] == "fail" and out["findings"] == ["1 tokens held at close by clients that write no rows"]


def test_a_vault_over_the_pool_is_a_minted_token_and_fails():
    assert checks.c3(MAKE_ONLY, "auto", seed=4, vault_close=6)["verdict"] == "fail"


def test_no_vault_reading_and_no_seed_stay_unjudged_and_say_why():
    unread = checks.c3([{"event": "control", "action": "add", "pool": 5}], "auto", seed=4)
    assert unread["verdict"] == "unjudged" and "vault" in unread["why"]
    assert checks.c3(MAKE_ONLY, "auto", seed=None, vault_close=5)["verdict"] == "unjudged"


def test_acquire_rows_still_pair_per_holder_and_the_vault_does_not_overrule_them():
    rows = [{"event": "acquire", "tokens": 1, "pid": 9, "start": 3, "tool": "ld", "element": "e"}]
    out = checks.c3(rows + MAKE_ONLY, "auto", seed=4, vault_close=5)
    assert out["verdict"] == "fail" and "plane" not in out and "holds 1 unreleased" in out["findings"][0]
