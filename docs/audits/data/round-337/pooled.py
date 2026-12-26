"""One store, one candidate per class unchanged: what the listing and the element history say when nights build twice as long."""

import json
import os
import shutil
import sys

sys.path.insert(0, '.')
S = sys.argv[1]
src = f"{S}/s300/.bga/runs"
p = f"{S}/pooled"
shutil.rmtree(p, ignore_errors=True)
os.makedirs(p + "/.bga/runs")
open(p + "/project.conf", "w").write("name: x\n")
for i, r in enumerate(sorted(os.listdir(src))[:40]):
    d = f"{p}/.bga/runs/{r}"
    shutil.copytree(f"{src}/{r}", d, copy_function=os.link)
    q = d + "/run/run-context.json"
    c = json.load(open(q))
    w = c["wall_clock"]
    night = i % 2 == 1
    c["host_manifest"]["cpu_model"] = "EPYC A"
    c["build_class"] = {"type": "night" if night else "review", "variant": {}}
    if night:
        w["end_us"] = w["start_us"] + 2 * (w["end_us"] - w["start_us"])
    os.remove(q)
    json.dump(c, open(q, "w"))
    q = d + "/element-slice.json"
    e = json.load(open(q))
    for row in e["elements"]:
        row["duration_us"] *= 2 if night else 1
    os.remove(q)
    json.dump(e, open(q, "w"))
from collections import Counter

from bga import store_aggregate as a
from tools.bga_snapshot import store_listing

rows = store_listing(p)["snapshots"]
print(
    "page's verdicts, all builds unchanged:",
    {k: Counter(r["verdict_kind"] for r in rows if r["build_class"]["type"] == k) for k in ("review", "night")},
)
last = [r for r in rows if r["build_class"]["type"] == "review"][-1]
uid = max(last["elements"], key=lambda e: e["duration_us"] or 0)["element_uid"]
h = a.element_history(
    last["path"] + "/run", {uid: [e["duration_us"] for e in last["elements"] if e["element_uid"] == uid][0]}
)
print(uid, "history of a review run, s:", [round(x / 1e6) for x in h["durations"][uid]])
