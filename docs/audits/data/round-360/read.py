"""UX-4460: a table of the unpacked runs. `python3 -I read.py FOLDER`, FOLDER written by `whole.py unpack` from the job logs."""

import json
import sys
from pathlib import Path

RUNS = ("giants-rust", "giants-llvm", "giants-mixed", "the-rest", "above-libxml2", "above-libxml2-pool")


def read(folder):
    snapshot = folder / "snapshot"
    report, trace = (json.loads((snapshot / name).read_text()) for name in ("plane2.json", "run/trace.json"))
    asked = json.loads((folder / "asked.json").read_text())["elements"]
    commands = {c["label"]: c for c in map(json.loads, (folder / "commands.jsonl").read_text().splitlines())}
    return report, trace["spans"], asked, commands


kernel_both = missed_both = 0
for run in RUNS:
    report, spans, asked, commands = read(Path(sys.argv[1]) / run)
    builds = {s["task_key"].split("|")[0]: s["status"] for s in spans if s["task_key"].split("|")[2] == "BUILD"}
    wall = (max(s["ts_us"] + s["dur_us"] for s in spans) - min(s["ts_us"] for s in spans)) / 1e6
    rows = {e: r for e, r in report["cpu_time"]["per_element"].items() if r.get("kernel_cpu_us")}
    kernel, missed = (sum(r[key] for r in rows.values()) / 1e6 for key in ("kernel_cpu_us", "missed_cpu_us"))
    if run in ("the-rest", "above-libxml2"):
        kernel_both, missed_both = kernel_both + kernel, missed_both + missed
    whole = commands["snapshot"]
    peak = max(c["peak_kb"] or 0 for c in commands.values()) / 1e6
    done = sum(status == "SUCCESS" for status in builds.values())
    cpu = next(line for line in (Path(sys.argv[1]) / run / "host.txt").read_text().splitlines() if "model name" in line)
    print(
        f"{run:19} asked {len(asked):3} built {done:3} cut {len(builds) - done}  tasks {wall:6.0f} s, bga and bst around them "
        f"{whole['seconds'] - wall:4.0f} s = {1 - wall / whole['seconds']:.1%}  peak {whole['peak_kb'] / 1e6:.1f}, any command {peak:.1f} GB"
        f"\n    processes {report['process_count']}, no element for {report['element_attribution']['unattributed_processes']}; "
        f"kernel {kernel:.0f} s, missed {missed:.0f} s = {missed / kernel:.1%}; {cpu.split(':')[1].strip()}"
    )
    bad = sorted((-r["missed_cpu_us"] / r["kernel_cpu_us"], e, r["missed_cpu_us"] / 1e6) for e, r in rows.items())
    for share, element, seconds in bad:
        if share <= -0.2 and seconds > 10:
            print(f"    {element} misses {-share:.0%}, {seconds:.0f} s")
print(f"the-rest and above-libxml2 together: missed {missed_both / kernel_both:.1%} of {kernel_both:.0f} s")
off, pool = (read(Path(sys.argv[1]) / run) for run in RUNS[-2:])
a, b = (r[0]["cpu_time"]["per_element"] for r in (off, pool))
ratios = sorted(
    a[e]["kernel_cpu_us"] / b[e]["kernel_cpu_us"]
    for e in a.keys() & b.keys()
    if a[e].get("kernel_cpu_us") and (b[e].get("kernel_cpu_us") or 0) > 5e6
)
print(f"an element's CPU without the pool over its CPU with it, {len(ratios)} elements: median {ratios[len(ratios) // 2]:.2f}")
