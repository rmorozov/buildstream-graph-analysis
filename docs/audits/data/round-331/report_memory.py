"""Run `load_and_summarize` in a child and sample its tree: the parent's, each worker's and the sum's peak RSS."""

import os
import subprocess
import sys
import time

repo, raw = sys.argv[1], sys.argv[2]
code = """
import sys, os, json, hashlib
sys.path.insert(0, sys.argv[1])
from tools import bst_native_build_tracer as t
raw = sys.argv[2]
r = t.load_and_summarize(raw, invocation_log_path=raw + ".invocations.jsonl", plane1_log_path=raw + ".build.log", element_logs_dir=raw + ".logs")
print(r["process_count"], hashlib.sha256(json.dumps(r, sort_keys=True).encode()).hexdigest()[:16])
"""
t0 = time.monotonic()
p = subprocess.Popen(
    [sys.executable, "-P", "-c", code, repo, raw],
    stdout=subprocess.PIPE,
    text=True,
    env=dict(os.environ, BGA_NO_PROGRESS="1"),
)
peak = {}
total = 0
at = None
page = os.sysconf("SC_PAGESIZE")


def rss(pid):
    try:
        return int(open(f"/proc/{pid}/statm").read().split()[1]) * page >> 20
    except OSError:
        return 0


while p.poll() is None:
    try:
        kids = open(f"/proc/{p.pid}/task/{p.pid}/children").read().split()
    except OSError:
        kids = []
    now = {}
    for k in kids:
        try:
            argv = open(f"/proc/{k}/cmdline").read().split("\0")
        except OSError:
            continue
        name = next((f"{a}{argv[i + 2]}" for i, a in enumerate(argv) if a in ("fold", "reads", "opens")), "?")
        now[name] = rss(k)
    now["parent"] = rss(p.pid)
    for k, v in now.items():
        peak[k] = max(peak.get(k, 0), v)
    if sum(now.values()) > total:
        total, at = sum(now.values()), dict(now, t=round(time.monotonic() - t0, 1))
    time.sleep(0.05)
n, sha = p.stdout.read().split()
print(
    f"{os.path.basename(repo)} {os.path.basename(raw)} wall {time.monotonic() - t0:.1f}s sha {sha} sum {total}MB = {total * 1e6 / int(n) * 1.048576:.0f} B/proc peaks {peak} at {at}"
)
