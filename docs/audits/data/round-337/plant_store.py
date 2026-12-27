"""A store of N captures, cloned from one real freedesktop-sdk capture (UX-3743).

    plant_store.py TEMPLATE_SNAPSHOT PROJECT N [--copy]

300 a day. Nine in ten declare `review`, the tenth `night`; two host classes, two versions of a release.
The files a store read opens are written per run; the report and the raw log, which no store read opens,
are hard links unless --copy.
"""

import json
import os
import random
import shutil
import sys
from datetime import datetime, timedelta, timezone

template, project, count = sys.argv[1], sys.argv[2], int(sys.argv[3])
copy = "--copy" in sys.argv
rng = random.Random(3743)
runs = os.path.join(project, ".bga", "runs")
os.makedirs(runs, exist_ok=True)
open(os.path.join(project, "project.conf"), "w").write("name: load\nelement-path: elements\nmin-version: 2.0\n")
open(os.path.join(project, ".bga", ".gitignore"), "w").write("*\n")
context = json.load(open(os.path.join(template, "run", "run-context.json")))
slice_ = json.load(open(os.path.join(template, "element-slice.json")))
length = context["wall_clock"]["end_us"] - context["wall_clock"]["start_us"]
start = datetime(2026, 12, 1, tzinfo=timezone.utc)
for i in range(count):
    when = start + timedelta(seconds=288 * i)
    snapshot = os.path.join(runs, when.strftime("%Y%m%dT%H%M%SZ"))
    os.makedirs(os.path.join(snapshot, "run"))
    for base in ("", "run"):
        for name in os.listdir(os.path.join(template, base)):
            src, dst = os.path.join(template, base, name), os.path.join(snapshot, base, name)
            if os.path.isdir(src) or name in ("run-context.json", "element-slice.json", ".size"):
                continue
            big = os.path.getsize(src) > 1_000_000
            (os.link if big and not copy else shutil.copyfile)(src, dst)
    scale = 1.05 + rng.gauss(0, 0.01)  # never under the trace own horizon
    begin = int(when.timestamp() * 1e6)
    context["wall_clock"].update(start_us=begin, end_us=begin + int(length * scale))
    context["build_class"] = {"type": "night" if i % 10 == 9 else "review", "variant": {}}
    context["host_manifest"]["cpu_model"] = "EPYC A" if i % 4 else "EPYC B"
    json.dump(context, open(os.path.join(snapshot, "run", "run-context.json"), "w"))
    for row in slice_["elements"]:
        row["duration_us"] = int((row["duration_us"] or 1) * rng.gauss(1.0, 0.03))
    json.dump(slice_, open(os.path.join(snapshot, "element-slice.json"), "w"))
