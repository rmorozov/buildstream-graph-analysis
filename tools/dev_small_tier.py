#!/usr/bin/env python3
"""UX-2757: does the small tier still fit the daily run's hang bound?

The bound catches a hang only while an ordinary run ends well under it.
A file of `RECORD_FLOOR_S` and more leaves the tier (`UX-4641`), so small
ones grow it: exits 1 past half the bound, naming the slowest.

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

NAMED = 10


def small_tier(seconds):
    """`{file: seconds}` for the recorded files the tier runs and the tree still has."""
    return {n: s for n, s in seconds.items() if tiers.tier_of(n, seconds) == "small" and (REPO / n).is_file()}


def verdict(seconds, bound=tiers.SMALL_TIER_BACKSTOP_1P_S):
    """`(fits, lines)`: whether the tier's sum is at most half `bound`, and what to print."""
    total = sum(seconds.values())
    fits = total <= bound / 2
    lines = [
        f"small tier: {len(seconds)} files, {total:.0f}s on CI's record; half the {bound:.0f}s bound is {bound / 2:.0f}s"
    ]
    if not fits:
        lines.append(f"lower RECORD_FLOOR_S in tests/tiers.py from {tiers.RECORD_FLOOR_S:g}s; the slowest files:")
        slow = sorted(((s, name) for name, s in seconds.items()), reverse=True)[:NAMED]
        lines += [f"  {s:7.1f}s  {name}" for s, name in slow]
    return fits, lines


def main():
    recorded = json.loads(dev_records.load("tests/ci_reference.json"))["files"]
    fits, lines = verdict(small_tier(recorded))
    print("\n".join(lines))
    return 0 if fits else 1


if __name__ == "__main__":
    raise SystemExit(main())
