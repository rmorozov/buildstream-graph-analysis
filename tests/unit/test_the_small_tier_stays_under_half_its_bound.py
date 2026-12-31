"""UX-2757: the daily run says the small tier has outgrown its hang bound before the bound does.

The tier grew from 1036 s to past its 3600 s bound in three weeks, a
file at a time, and only the killed run said so.
"""

import pathlib
import sys

import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO), str(REPO / "tests")]

import tiers

from tools import dev_small_tier


def test_a_tier_past_half_the_bound_names_its_slowest_files():
    seconds = {"tests/unit/test_slow.py": 65.455, "tests/unit/test_quick.py": 0.5}
    seconds |= {f"tests/unit/test_{n}.py": 0.5 + n / 1000 for n in range(1, 10)}
    assert dev_small_tier.verdict(seconds, bound=141.0)[0]
    fits, lines = dev_small_tier.verdict(seconds, bound=140.0)
    assert not fits
    assert any("test_slow.py" in line for line in lines) and not any("test_quick.py" in line for line in lines)


def test_only_files_the_default_tier_runs_are_summed():
    here = pathlib.Path(__file__).resolve().relative_to(REPO).as_posix()
    recorded = {here: 2.0, tiers.LARGE[0]: 50.0, tiers.MEDIUM[0]: 5.0, "tests/unit/test_removed.py": 9.0}
    assert dev_small_tier.small_tier(recorded) == {here: 2.0}


def test_the_daily_workflow_asks():
    jobs = yaml.safe_load((REPO / ".github/workflows/timing.yml").read_text(encoding="utf-8"))["jobs"]
    asking = [s for s in jobs["timing"]["steps"] if str(s.get("run", "")).strip() == "python tools/dev_small_tier.py"]
    assert len(asking) == 1 and asking[0].get("if") == "always()" and not asking[0].get("continue-on-error")
