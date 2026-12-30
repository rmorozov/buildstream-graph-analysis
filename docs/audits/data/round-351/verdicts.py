"""Each judged build of rounds 344 and 348 by the pilot kit's own command, from the bundles that the kit kept (UX-4221). PYTHONPATH picks the `bga`.

    verdicts.py BUNDLES [--no-cpu]      BUNDLES holds round-344/JOB/run.bga-bundle.tar.gz and round-348/JOB/...

The history is every finished history build of the job's class. `--no-cpu` leaves the Plane 2 report out of the judged build, as a capture without
one. Series, class, job, exit code, the row of the element gate, and what the comment says of single elements and the machine.
"""

import json
import re
import subprocess
import sys
import tarfile
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROUNDS = Path(__file__).resolve().parent.parent
KIT = ["--band-from-class", "10", "--elements-from-class", "15", "--format", "ci-comment"]
KIT += ["--fail-on-regression", "--fail-on-efficiency-regression"]


def unpacked(bundle, into, without):
    """The snapshot as the job had it, under the name the kit gave it."""
    with tarfile.open(bundle) as tar:
        stamp = json.load(tar.extractfile("bundle.json"))["stamp"]
        tar.extractall(
            into / stamp,
            [m for m in tar.getmembers() if m.name != "bundle.json" and m.name not in without],
            filter="data",
        )
    return into / stamp / "capture"


def main(bundles, *how):
    without = ("capture/plane2.json",) if "--no-cpu" in how else ()
    asked, count = [], Counter()
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(4) as pool:
        for series in (344, 348):
            jobs = json.loads((ROUNDS / f"round-{series}/series.json").read_text())
            for job in jobs["history"] + jobs["reviews"]:
                bundle = Path(bundles) / f"round-{series}" / job["name"] / "run.bga-bundle.tar.gz"
                if not bundle.exists() or job.get("fault") in ("fail", "cancel"):
                    continue
                kept = Path(tmp) / f"{series}-{job.get('type', 'review')}"
                kept.mkdir(exist_ok=True)
                if job in jobs["history"]:
                    with tarfile.open(bundle) as tar:
                        stamp = json.load(tar.extractfile("bundle.json"))["stamp"]
                    (kept / f"{stamp}.bga-bundle.tar.gz").symlink_to(bundle.resolve())
                else:
                    asked.append((series, job, kept, bundle))

        def judged(ask):
            series, job, kept, bundle = ask
            own = Path(tmp) / "own" / f"{series}-{job['name']}"
            snapshot = unpacked(bundle, own, without)
            comment = own / "comment.md"
            command = ["bga", "compare", "@class", snapshot / "run", "--bundles", kept, "-o", comment, *KIT]
            done = subprocess.run(command, capture_output=True, text=True)
            return done.returncode, comment.read_text() if comment.exists() else done.stderr

        for (series, job, kept, _), (code, text) in zip(asked, pool.map(judged, asked)):
            row = re.search(r"^\| Element times \| ([^|]+) \| (.*) \|$", text, re.M)
            status, why = row.groups() if row else ("no comment", " ".join(text.split())[:200])
            print(series, kept.name.split("-")[1], job["name"], code, status, why, sep="\t")
            for said in re.findall(r"^(?:Slower|Much|By the clock alone|The median element)[^\n]*", text, re.M):
                print(f"\t{said[:260]}", flush=True)
            by_half = re.search("slow(50|100)", job["name"])
            count[
                job.get("type", "review"),
                "slowed by 50% or more" if by_half else job.get("fault") or "unslowed",
                status,
            ] += 1
    for (kind, slowed, status), n in sorted(count.items()):
        print(f"{kind}, {slowed}, {status}: {n}")


if __name__ == "__main__":
    main(*sys.argv[1:])
