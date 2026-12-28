"""UX-4021: `prune` keeps the last run of each class, host and kind, for as long as somebody may build it again.

Age and count spare it; a size budget takes it after everything else that it may take.
"""

import os
import random
import time

import pytest

from bga import run_store
from tests.unit.test_a_capture_is_in_use_until_its_command_ends import QUEUES, _of, _record, _run
from tools import bga_snapshot

DAY = 86400
REVIEW, NIGHT = _of(), _of("night", kind="full")
KEPT = "what the next build of its class, kind and host would be judged by"


@pytest.fixture
def store(tmp_path):
    """`store(age_in_days, context)` plants a run of 100 kB that was captured then."""

    def plant(age, context, size=100_000):
        stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(time.time() - age * DAY))
        run = _record(_run(str(tmp_path), stamp), context)
        with open(os.path.join(run, "payload"), "wb") as handle:
            handle.write(b"x" * size)
        return run

    plant.project = str(tmp_path)
    return plant


def _prune(store, keep=None, older_than=None, dry_run=False, max_store=None):
    return bga_snapshot._prune(store.project, keep, older_than, dry_run, max_store)


@pytest.mark.parametrize("other", [NIGHT, _of("night"), _of(host="b"), _of(kind="full")])
def test_the_next_build_of_another_sort_keeps_its_baseline(store, capsys, other):
    older, mine = store(5, REVIEW), store(4, REVIEW)
    newer = [store(3, other), store(2, other)]
    candidate = _record(_run(os.path.join(store.project, "elsewhere"), "29990101T000000Z"), REVIEW)

    _prune(store, keep=2)

    assert run_store.list_runs(store.project) == [mine, *newer] and not os.path.isdir(older)
    assert bga_snapshot._baseline_for(candidate, run_store.list_runs(store.project))[0] == mine
    assert f"kept {os.path.basename(mine)} - {KEPT}" in capsys.readouterr().out


@pytest.mark.parametrize(
    "rule, stays", [({"keep": 2}, 29), ({"keep": 2, "older_than": 60}, 59), ({"older_than": 7}, 6)]
)
def test_a_class_nobody_builds_any_more_goes(store, rule, stays):
    left = store(stays + 2, REVIEW)
    store(1, NIGHT), store(0.5, NIGHT)
    _prune(store, **rule)
    assert not os.path.isdir(left)

    last = store(stays, REVIEW)
    _prune(store, **rule)
    assert os.path.isdir(last)


def test_a_failed_run_is_not_what_a_build_is_judged_by(store):
    finished, failed = store(5, REVIEW), store(4, _of(failed_elements=["a.bst"]))
    store(3, NIGHT), store(2, NIGHT)
    _prune(store, keep=2)
    assert os.path.isdir(finished) and not os.path.isdir(failed)


@pytest.mark.parametrize("room, left", [(420_000, "abcd"), (320_000, "acd"), (220_000, "cd")])
def test_a_budget_takes_it_last(store, capsys, room, left):
    """a is another class's last, b and c and d the night's: b goes before a, though a is older."""
    runs = dict(zip("abcd", (store(age, sort) for age, sort in ((9, REVIEW), (5, NIGHT), (3, NIGHT), (2, NIGHT)))))

    _prune(store, max_store=room)

    assert [name for name, run in runs.items() if os.path.isdir(run)] == list(left)
    assert (KEPT in capsys.readouterr().out) is (left == "acd"), "said only of a run that would have gone"


@pytest.mark.parametrize("keep, room, left", [(None, 620_000, "abcde"), (4, 520_000, "bcde"), (None, 420_000, "bcde")])
def test_a_large_one_that_goes_costs_no_other_run(store, keep, room, left):
    large = store(9, REVIEW, 900_000)
    runs = dict(zip("abcde", (store(age, NIGHT) for age in (6, 5, 4, 3, 2))))
    _prune(store, keep=keep, max_store=room)
    assert not os.path.isdir(large)
    assert [name for name, run in runs.items() if os.path.isdir(run)] == list(left)


@pytest.mark.parametrize("seed", range(20))
def test_a_budget_takes_no_run_that_fits(store, seed):
    """Any sizes: what went would not fit beside what stayed, a class's last run not even beside the other last ones."""
    rng = random.Random(seed)
    sorts = [_of("review"), _of("night"), _of("weekly"), _of("release")]
    planted = [(store(20 - n, rng.choice(sorts), rng.randrange(1, 10) * 100_000)) for n in range(9)]
    size = {run: run_store.snapshot_size_bytes(run) for run in planted}
    budget = rng.randrange(10, 40) * 100_000
    protected, judges = bga_snapshot._protected(store.project), bga_snapshot._judged_by(store.project, None)

    _prune(store, max_store=budget)

    left = run_store.list_runs(store.project)
    gone = [run for run in planted if run not in left]
    room = budget - sum(size[run] for run in left)
    assert room >= 0 or set(left) == protected
    assert all(size[run] > room for run in gone)
    first = budget - sum(size[run] for run in left if run in protected | judges)
    assert all(size[run] > first for run in gone if run in judges)


def test_a_dry_run_says_the_same_and_deletes_nothing(store, capsys):
    runs = [store(5, REVIEW), store(4, NIGHT), store(3, NIGHT), store(2, NIGHT)]
    _prune(store, keep=2, dry_run=True)
    out = capsys.readouterr().out
    assert run_store.list_runs(store.project) == runs
    assert f"would delete {os.path.basename(runs[1])}" in out and f"kept {os.path.basename(runs[0])} - {KEPT}" in out


@pytest.mark.parametrize("seed", range(12))
def test_whatever_is_built_next_its_baseline_is_kept(store, seed):
    """Any store of the last days, any next build: the answer before the prune is the answer after it."""
    rng = random.Random(seed)

    def any_build():
        failed = {"failed_elements": ["a.bst"]} if rng.random() < 0.2 else {}
        return _of(
            rng.choice(["review", "night", None]), rng.choice(["a", "b", None]), rng.choice(list(QUEUES)), **failed
        )

    stored = [store(20 - n, any_build()) for n in range(18)]
    elsewhere = os.path.join(store.project, "elsewhere")
    candidates = [_record(_run(elsewhere, f"29990102T0000{n:02d}Z"), any_build()) for n in range(20)]
    before = [bga_snapshot._baseline_for(candidate, stored)[0] for candidate in candidates]

    _prune(store, keep=2)

    left = run_store.list_runs(store.project)
    assert [bga_snapshot._baseline_for(candidate, left)[0] for candidate in candidates] == before
    assert len(left) < len(stored)
