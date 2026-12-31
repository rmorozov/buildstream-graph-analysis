"""UX-4520: what each arm took, from the jobs' logs.

    read.py unpack JOB.log DIR    the `PILOT:` lines of one job's log as DIR/arms/
    read.py table DIR...          a row an arm: time, the host's CPU, cores busy, memory in use, processes waiting for a core
    read.py means DIR...          each arm's ratios to the mean of its job's two builds of the first arm, then over the jobs
    read.py compiles DIR...       the CPU of the same compile in each arm, to the job's first arm: median, and by sum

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


def compiles(folder):
    """`{(tool, element, unit): CPU us}` of the cc1 and cc1plus runs that ran once in the arm."""
    elements = json.loads((folder / "plane2.json").read_text())["invocation_correlation"]["resolved"]
    seen = {}
    for line in (folder / "units.tsv").read_text().splitlines():
        tool, sandbox, unit, _, cpu, *_ = line.split("\t")
        if tool in ("cc1", "cc1plus") and cpu.isdigit() and sandbox in elements:
            seen.setdefault((tool, elements[sandbox], unit), []).append(int(cpu))
    return {key: runs[0] for key, runs in seen.items() if len(runs) == 1}


def same_compiles(*folders):
    for folder in folders:
        first, *rest = sorted(Path(folder, "arms").glob("[0-9]-*"))
        base = {key: cpu for key, cpu in compiles(first).items() if cpu > 300_000}
        print(f"{Path(folder).name}: {len(base)} compiles over 0.3 s of CPU in {first.name}")
        for path in rest:
            here = compiles(path)
            both = [key for key in base if key in here]
            told = statistics.median(here[key] / base[key] for key in both)
            whole = sum(here[key] for key in both) / sum(base[key] for key in both)
            print(f"  {path.name:11} n={len(both):4}  median {told:.3f}  sum {whole:.3f}")


if __name__ == "__main__":
    {"unpack": unpack, "table": table, "means": means, "compiles": same_compiles}[sys.argv[1]](*sys.argv[2:])
