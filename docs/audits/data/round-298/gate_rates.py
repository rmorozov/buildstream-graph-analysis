"""UX-3424: how often a gate fails a build that changed nothing, on a slower host of one class.

Thirty unchanged elements and five re-keyed ones, log-normal times around 15 s, a threshold of 5%.
Run from the tree under test: PYTHONPATH=. python3 docs/audits/data/round-298/gate_rates.py TRIALS 2>/dev/null
"""

import collections
import pathlib
import random
import sys
import tempfile

import compare_rates as rates

from bga.compare import compare_runs, regression_exceeds_threshold

KEPT, CHANGED = [f"kept{i}.bst" for i in range(30)], [f"new{i}.bst" for i in range(5)]


def main(trials):
    rates.CHANGED[:] = CHANGED
    for host in (1.0, 1.15):
        for mode in (None, "proven"):
            said = collections.Counter()
            for trial in range(trials):
                rng = random.Random(trial)
                true = {u: max(1.5, rng.lognormvariate(2.7, 1.0)) * 1e6 for u in KEPT + CHANGED}
                before = {u: rates.seconds(us * rng.gauss(1, 0.02), rng) for u, us in true.items()}
                after = {u: rates.seconds(us * host * rng.gauss(1, 0.02), rng) for u, us in true.items()}
                with tempfile.TemporaryDirectory() as root:
                    folder = pathlib.Path(root)
                    pair = rates.write(folder / "a", before, False), rates.write(folder / "b", after, True)
                    result = compare_runs(*pair, discount_shift=mode)
                    gate = "fails" if regression_exceeds_threshold(result, 5.0) else "passes"
                    said[f"{result.verdict_kind}, gate {gate}"] += 1
            print(f"host x{host}, --discount-shift {mode}: " + "; ".join(f"{k} {n}" for k, n in sorted(said.items())))


if __name__ == "__main__":
    main(int(sys.argv[1]))
