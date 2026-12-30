"""UX-4320: the missed share of captures: `missed_on_captures.py RUN/native-report.json ...`, PYTHONPATH at the tree."""

import json
import sys

from tools.bst_native_build_tracer import compute_cpu_time

for path in sys.argv[1:]:
    report = json.load(open(path))  # one of before UX-4320 has the processes, and not the figures
    per = (compute_cpu_time(report["processes"]) if "processes" in report else report["cpu_time"])["per_element"]
    known = {k: (e["missed_cpu_us"], e["kernel_cpu_us"]) for k, e in per.items() if e["kernel_cpu_us"]}
    row = {"all known": tuple(map(sum, zip(*known.values()))), **{k.split("/")[-1]: v for k, v in known.items()}}
    said = [
        f"{k} {row[k][0] / row[k][1]:.1%}"
        for k in row
        if k.split(".")[0] in ("all known", "bison", "openssl", "cmake-stage1")
    ]
    print(path.split("/")[-2], len(known), "of", len(per), "known:", ", ".join(said))
