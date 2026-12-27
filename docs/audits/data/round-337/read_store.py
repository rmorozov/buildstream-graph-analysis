"""Wall and peak memory of each command that reads the store: read_store.py PROJECT (UX-3743)."""

import os
import shlex
import subprocess
import sys
import tempfile
import time

OUT = os.path.join(tempfile.mkdtemp(), "out")
project = os.path.abspath(sys.argv[1])
runs = sorted(os.listdir(os.path.join(project, ".bga", "runs")))
last = os.path.join(project, ".bga", "runs", runs[-1])


def say(name, command):
    began = time.monotonic()
    child = subprocess.Popen(shlex.split(command), cwd=project, stdout=open(OUT, "wb"), stderr=subprocess.STDOUT)
    _, status, used = os.wait4(child.pid, 0)
    print(
        f"{name:34}{time.monotonic() - began:7.2f} s {used.ru_maxrss / 1024:6.0f} MB  exit {os.waitstatus_to_exitcode(status)}  {os.path.getsize(OUT)} B",
        flush=True,
    )


print(f"{len(runs)} snapshots")
say("--list, sizes not cached", "bga snapshot --list")
say("--list", "bga snapshot --list")
say("--list --format json", "bga snapshot --list --format json")
say("--aggregate", "bga snapshot --aggregate")
say("--capacity 4,300", "bga snapshot --capacity 4,300")
say("analyze a path outside the store", f"bga analyze {os.environ['OUTSIDE']}")
say("analyze @last", "bga analyze @last")
say("compare @prev @last", "bga compare @prev @last")
say("compare --band-from-class", "bga compare @prev @last --band-from-class --allow-cross-host")
say("compare --band-from-class, one host", "bga compare @prev @last --band-from-class")
say("prune --keep 200 --dry-run", "bga snapshot prune --keep 200 --dry-run")
say("prune --max-store 5G --dry-run", "bga snapshot prune --max-store 5G --dry-run")
