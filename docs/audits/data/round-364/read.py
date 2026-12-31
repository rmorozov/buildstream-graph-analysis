"""UX-4520: what each arm took, from the jobs' logs.

    read.py unpack JOB.log DIR    the `PILOT:` lines of one job's log as DIR/arms/
    read.py table DIR...          a row an arm: time, the host's CPU, cores busy, memory in use, processes waiting for a core
    read.py means DIR...          each arm's ratios to the mean of its job's two builds of the first arm, then over the jobs

Time is BuildStream's own, first task to last line; CPU and memory are the host's (`host-samples.jsonl`), over the same build.
"""

import base64
import io
import json
import re
import statistics
import sys
import tarfile
from pathlib import Path


def unpack(log, out):
    text = "".join(re.findall(r"Z PILOT:([A-Za-z0-9+/=]+)", Path(log).read_text()))
    with tarfile.open(fileobj=io.BytesIO(base64.b64decode(text))) as tar:
        tar.extractall(out, filter="data")


def arm(path):
    clock = json.loads((path / "run/run-context.json").read_text())["wall_clock"]
    head, *rows = [json.loads(line) for line in (path / "host-samples.jsonl").read_text().splitlines()]
    rows = [row for row in rows if "affine_busy_jiffies" in row]
    used = [(head["mem_total_kb"] - row["mem_available_kb"]) / 1e6 for row in rows]
    cpu = (rows[-1]["affine_busy_jiffies"] - rows[0]["affine_busy_jiffies"]) / 100
    report = json.loads((path / "plane2.json").read_text())
    waits = [row.get("runq_us") or 0 for row in report["cpu_time"]["per_element"].values()]
    series = report.get("jobserver_pool_series") or []
    whole = series[-1][0] - series[0][0] if series else 0
    empty = sum(b[0] - a[0] for a, b in zip(series, series[1:]) if a[1] == 0)
    return {
        "time": (clock["end_us"] - clock["start_us"]) / 1e6,
        "cpu": cpu,
        "busy": cpu / (rows[-1]["t"] - rows[0]["t"]),
        "peak": max(used),
        "typical": statistics.median(used),
        "queued": sum(waits) / 1e6,
        "processes": report["max_concurrency"],
        "empty": empty / whole if whole else None,
        "exit": report.get("wrapped_command_exit_code"),
    }


def arms(folder):
    found = sorted(Path(folder, "arms").glob("[0-9]-*"))
    return [(path.name.split("-", 1)[1], arm(path)) for path in found if (path / "plane2.json").exists()]


def table(*folders):
    for folder in folders:
        host = re.search(r"Model name:\s*(.*)", Path(folder, "arms/host.txt").read_text()).group(1)
        print(f"{Path(folder).name}: {host}")
        for spec, row in arms(folder):
            empty = "" if row["empty"] is None else f"  pool empty {row['empty']:.0%}"
            print(
                f"  {spec:9} {row['time']:6.0f} s  cpu {row['cpu']:6.0f} s  busy {row['busy']:.2f}  "
                f"memory {row['peak']:.1f} GB peak {row['typical']:.1f} typical  queued {row['queued']:6.0f} s  "
                f"processes {row['processes']:3}  exit {row['exit']}{empty}"
            )


def means(*folders):
    ratios = {}
    for folder in folders:
        rows = arms(folder)
        head = rows[0][0]
        first = [row for spec, row in rows if spec == head]
        print(
            f"{Path(folder).name}: the last {head} took {first[-1]['time'] / first[0]['time'] - 1:+.1%} of the first's time"
        )
        for spec, row in rows:
            for key in ("time", "cpu", "peak", "typical"):
                base = statistics.mean(one[key] for one in first)
                ratios.setdefault(spec, {}).setdefault(key, []).append(row[key] / base)
    for spec, row in ratios.items():
        if spec != head:
            told = (
                f"{key} {statistics.mean(all_):.2f} ({min(all_):.2f} to {max(all_):.2f})" for key, all_ in row.items()
            )
            print(f"{spec:9} n={len(row['time'])}  " + "  ".join(told))


if __name__ == "__main__":
    {step.__name__: step for step in (unpack, table, means)}[sys.argv[1]](*sys.argv[2:])
