"""`UX-2692`: `push-check` runs the selection inside a budget of CI's own file-seconds.

The diff's own tests and the census run whatever they cost; what is left is named, not silent; a
shared-harness path selects what names it, then the suite's cheapest files. `UX-4200`: the rest join by how few
other files name the changed path they name, per second, after the files that reddened pull requests before.
"""

import pathlib
import re
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))

import dev_push_tests
import dev_shard

U = "tests/unit/"


@pytest.fixture
def selection(monkeypatch):
    why = {"changed.py": ["changed"], "census.py": ["census"], "big.py": ["x"], "mid.py": ["x"], "small.py": ["map"]}
    costs = {"changed.py": 500, "census.py": 100, "big.py": 90, "mid.py": 30, "small.py": 5}
    monkeypatch.setattr(dev_push_tests.dev_touching, "select", lambda changed: (sorted(why), why))
    monkeypatch.setattr(dev_shard, "seconds", lambda: costs)
    monkeypatch.setattr(dev_push_tests, "REPEAT_REDS", ())


@pytest.mark.parametrize(
    "budget, left",
    [(0, {"big.py", "mid.py", "small.py"}), (640, {"big.py"}), (606, {"big.py", "mid.py"}), (1000, set())],
)
def test_the_diffs_tests_and_the_census_always_run_and_the_rest_fill_the_budget(selection, budget, left):
    kept, out = dev_push_tests.within(["x"], budget)
    assert set(out) == left and {"changed.py", "census.py"} <= set(kept)
    assert not set(kept) & left


def test_a_shared_harness_path_runs_what_names_it_then_fills_the_budget_with_the_cheapest(monkeypatch):
    files, budget = dev_shard.test_files(), 1200
    spread = {
        name: 1 + at * 37 % 101 / 10 for at, name in enumerate(files)
    }  # CI's record is absent in a fresh checkout
    monkeypatch.setattr(dev_shard, "seconds", lambda: spread)
    monkeypatch.setattr(dev_push_tests, "REPEAT_REDS", ())
    kept, left = dev_push_tests.within(["tests/tiers.py"], budget)
    assert sorted([*kept, *left]) == files
    named = dev_push_tests._naming(["tests/tiers.py"])
    assert U + "test_the_tiers_are_a_partition.py" in named & set(kept)
    spent = sum(dev_push_tests.seconds_of(kept).values())
    assert spent <= budget < spent + min(left.values())
    selected, _ = dev_push_tests.dev_touching.select([])
    fill, costs = set(kept) - named - set(selected), dev_push_tests.seconds_of(files)
    dearest = max(costs[f] for f in fill)
    assert len(fill) > 100 and all(costs[f] >= dearest for f in set(left) - named)


def test_a_few_seconds_that_guard_a_changed_file_run_before_the_cheap_files_that_mention_a_wide_one(monkeypatch):
    """PR 598's shape: a schema module that 60 files name, a page that 2 name, and a guard CI reddens again and again."""
    wide = {f"wide_{n}.py": ["bga/schemas.py"] for n in range(60)}
    why = {**wide, "page.py": ["docs/page.md", "bga/schemas.py"], "slow_page.py": ["docs/page.md"]}
    costs = {**dict.fromkeys(wide, 1), "page.py": 4, "slow_page.py": 200}
    monkeypatch.setattr(dev_push_tests.dev_touching, "select", lambda changed: (sorted(why), why))
    monkeypatch.setattr(dev_shard, "seconds", lambda: costs)
    monkeypatch.setattr(dev_push_tests, "REPEAT_REDS", (U + "test_a_push_waits_a_bounded_time_for_its_selection.py",))
    costs[dev_push_tests.REPEAT_REDS[0]] = 6
    kept, left = dev_push_tests.within(["bga/schemas.py", "docs/page.md"], 20)
    assert {"page.py", *dev_push_tests.REPEAT_REDS} < set(kept)
    assert "slow_page.py" in left and sum(costs[f] for f in kept) == 20
    kept, left = dev_push_tests.within(["bga/schemas.py", "docs/page.md"], 210)
    assert set(left) == {"slow_page.py"}, "200 s of one guard displace 60 files of a second each"


def test_the_files_that_reddened_before_are_files_of_the_suite():
    """A renamed file would leave the list without a word."""
    assert dev_push_tests.REPEAT_REDS and set(dev_push_tests.REPEAT_REDS) <= set(dev_shard.test_files())


def test_a_harness_path_beside_a_module_keeps_the_modules_tests():
    alone, _ = dev_push_tests.within(["tools/dev_new_tests.py"], 10**6)
    beside, _ = dev_push_tests.within(["tools/dev_new_tests.py", "Makefile"], 10**6)
    assert set(alone) < set(beside)


def test_what_is_left_is_named_with_its_cost():
    line = dev_push_tests.left_line({U + "test_a.py": 500.0, U + "test_b.py": 20.0})
    assert "2 file(s), 520s" in line and "test_a.py" in line and "pull request" in line
    assert "nothing left" in dev_push_tests.left_line({})


def test_the_push_gate_passes_the_budget():
    makefile = (REPO / "Makefile").read_text(encoding="utf-8")
    recipe = re.search(r"^push-check:.*\n((?:\t.*\n)+)", makefile, re.M)[1]
    assert "dev_push_tests.py --base \"$$base\" --budget $(PUSH_BUDGET)" in recipe
    assert re.search(r"^PUSH_BUDGET \?= \d+$", makefile, re.M)
