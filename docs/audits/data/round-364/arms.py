"""UX-4520: one change built several ways on one runner, each build under `bga capture run`.

    arms.py build PROJECT NAME     the series' arms in their order, into arms/N-SPEC/; a SPEC is BUILDERSxJOBS[+pool]
    arms.py units RAW.log OUT      a line for each compile: tool, sandbox, unit, start, CPU, wait for a core, peak memory
                                   (for UX-2284); invocation_correlation of plane2.json names a sandbox's element

STOP_AT (epoch seconds): an arm that may not fit before it and the last arm is left out; the last arm, the first again, is kept.
An arm that ended well leaves `exit` in its folder and is not built again; one that was stopped is (UX-4526).
"""

import json
import os
import shutil
import subprocess
import sys
import time
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
STEPS = HERE.parent / "round-344/rehearsal.py"
TOOLS = {"cc1", "cc1plus", "lto1", "as", "ld", "ld.bfd", "ld.gold", "ld.lld", "collect2", "rustc", "clang", "clang++"}


def capture(project, spec, out, target):
    shape, _, pool = spec.partition("+")
    builders, jobs = shape.split("x")
    raw = Path(os.environ["RUNNER_TEMP"], "raw.log")
    argv = ["bga", "capture", "run", "--run-dir", out / "run", "--host-samples", out / "host-samples.jsonl"]
    argv += ["--wrapped-log", raw.with_name("wrapped.log"), "--raw-log", raw, "--trace-spine", "off"]
    argv += ["--jobserver", "auto" if pool else "off", project, out / "plane2.json", "--"]
    argv += ["bst", "--no-interactive", "--builders", builders, "--max-jobs", jobs, "build"]
    argv += ["--ignore-project-artifact-remotes", "--ignore-project-source-remotes", target]
    code = subprocess.run([str(word) for word in argv]).returncode
    if raw.exists():
        units(raw, out / "units.tsv")
        raw.unlink()
    return code


def build(project, name):
    series = json.loads((HERE / "series.json").read_text())
    arms = next(job for job in series["reviews"] if job["name"] == name)["arms"].split()
    stop, longest = float(os.environ["STOP_AT"]), 0.0
    for n, spec in enumerate(arms, 1):
        out = Path("arms", f"{n}-{spec}").resolve()
        if (out / "exit").exists():
            print(f"arm {n} {spec}: built before", flush=True)
            continue
        # --max-jobs 1 may take twice the longest arm so far, and the last arm has to follow.
        if 1 < n < len(arms) and time.time() + longest * (3 if spec.endswith("x1") else 2.2) > stop:
            print(f"arm {n} {spec}: left out, no time for it and the last one", flush=True)
            continue
        # the first arm too: a run before this one may have left its artifacts
        subprocess.run([sys.executable, STEPS, "again", project], check=True)
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        began = time.time()
        code = capture(project, spec, out, series["target"])
        took = time.time() - began
        longest = max(longest, took)
        if code == 0:
            (out / "exit").write_text("0\n")
        free = os.statvfs(".")
        print(
            f"arm {n} {spec}: exit {code}, {took:.0f} s, {free.f_bavail * free.f_frsize / 1e9:.0f} GB free", flush=True
        )


def units(raw, out):
    sys.path.insert(0, str(HERE.parents[3]))
    from tools import bst_native_build_tracer as tracer

    with tracer._open_maybe_gzipped(str(raw)) as lines, Path(out).open("w") as rows:
        for record in tracer.stream_records(tracer.stream_trace_events(lines)):
            words = record["cmd"].split()
            tool = os.path.basename(words[0]) if words else ""
            if tool not in TOOLS or record["open"]:
                continue
            same = " ".join(word for word in words if not word.startswith(("/tmp/", "@/tmp/", "-plugin-opt=")))
            unit = f"{zlib.crc32(same.encode()):08x}"
            wait = record.get("runq_ns")
            cells = (tool, record["invocation"], unit, f"{record['start_ts']:.2f}", record.get("cpu_us"))
            cells += ("" if wait is None else wait // 1000, record.get("max_rss_kb"))
            print(*cells, sep="\t", file=rows)


if __name__ == "__main__":
    {"build": build, "units": units}[sys.argv[1]](*sys.argv[2:])
