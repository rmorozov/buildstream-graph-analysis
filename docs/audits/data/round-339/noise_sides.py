"""UX-4008: how many of 500 unchanged elements read as moved, by the earlier release's noise alone and by both, and how often +10% is found.

noise_sides.py        (run from the repository; no store is read)
"""

import os
import random
import statistics
import sys

sys.path.insert(0, os.getcwd())
from bga.compare import classify_against_band, compute_band, widen_band


def outside(before, after):
    median = statistics.median(before)
    verdict = classify_against_band(statistics.median(after), widen_band(compute_band(before), median))
    return verdict not in ("no_significant_change", "within_observed_range")


rng, runs = random.Random(1), 2000
print("nights spread | of 500 unchanged: earlier alone, both | +10% found: earlier alone, both")
for nights in (3, 5, 10):
    for spread in (0.01, 0.03, 0.08):
        seen = {(gain, rule): 0 for gain in (1, 1.1) for rule in ("earlier", "both")}
        for _ in range(runs):
            before = [100e6 * rng.gauss(1, spread) for _ in range(nights)]
            after = [100e6 * rng.gauss(1, spread) for _ in range(nights)]
            for gain in (1, 1.1):
                then = [us * gain for us in after]
                earlier = outside(before, then)
                seen[gain, "earlier"] += earlier
                seen[gain, "both"] += earlier and outside(then, before)
        wrong = [seen[1, rule] * 500 / runs for rule in ("earlier", "both")]
        found = [seen[1.1, rule] / runs for rule in ("earlier", "both")]
        print(f"{nights:6} {spread:6.0%} | {wrong[0]:14.1f} {wrong[1]:12.1f} | {found[0]:14.0%} {found[1]:9.0%}")
