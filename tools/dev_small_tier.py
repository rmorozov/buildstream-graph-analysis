#!/usr/bin/env python3
"""UX-2757: does the small tier still fit the daily run's hang bound?

The bound catches a hang only while an ordinary run ends well under it,
and a new test file joins the small tier by default. This sums the
tier's seconds on CI's own record and exits 1 past half the bound,
naming the files whose seconds are the large tier's.

    python tools/dev_records.py fetch && python tools/dev_small_tier.py

Record seconds are `-n auto`'s, a little above one process's.
"""

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO), str(REPO / "tests")]

import tiers

from tools import dev_records


def small_tier(seconds):
    """`{file: seconds}` for the recorded files no list names and the tree still has."""
    listed = {*tiers.LARGE, *tiers.MEDIUM}
    return {name: s for name, s in seconds.items() if name not in listed and (REPO / name).is_file()}


def verdict(seconds, bound=tiers.SMALL_TIER_BACKSTOP_1P_S):
    """`(fits, lines)`: whether the tier's sum is at most half `bound`, and what to print."""
    total = sum(seconds.values())
    fits = total <= bound / 2
    lines = [
        f"small tier: {len(seconds)} files, {total:.0f}s on CI's record; half the {bound:.0f}s bound is {bound / 2:.0f}s"
    ]
    if not fits:
        lines.append("move what outgrew it to LARGE or MEDIUM in tests/tiers.py, timed alone:")
        slow = sorted(((s, name) for name, s in seconds.items() if s >= tiers.LARGE_FLOOR_S), reverse=True)
        lines += [f"  {s:7.1f}s  {name}" for s, name in slow]
    return fits, lines


def main():
    recorded = json.loads(dev_records.load("tests/ci_reference.json"))["files"]
    fits, lines = verdict(small_tier(recorded))
    print("\n".join(lines))
    return 0 if fits else 1


if __name__ == "__main__":
    raise SystemExit(main())
