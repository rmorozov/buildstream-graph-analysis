"""`bga blast` asked with each file of a real commit, beside what BuildStream re-keyed for that commit (UX-2282).

    blast_by_commit.py FDSDK BUNDLES                 a line where they differ, then the count; PYTHONPATH picks the `bga`; 2 min
    blast_by_commit.py FDSDK BUNDLES LOGS FIXTURE    writes the fixture: LOGS/ROUND/JOB.txt are the jobs' logs

FDSDK is a clone of freedesktop-sdk. BUNDLES/round-N/JOB/run.bga-bundle.tar.gz are the reviews of rounds 344, 348 and 352.
BuildStream's side is the job's own line `N elements re-keyed: ...`: `bst show` before and after the change, every key that moved.
The graph is the review's own capture; the fixture holds one a target, the round 344 one and the later one. A commit the base already held was undone, so its graph is the one before the commit.
"""

import json
import re
import subprocess
import sys
import tarfile
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DATA = Path(__file__).resolve().parents[1]
FIXTURE = Path(__file__).resolve().parents[4] / "tests/fixtures/blast_on_real_reviews.json"
BASE = "b32a44c3931928ea293ce27b410da73395ee2825"
GRAPHS = {"115e4e28": "components/gstreamer-plugins-good.bst", "2a2675bb": "components/xdg-desktop-portal.bst"}


def git(repo, *argv, check=True):
    return subprocess.run(["git", "-C", str(repo), *argv], capture_output=True, text=True, check=check).stdout


def reviews():
    for number in (344, 348, 352):
        series = json.loads((DATA / f"round-{number}/series.json").read_text())
        for job in series["history"] + series["reviews"]:
            if job.get("type", "review") == "review" and not job.get("fault") and not job["name"].endswith("-again"):
                yield number, job["name"], (job.get("shas") or [job["sha"]])


def asked(repo, bundles, number, name, commits):
    """`{file: blast's answer}` over the commit's files, and the capture's graph."""
    files = sorted({f for c in commits for f in git(repo, "diff", "--name-only", f"{c}^1", c).split()})
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(bundles / f"round-{number}" / name / "run.bga-bundle.tar.gz") as tar:
            tar.extractall(tmp, filter="data")
        tree = Path(tmp) / "project"
        git(repo, "worktree", "add", "-q", "--detach", str(tree), BASE)
        try:
            told = {}
            for file in files:
                ask = ["blast", file, f"{tmp}/capture/run", "--project", str(tree), "--no-cost", "-f", "json"]
                done = subprocess.run([sys.executable, "-m", "bga.cli", *ask], capture_output=True, text=True, cwd=tmp)
                told[file] = json.loads(done.stdout)
        finally:
            git(repo, "worktree", "remove", "--force", str(tree), check=False)
        return told, json.loads((Path(tmp) / "capture/run/graph.json").read_text())


def each(repo, bundles):
    rows = list(reviews())
    with ThreadPoolExecutor(4) as pool:
        yield from zip(rows, pool.map(lambda row: asked(repo, bundles, *row), rows))


def compare(repo, bundles):
    truth = {row["name"]: set(row["rekeyed"]) for row in read(FIXTURE)["reviews"]}
    exact = {}
    for (number, name, _), (told, _) in each(repo, bundles):
        said = {e for a in told.values() for e in (*a["direct_elements"], *a["blast_elements"])}
        unjudged = [file for file, a in told.items() if "can re-key every element" in (a["miss"] or "")]
        exact[name] = said == truth[name] and not unjudged
        if not exact[name]:
            why = f"not judged: {' '.join(unjudged)}" if unjudged else ""
            print(number, name, len(said), len(truth[name]), "too many", sorted(said - truth[name]), end=" ")
            print("missed", sorted(truth[name] - said), why)
    sizes = [len(truth[name]) for name in exact]
    print(f"{len(exact)} reviews, exact in {sum(exact.values())}; re-keyed {min(sizes)} to {max(sizes)}")


def read(path):
    """The fixture with names in place of its indexes."""
    held = json.loads(Path(path).read_text())
    names = held["names"]
    for row in held["reviews"]:
        row["direct"], row["rekeyed"] = ([names[i] for i in row[key]] for key in ("direct", "rekeyed"))
    return held


def job_logs(logs):
    """`{job name: the keys that moved}`."""
    texts = (path.read_text(errors="replace") for path in logs.glob("*/*.txt"))
    return {m[1]: m[2].split() for text in texts for m in re.finditer(r" (\S+): .* elements re-keyed: (.*)", text)}


def write(repo, bundles, logs, fixture):
    rows, graphs, moved = [], [], job_logs(logs)
    for (number, name, commits), (told, own) in each(repo, bundles):
        direct = sorted({e for a in told.values() for e in a["direct_elements"]})
        rows.append(
            {"name": name, "commits": commits, "graph": int(number != 344), "direct": direct, "rekeyed": moved[name]}
        )
        if name in GRAPHS:
            graphs.append((GRAPHS[name], own))
    used = {e["uid"] for _, graph in graphs for e in graph["elements"]}
    names = sorted(used | {n for row in rows for n in (*row["direct"], *row["rekeyed"])})
    at = {name: i for i, name in enumerate(names)}
    for row in rows:
        row["direct"], row["rekeyed"] = ([at[n] for n in row[key]] for key in ("direct", "rekeyed"))
    held = [
        {
            "target": target,
            "elements": [at[e["uid"]] for e in graph["elements"]],
            # before, after, whether at run time only, whether at run time too
            "edges": [
                [
                    at[d["predecessor"]],
                    at[d["successor"]],
                    int(d["dependency_type"] == "runtime"),
                    int(bool(d.get("also_runtime"))),
                ]
                for d in graph["dependencies"]
            ],
        }
        for target, graph in graphs
    ]
    lines = lambda each: ",\n".join(json.dumps(one, separators=(",", ":")) for one in each)
    text = f'{{"base": "{BASE}",\n"names": {json.dumps(names)},\n"graphs": [\n{lines(held)}\n],\n"reviews": [\n{lines(rows)}\n]}}\n'
    Path(fixture).write_text(text)


def main(repo, bundles, *rest):
    if rest:
        write(Path(repo), Path(bundles), Path(rest[0]), rest[1])
    else:
        compare(Path(repo), Path(bundles))


if __name__ == "__main__":
    main(*sys.argv[1:])
