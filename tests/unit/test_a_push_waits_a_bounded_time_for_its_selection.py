"""`UX-2692`: `push-check` runs the selection inside a budget of CI's own file-seconds.

The diff's own tests and the census run whatever they cost; the rest join cheapest first and what is left is
named, not silent; a shared-harness path no longer selects the suite there, and still does without a budget.
"""

import pathlib
import re
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))

import dev_touching

U = "tests/unit/"


@pytest.fixture
def selection(monkeypatch):
    why = {"changed.py": ["changed"], "census.py": ["census"], "big.py": ["x"], "mid.py": ["x"], "small.py": ["map"]}
    costs = {"changed.py": 500, "census.py": 100, "big.py": 90, "mid.py": 30, "small.py": 5}
    monkeypatch.setattr(dev_touching, "select", lambda changed, harness=True: (sorted(why), why))
    monkeypatch.setattr(dev_touching.dev_shard, "seconds", lambda: costs)


@pytest.mark.parametrize(
    "budget, left",
    [(0, {"big.py", "mid.py", "small.py"}), (640, {"big.py"}), (606, {"big.py", "mid.py"}), (1000, set())],
)
def test_the_diffs_tests_and_the_census_always_run_and_the_rest_fill_the_budget(selection, budget, left):
    kept, _why, deferred = dev_touching.within(["x"], budget)
    assert set(deferred) == left and {"changed.py", "census.py"} <= set(kept)
    assert not set(kept) & left


def test_a_shared_harness_change_is_the_suite_only_without_a_budget():
    whole, _ = dev_touching.select(["tests/conftest.py"])
    kept, _why, deferred = dev_touching.within(["tests/conftest.py"], 1200)
    assert len(whole) == len(dev_touching.test_files())
    assert set(dev_touching.census_set()) <= set(kept)
    assert len(kept) + len(deferred) < len(whole)
    assert sum(dev_touching.cost_of(kept).values()) <= max(
        1200, sum(dev_touching.cost_of(dev_touching.census_set()).values())
    )


def test_what_is_left_is_named_with_its_cost():
    line = dev_touching.deferred_line({U + "test_a.py": 500.0, U + "test_b.py": 20.0})
    assert "2 file(s), 520s" in line and "test_a.py" in line and "pull request" in line
    assert dev_touching.deferred_line({}) == ""


def test_the_push_gate_passes_the_budget():
    makefile = (REPO / "Makefile").read_text(encoding="utf-8")
    recipe = re.search(r"^push-check:.*\n((?:\t.*\n)+)", makefile, re.M)[1]
    assert "dev_touching.py --base \"$$base\" --budget $(PUSH_BUDGET)" in recipe
    assert re.search(r"^PUSH_BUDGET \?= \d+$", makefile, re.M)
