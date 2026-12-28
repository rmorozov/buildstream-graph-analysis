"""UX-3424: how often five gate rules fail a build, by what the host and the change did, on random pairs.

`total`: the total alone. `median`: the median of the unchanged elements where all moved one way (round 298's switch).
`ratio`: their summed time. `high`: the high end of its range. `both`: the ratio over the threshold and the high end over
1%, what `bga compare` does. `known`: the total with the host's true speed taken out, which no gate can know.
Run from the repository: PYTHONPATH=. python3 docs/audits/data/round-306/gate_power.py TRIALS NOISE
"""

import collections
import random
import statistics
import sys

from bga import compare, shift

MIXES = {
    "30+5, ~15 s": (30, 5, 2.7),
    "60+5, ~3 s": (60, 5, 1.0),
    "290+10, ~15 s": (290, 10, 2.7),
    "6+5, ~15 s": (6, 5, 2.7),
}


def wall(times):
    free = [0] * 4
    for took in times:
        free[free.index(min(free))] += took
    return max(free)


def read(us, rng):
    return int(us / 1e6 + rng.random()) * 1_000_000 + rng.randrange(20) * 1000


def over(before, after, ratio, pct):
    return after / ratio - before >= before * pct / 100


def median(rows):
    ratios = [r["candidate_us"] / r["baseline_us"] for r in rows if r["same_key"] and r["baseline_us"] >= 1e6]
    one_way = max(sum(x > 1 for x in ratios), sum(x < 1 for x in ratios)) >= 0.9 * len(ratios)
    return statistics.median(ratios) if one_way and abs(statistics.median(ratios) - 1) >= 0.01 else 1


def fails(rng, kept, changed, middle, host, planted, noise):
    true = [max(0.3, rng.lognormvariate(middle, 1.0)) * 1e6 for _ in range(kept + changed)]
    order = rng.sample(range(kept + changed), kept + changed)
    before = [read(us * max(0.3, rng.gauss(1, noise)), rng) for us in true]
    grew = [host * max(0.3, rng.gauss(1, noise)) * (1 + planted * (i >= kept)) for i in range(kept + changed)]
    after = [read(us * by, rng) for us, by in zip(true, grew)]
    rows = [
        {"presence": "both", "baseline_us": b, "candidate_us": c, "same_key": i < kept}
        for i, (b, c) in enumerate(zip(before, after))
    ]
    got = shift.decide("proven", rows, False, None, compare.DEFAULT_BAND_K)
    ratio, high = got["ratio"] or 1, got["ratio_high"] or 1
    pair = wall([before[i] for i in order]), wall([after[i] for i in order])
    for pct in (1, 5):
        yield pct, "total", over(*pair, 1, pct)
        yield pct, "median", over(*pair, median(rows), pct)
        yield pct, "ratio", over(*pair, ratio, pct)
        yield pct, "high", over(*pair, high, pct)
        yield pct, "both", over(*pair, ratio, pct) and over(*pair, high, 1)
        yield pct, "known", over(*pair, host, pct)


def main(trials, noise):
    for name, (kept, changed, middle) in MIXES.items():
        for host in (1.0, 1.15):
            for planted in (0, 0.25, 0.5):
                seen = collections.Counter()
                for seed in range(trials):
                    for pct, rule, failed in fails(random.Random(seed), kept, changed, middle, host, planted, noise):
                        seen[pct, rule] += failed
                for pct in (1, 5):
                    said = ", ".join(f"{rule} {n * 100 / trials:.0f}" for (p, rule), n in seen.items() if p == pct)
                    print(f"{name}, host x{host}, change +{planted:.0%}, threshold {pct}%: {said}")


if __name__ == "__main__":
    main(int(sys.argv[1]), float(sys.argv[2]))
