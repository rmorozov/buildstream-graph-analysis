"""age_and_pairs.py OUT : UX-4002's 3,000 captures dated today, and UX-4006's 200 pairs of starts. PYTHONPATH the tree to read; run it outside any tree."""

import os
import subprocess
import sys
import threading
from datetime import datetime, timedelta, timezone

from bga import run_store

out = sys.argv[1]
aged, pairs = os.path.join(out, "aged"), os.path.join(out, "pairs")
now = datetime.now(timezone.utc)
for project in (aged, pairs):
    os.makedirs(project)
    with open(os.path.join(project, "project.conf"), "w") as handle:
        handle.write("name: p\nmin-version: 2.0\n")
for n in range(3000):  # one each 4.8 minutes, over the ten days that ended 16 days ago
    name = (now - timedelta(days=26) + timedelta(minutes=4.8 * n)).strftime("%Y%m%dT%H%M%SZ")
    os.makedirs(os.path.join(run_store.runs_dir(aged), name, "run"))
for days in (5, 20):
    argv = [sys.executable, "-m", "bga.cli", "snapshot", "--project", aged]
    argv += ["prune", "--older-than", str(days), "--dry-run"]
    said = subprocess.run(argv, capture_output=True, text=True).stdout.splitlines()
    print(f"--older-than {days}: {sum(line.startswith('would delete') for line in said)} listed; {said[-1]}")

failed = []


def start(gate, stamp):
    gate.wait()
    try:
        run_store.new_snapshot_dir(pairs, stamp)
    except FileExistsError as error:
        failed.append(error)


sys.setswitchinterval(1e-6)
for n in range(200):
    gate = threading.Barrier(2)
    both = [threading.Thread(target=start, args=(gate, now + timedelta(seconds=n))) for _ in range(2)]
    [thread.start() for thread in both]
    [thread.join() for thread in both]
print(f"200 pairs: {len(failed)} ended with FileExistsError, {len(run_store.list_snapshots(pairs))} directories")
