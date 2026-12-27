"""UX-4008: the design's store of 132 captures, read by the command itself.

design_store.py CAPTURE_RUN OUT        (run from the repository; CAPTURE_RUN is any capture's run directory with components/doxygen.bst in it)

Two built elements stand in as icu and which, where the capture has none; round 337's script plants the releases, and each
build gets the graph it did not write.
"""

import json
import os
import subprocess
import sys

run, out = sys.argv[1], sys.argv[2]
template = os.path.join(out + ".template", "run")
os.makedirs(template, exist_ok=True)
trace = json.load(open(os.path.join(run, "trace.json")))
context = json.load(open(os.path.join(run, "run-context.json")))
built = sorted((s for s in trace["spans"] if "|BUILD|" in s["task_key"]), key=lambda s: -s["dur_us"])
names = {s["task_key"].split("|")[0] for s in built}
for name, at in (("components/icu.bst", 3), ("components/which.bst", len(built) // 2)):
    if name not in names:
        built[at]["task_key"] = f"{name}|BUILD|BUILD|0"
json.dump(trace, open(os.path.join(template, "trace.json"), "w"))
json.dump(context, open(os.path.join(template, "run-context.json"), "w"))
proto = "docs/audits/data/round-337/release_trend_proto.py"
subprocess.run([sys.executable, proto, os.path.dirname(template), out], check=True, stdout=subprocess.DEVNULL)

everything = {s["task_key"].split("|")[0] for s in built}
runs = os.path.join(out, ".bga", "runs")
for stamp in os.listdir(runs):
    here = os.path.join(runs, stamp, "run")
    context = json.load(open(os.path.join(here, "run-context.json")))
    spans = json.load(open(os.path.join(here, "trace.json")))["spans"]
    context["queue_summary"]["build"]["processed"] = len(
        {s["task_key"].split("|")[0] for s in spans if "|BUILD|" in s["task_key"]}
    )
    os.remove(os.path.join(here, "run-context.json"))  # it may be a hard link to another build's
    json.dump(context, open(os.path.join(here, "run-context.json"), "w"))
    major = context["release"] >= "28.0.0"
    has = (everything - {"components/which.bst"}) | {"components/rust-stage1.bst"} if major else everything
    json.dump({"elements": [{"uid": uid} for uid in sorted(has)]}, open(os.path.join(here, "graph.json"), "w"))
for more in ([], ["--type", "night"]):
    print("$ bga release-trend " + " ".join(more), flush=True)
    subprocess.run(["bga", "release-trend", *more], cwd=out, check=True)
    print(flush=True)
