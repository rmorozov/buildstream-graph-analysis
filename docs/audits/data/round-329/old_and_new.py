"""UX-3777: `bga compare` of two checkouts over the same seeded random pairs, and where their answers differ.

python3 old_and_new.py answer CHECKOUT PAIRS OUT.json     (once per checkout)
python3 old_and_new.py differ OLD.json NEW.json
"""

import collections
import json
import logging
import pathlib
import random
import sys
import tempfile

LIMITS = (1, 5, 20)
FIELDS = (
    "verdict",
    "gate at 1, 5, 20%",
    "passed by shift",
    "rows but presence",
    "different-work line",
    "steps",
    "counts",
)


def write(graph, spans, end):
    run = pathlib.Path(tempfile.mkdtemp())
    context = {
        "trace_epsilon_us": 1000,
        "wall_clock": {"start_us": 0, "end_us": end or 1},
        "max_jobs": 1,
        "native_max_jobs": 4,
        "resource_capacities": {"PROCESS": 1},
    }
    documents = {
        "run-context": context,
        "graph": {"elements": graph, "dependencies": []},
        "trace": {"spans": spans, "phases": []},
    }
    for name, document in documents.items():
        (run / f"{name}.json").write_text(json.dumps(document))
    return run


def pair(seed):
    """Two runs: elements left out of a graph, cached (odd seeds), re-keyed, on a faster or slower machine, one grown 4 s."""
    pick = random.Random(seed)
    names = [f"e{i}.bst" for i in range(pick.choice([4, 8, 16]))]
    took = {uid: pick.randrange(200_000, 20_000_000) for uid in names}
    machine, grower = pick.choice([1, 1, 1.3, 0.8]), pick.choice(names)
    runs = []
    for second in (0, 1):
        graph, spans, at = [], [], 0
        for uid in names:
            if pick.random() < 0.1 * second:
                continue
            rekeyed = second and pick.random() < 0.2
            graph.append({"uid": uid, "cache_key": "k" + uid + ("x" if rekeyed else "")})
            if pick.random() < (0.3 if seed % 2 else 0):
                continue
            spent = int(took[uid] * (machine if second else 1) * pick.uniform(0.98, 1.02))
            spent += 4_000_000 if second and uid == grower and seed % 3 == 0 else 0
            key = f"{uid}|BUILD|BUILD|0"
            spans.append(
                {"task_key": key, "ts_us": at, "dur_us": spent, "resources": ["PROCESS"], "primary_resource": "PROCESS"}
            )
            at += spent
        runs.append(write(graph, spans, at))
    return runs


def answer(checkout, pairs, out):
    sys.path.insert(0, checkout)
    logging.disable(logging.CRITICAL)
    import bga
    from bga import compare, next_steps

    assert pathlib.Path(bga.__file__).is_relative_to(pathlib.Path(checkout).resolve()), bga.__file__
    answers = []
    for seed in range(int(pairs)):
        before, after = pair(seed)
        said = compare.compare_runs(before, after)
        rows = [{k: v for k, v in row.items() if k != "presence"} for row in said.element_deltas["rows"]]
        answers.append(
            [
                said.verdict_kind,
                [compare.regression_gate_failed(said, limit) for limit in LIMITS],
                bool(compare.gate_passed_by_shift(said, 5)),
                rows,
                compare.different_work_line(said.element_deltas),
                len(next_steps.compare_steps(said, str(after))),
                said.element_deltas["counts"],
            ]
        )
    pathlib.Path(out).write_text(json.dumps(answers))


def differ(old, new):
    before, after = (json.loads(pathlib.Path(path).read_text()) for path in (old, new))
    assert len(before) == len(after)
    print(f"{len(before)} pairs:", dict(collections.Counter(row[0] for row in before)))
    for at, name in enumerate(FIELDS):
        print(f"{name}: {sum(a[at] != b[at] for a, b in zip(before, after))} differ")
    print("pairs with a step:", *(sum(row[5] > 0 for row in side) for side in (before, after)))


if __name__ == "__main__":
    {"answer": answer, "differ": differ}[sys.argv[1]](*sys.argv[2:])
