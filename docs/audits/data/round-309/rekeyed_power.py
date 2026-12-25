"""UX-3425: how often the re-keyed elements, judged by themselves, are named, and what that adds to the gate, on random pairs.

`named`: the share of pairs where the re-keyed sum is called slower or faster, by how that sum's own noise is priced: `time`
grows with an element's time, `root` with its root, `taken` is `shift.rekeyed`, the wider of both widened by n/(n-1).
`gate`: the share that fails at a threshold. `total`: the total alone. `range`: round 306, the total at the ratio and over 1% at
the range's high end. `now`: that, or the total at the ratio where the re-keyed elements, named slower, made half of its movement
by the recorded schedule. `summed`: the same by their summed time. `known`: the host's true
speed taken out, which no gate can know. Noise is `normal`; `heavy`, Student's t on 3 degrees; or `jitter`, half a second more.
Run from the repository: PYTHONPATH=. python3 docs/audits/data/round-309/rekeyed_power.py TRIALS [part of a mix's name]
"""

import collections
import math
import random
import sys
from types import SimpleNamespace

from bga import compare, shift
from bga.ingest.models import NormalizedTask, TaskKey, TaskKind

K = compare.DEFAULT_BAND_K
#: Elements unchanged and re-keyed, and the log-normal's middle.
MIXES = {
    "30+5, ~15 s": (30, 5, 2.7),
    "60+5, ~3 s": (60, 5, 1.0),
    "290+10, ~15 s": (290, 10, 2.7),
    "6+5, ~15 s": (6, 5, 2.7),
    "5+30, ~15 s": (5, 30, 2.7),
}
NOISES = (("normal", 0.02), ("heavy", 0.02), ("normal", 0.05), ("heavy", 0.05), ("jitter", 0.02))


def wall(times):
    free = [0] * 4
    for took in times:
        free[free.index(min(free))] += took
    return max(free)


def run(times):
    """What `compare` reads of a run: one task an element, in dispatch order, on four builders."""
    tasks, free = [], [0] * 4
    for uid, us in times:
        lane = free.index(min(free))
        tasks.append(NormalizedTask(TaskKey(uid, TaskKind.BUILD, "BUILD"), 0, free[lane], free[lane] + us))
        free[lane] += us
    return SimpleNamespace(recorded=(tasks, {"PROCESS": 4}))


def read(us, rng):
    return int(us / 1e6 + rng.random()) * 1_000_000 + rng.randrange(20) * 1000


def wobble(us, kind, width, rng):
    if kind == "heavy":
        t = rng.gauss(0, 1) / math.sqrt(rng.gammavariate(1.5, 2) / 3)
        return us * max(0.3, 1 + width * t)
    took = us * max(0.3, rng.gauss(1, width))
    # `jitter`: half a second either way whatever the element's length.
    return max(0.2e6, took + rng.gauss(0, 0.5e6)) if kind == "jitter" else took


def named(kept, changed, model):
    if model == "taken":
        return {"slower": 1, "faster": -1}.get(shift.rekeyed(kept, changed, K)["moved"], 0)
    ratio, sigma = shift._spread(kept)
    before = sum(b["baseline_us"] for b in changed)
    off = sum(b["candidate_us"] for b in changed) - ratio * before
    own = sum((r["candidate_us"] - ratio * r["baseline_us"]) ** 2 for r in kept) * len(kept) / (len(kept) - 1)
    power = 2 if model == "time" else 1
    own *= sum(r["baseline_us"] ** power for r in changed) / sum(r["baseline_us"] ** power for r in kept)
    noise = K * math.hypot(math.sqrt(own), sigma * before)
    return (off > noise) - (off < -noise)


def over(before, after, ratio, pct):
    return after / ratio - before >= before * pct / 100


def pair(rng, mix, host, planted, noise):
    kept, changed, middle = mix
    n = kept + changed
    true = [max(0.3, rng.lognormvariate(middle, 1.0)) * 1e6 for _ in range(n)]
    order = rng.sample(range(n), n)
    before = [read(wobble(us, *noise, rng), rng) for us in true]
    after = [read(host * wobble(us, *noise, rng) * (1 + planted * (i >= kept)), rng) for i, us in enumerate(true)]
    rows = [
        {"uid": i, "presence": "both", "baseline_us": b, "candidate_us": c, "same_key": i < kept, "new_key": i >= kept}
        for i, (b, c) in enumerate(zip(before, after))
    ]
    timed = [r for r in shift._timed(rows) if r["candidate_us"] > 0]
    groups = [r for r in timed if r["same_key"]], [r for r in timed if not r["same_key"]]
    walls = wall([before[i] for i in order]), wall([after[i] for i in order])
    return rows, groups, walls, compare._wall_of(*(run([(i, side[i]) for i in order]) for side in (before, after)))


def main(trials, only=""):
    for name, mix in MIXES.items():
        if only not in name:
            continue
        for noise in NOISES:
            for host in (1.0, 1.15):
                for planted in (0, 0.1, 0.25):
                    seen = collections.Counter()
                    for seed in range(trials):
                        rows, (kept, changed), walls, replay = pair(random.Random(seed), mix, host, planted, noise)
                        if len(kept) < shift.MIN_N or not changed:
                            continue
                        said = {m: named(kept, changed, m) for m in ("time", "root", "taken")}
                        for m, way in said.items():
                            seen["named", m] += way != 0
                        got = shift.on_the_wall(shift.decide(None, rows, False, None, K), rows, replay)
                        ratio, high = got["ratio"] or 1, got["ratio_high"] or 1
                        for pct in (1, 5):
                            gate, ranged = f"gate at {pct}%", over(*walls, ratio, pct) and over(*walls, high, 1)
                            seen[gate, "total"] += over(*walls, 1, pct)
                            seen[gate, "range"] += ranged
                            seen[gate, "now"] += ranged or (
                                over(*walls, ratio, pct) and compare._rekeyed_settle("regressed", got, *walls)
                            )
                            seen[gate, "summed"] += ranged or (over(*walls, ratio, pct) and said["taken"] > 0)
                            seen[gate, "known"] += over(*walls, host, pct)
                    line = "; ".join(
                        f"{k} " + ", ".join(f"{m} {c * 100 / trials:.0f}" for (g, m), c in seen.items() if g == k)
                        for k in ("named", "gate at 1%", "gate at 5%")
                    )
                    print(f"{name}, {noise[0]} {noise[1]:.0%}, host x{host}, change +{planted:.0%}: {line}")


if __name__ == "__main__":
    main(int(sys.argv[1]), *sys.argv[2:3])
