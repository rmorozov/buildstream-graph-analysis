#!/usr/bin/env python3
"""UX-4200: which failing files of `red_runs.tsv` the push gate would have run, by the order inside its budget.

python3 docs/audits/data/round-355/replay.py    # about three minutes on four cores

Each run is replayed on the test files of its own head and the diff to its own base, with the records at `RECORDS`.
Its list of repeat reds holds only files that runs of other branches, created earlier, had reddened on two branches.
"""

import collections
import concurrent.futures
import csv
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO / "tools"))

import dev_push_tests
import dev_shard
import dev_touching

RECORDS = "89841a789745e949e4f99c43970bf7cbe5622fc2"
BUDGET, GATE_SINCE, PR_598 = 600, "2026-12-22T21:12", "58051a883"
#: order: (uses the list, what a file is worth from its reasons, each reason's width and its cost)
ORDERS = {
    "cheapest first": (False, lambda why, width, cost: 1 / cost),
    "aim per second, no list": (False, lambda why, width, cost: sum(1 / width[r] for r in why) / cost),
    "repeat reds, then cheapest": (True, lambda why, width, cost: 1 / cost),
    "repeat reds, then most paths named": (True, lambda why, width, cost: len(why) - cost / 1e4),
    "repeat reds, then aim per second": (True, lambda why, width, cost: sum(1 / width[r] for r in why) / cost),
}


def git(*argv):
    return subprocess.run(["git", *argv], cwd=REPO, capture_output=True, check=True).stdout


def runs():
    with (HERE / "red_runs.tsv").open(encoding="utf-8") as handle:
        return [{**row, "failed": row["failed test files"].split()} for row in csv.DictReader(handle, delimiter="\t")]


def repeat_reds(run, population, costs):
    seen = collections.defaultdict(set)
    for other in population:
        if other["created"] < run["created"] and other["branch"] != run["branch"]:
            for name in other["failed"]:
                seen[name].add(other["branch"])
    return {name for name, branches in seen.items() if len(branches) >= 2 and costs.get(name, 1) <= 30}


def spend(order, tree, listed):
    """The files kept, as `dev_push_tests.within` keeps them, in another order."""
    use, worth = ORDERS[order]
    reasons, first, everything, costs = tree
    repeat = listed if use else set()
    width = collections.Counter(reason for why in reasons.values() for reason in why)
    price = {name: costs.get(name, dev_shard.DEFAULT_S) for name in {*reasons, *repeat, *everything}}

    def turn(name):
        value = worth(reasons.get(name, ()), width, max(price[name], 0.1)) if name in reasons else 0
        return name not in repeat, name not in reasons, -value, price[name], name

    kept, spent = set(first), sum(price[name] for name in first)
    for name in sorted(set(price) - first, key=turn):
        if spent + price[name] <= BUDGET:
            kept.add(name)
            spent += price[name]
    return kept


def replay(job):
    run, listed, costs, touch_map = job
    changed = git("diff", "--name-only", run["base"], run["head"]).decode().splitlines()
    with tempfile.TemporaryDirectory() as folder:
        root = pathlib.Path(folder)
        subprocess.run(["tar", "x", "-C", folder], input=git("archive", run["head"], "tests"), check=True)
        (root / "tests/touch_map.json").write_text(touch_map, encoding="utf-8")
        scope = {"__file__": str(root / "tests/tiers.py"), "__name__": "tiers"}
        exec((root / "tests/tiers.py").read_text(encoding="utf-8"), scope)
        census = [name for name in scope.get("CENSUS", ()) if (root / name).exists()]
        dev_touching.REPO = dev_push_tests.REPO = root
        dev_touching.TESTS = root / "tests"
        dev_touching._candidate_text.cache_clear()
        dev_touching.census_set = lambda: census
        dev_shard.test_files = dev_touching.test_files
        dev_shard.seconds = lambda: costs
        harness = [path for path in changed if dev_push_tests._is_harness(path)]
        selected, why = dev_touching.select([path for path in changed if path not in harness])
        reasons = {name: set(why[name]) for name in selected}
        for name in dev_push_tests._naming(harness) if harness else ():
            reasons.setdefault(name, set()).add("harness")
        first = {name for name in selected if {"changed", "census"} & reasons[name]}
        there = set(dev_touching.test_files())
        listed = listed & there
        kept = {order: spend(order, (reasons, first, there if harness else (), costs), listed) for order in ORDERS}
        dev_push_tests.REPEAT_REDS = tuple(sorted(listed))
        kept["dev_push_tests.within, as shipped"] = set(dev_push_tests.within(changed, BUDGET)[0])
    return {order: len(files & set(run["failed"])) for order, files in kept.items()}, len(
        set(run["failed"]) & {*reasons}
    )


def main():
    population = runs()
    heads = [run["head"] for run in population]
    if subprocess.run(["git", "cat-file", "-e", heads[0]], cwd=REPO, capture_output=True).returncode:
        git("fetch", "-q", "origin", *heads)
    costs = json.loads(git("show", f"{RECORDS}:tests/ci_reference.json"))["files"]
    touch_map = git("show", f"{RECORDS}:tests/touch_map.json").decode()
    jobs = [(run, repeat_reds(run, population, costs), costs, touch_map) for run in population]
    with concurrent.futures.ProcessPoolExecutor(os.cpu_count()) as pool:
        results = list(zip(population, pool.map(replay, jobs), strict=True))
    late = [row for row in results if row[0]["created"] >= GATE_SINCE]
    print(f"{'order inside 600 s':36} {'all runs: files, whole':>24} {'since the budget':>20}  PR 598")
    for order in results[0][1][0]:
        cells = []
        for rows in (results, late):
            files, whole = sum(r[0][order] for _, r in rows), sum(r[0][order] == len(run["failed"]) for run, r in rows)
            cells.append(f"{files}/{sum(len(run['failed']) for run, _ in rows)}, {whole}/{len(rows)}")
        (pr,) = [r[0][order] for run, r in results if run["head"].startswith(PR_598)]
        print(f"{order:36} {cells[0]:>24} {cells[1]:>20}  {pr}/2")
    print(f"named by no changed path, since the budget: {sum(len(run['failed']) - r[1] for run, r in late)} files")


if __name__ == "__main__":
    main()
