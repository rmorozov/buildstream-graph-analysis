"""UX-3415: how often `compare` gives a direction, on random pairs whose change is known.

Five unchanged elements, two re-keyed ones, whole-second times, four builders. Run from the tree under test:
PYTHONPATH=. python3 docs/audits/data/round-298/compare_rates.py TRIALS 2>/dev/null
"""

import collections
import json
import pathlib
import random
import sys
import tempfile

from bga.compare import compare_runs

CONTEXT = json.loads(pathlib.Path("tests/fixtures/macro_micro/run/run-context.json").read_text())
KEPT, CHANGED = [f"kept{i}.bst" for i in range(5)], ["new0.bst", "new1.bst"]
CASES = {"unchanged": (1.0, 0.0), "host +15%": (1.15, 0.0), "+25%": (1.0, 0.25), "-25%": (1.0, -0.25)}


def write(folder, durations, change):
    folder.mkdir(parents=True, exist_ok=True)
    keys = {u: ("b" if change and u in CHANGED else "a") + u for u in durations}
    elements = [
        {"uid": u, "cache_key": keys[u], "requested_target": True, "max_jobs": 4, "element_kind": "manual"}
        for u in keys
    ]
    free, spans = [1_798_104_587_156_000] * 4, []
    for uid, took in durations.items():
        slot = free.index(min(free))
        task = {"task_key": f"{uid}|BUILD|BUILD|0", "ts_us": free[slot], "dur_us": took, "status": "SUCCESS"}
        spans.append({**task, "resources": ["PROCESS"], "primary_resource": "PROCESS"})
        free[slot] += took
    context = {**CONTEXT, "max_jobs": 4, "native_max_jobs": 4, "run_identity": {"run_identity_hash": folder.name}}
    context.pop("wall_clock", None)
    ident = {"run_identity_hash": folder.name}
    (folder / "graph.json").write_text(json.dumps({"elements": elements, "dependencies": [], **ident}))
    (folder / "trace.json").write_text(json.dumps({"spans": spans, "phases": [], **ident}))
    (folder / "run-context.json").write_text(json.dumps(context))
    return folder


def seconds(us, rng):
    return int(us / 1e6 + rng.random()) * 1_000_000 + rng.randrange(20) * 1000


def main(trials):
    for low, high in ((5, 15), (60, 180), (1, 120)):
        for case, (host, delta) in CASES.items():
            said = collections.Counter()
            for trial in range(trials):
                rng = random.Random(trial)
                true = {u: rng.uniform(low, high) * 1e6 for u in KEPT + CHANGED}
                before = {u: seconds(us * rng.gauss(1, 0.02), rng) for u, us in true.items()}
                after = {
                    u: seconds(us * host * rng.gauss(1, 0.02) * (1 + delta * (u in CHANGED)), rng)
                    for u, us in true.items()
                }
                with tempfile.TemporaryDirectory() as root:
                    pair = write(pathlib.Path(root) / "a", before, False), write(pathlib.Path(root) / "b", after, True)
                    said[compare_runs(*pair).verdict_kind] += 1
            print(f"{low}-{high} s, {case}: " + ", ".join(f"{kind} {n}" for kind, n in sorted(said.items())))


if __name__ == "__main__":
    main(int(sys.argv[1]))
