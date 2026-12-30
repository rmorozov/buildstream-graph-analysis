#!/usr/bin/env python3
"""The files for `dev_push_tests.REPEAT_REDS`: red on pull requests of two or more branches, at most 30 s on CI.

python3 docs/audits/data/round-355/repeat_reds.py    # the last 300 red runs, about two minutes, through `gh`
"""

import collections
import concurrent.futures
import json
import pathlib
import re
import subprocess

REPO = pathlib.Path(__file__).resolve().parents[4]
API = "repos/rmorozov/buildstream-graph-analysis/actions/"
RUNS = "workflows/ci.yml/runs?event=pull_request&status=failure&per_page=100&page="
FAILED = re.compile(r"(?:FAILED|ERROR) (tests/\S+?\.py)")


def gh(path):
    return subprocess.run(["gh", "api", API + path], capture_output=True, text=True, errors="replace").stdout


def reds(run):
    """`(branch, the files its suite jobs name as failed)`."""
    jobs = json.loads(gh(f"runs/{run['id']}/jobs?per_page=100") or "{}").get("jobs", [])
    mine = [j for j in jobs if j["conclusion"] == "failure" and re.match(r"suite|test \(3", j["name"])]
    return run["head_branch"], {name for j in mine for name in FAILED.findall(gh(f"jobs/{j['id']}/logs"))}


def main():
    runs = [run for page in (1, 2, 3) for run in json.loads(gh(f"{RUNS}{page}"))["workflow_runs"]]
    branches = collections.defaultdict(set)
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        for branch, files in pool.map(reds, runs):
            for name in files:
                branches[name].add(branch)
    costs = json.loads((REPO / "tests/ci_reference.json").read_text(encoding="utf-8"))["files"]
    print(f"{len(runs)} red runs, {min(r['created_at'] for r in runs)[:10]} to {max(r['created_at'] for r in runs)[:10]}")
    for name, seen in sorted(branches.items(), key=lambda row: (-len(row[1]), row[0])):
        if len(seen) >= 2 and costs.get(name, 31) <= 30:
            print(f"{len(seen):3} branches {costs[name]:6.2f} s  {name}")


if __name__ == "__main__":
    main()
