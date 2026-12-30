"""The steps of the whole-project run (UX-4460): each element of freedesktop-sdk above its toolchain, built under `bga snapshot`.

    whole.py prepare PROJECT RUN     the set's build dependencies pulled, the set itself left to build, its sources fetched
    whole.py build PROJECT RUN       `bga snapshot` of the set, asked to stop (SIGINT) at $STOP_AT, epoch seconds
    whole.py read PROJECT            the capture read by bga's own commands, each one's seconds and peak memory
    whole.py pack PROJECT RUN        what the job log carries, as `WHOLE:` lines
    whole.py unpack LOG... OUT       those lines back

series.json names the runs and their sets. Everything a later step needs is in `out/`.
"""

import base64
import io
import json
import os
import re
import resource
import subprocess
import sys
import tarfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path("out")
MISSING_MAX = 40


def series():
    return json.loads((HERE / "series.json").read_text())


def asked(name):
    this = next(run for run in series()["runs"] if run["name"] == name)
    return this, series()["sets"][this["set"]]


def bst(project, *argv, **kwargs):
    return subprocess.run(["bst", "--no-interactive", *argv], cwd=project, text=True, **kwargs)


def states(project, deps, elements):
    shown = bst(
        project,
        *("show", "--deps", deps, "--format", "%{name}|%{full-key}|%{state}"),
        *elements,
        check=True,
        stdout=subprocess.PIPE,
    )
    rows = [line.split("|") for line in shown.stdout.splitlines() if line.count("|") == 2]
    return {name: (key, state) for name, key, state in rows}


def prepare(project, name):
    OUT.mkdir(exist_ok=True)
    _, elements = asked(name)
    bst(project, "artifact", "pull", "--deps", "build", *elements)
    held = states(project, "all", elements)
    mine = [e for e in elements if held[e][1] == "cached"]
    if mine:
        bst(project, "artifact", "delete", *mine, check=True)
    held = states(project, "all", elements)
    needed = states(project, "build", elements)
    beyond = sorted(e for e in needed if e not in elements and held[e][1] not in ("cached", "junction"))
    print(f"{len(elements)} elements to build, {len(needed)} needed for it, {len(beyond)} of those not in the cache: {beyond}")
    if len(beyond) > MISSING_MAX:
        raise SystemExit(f"over {MISSING_MAX} elements are not in the project's cache: pick a newer commit")
    still = [e for e in elements if held[e][1] == "cached"]
    if still:
        raise SystemExit(f"still cached: {still}")
    bst(project, "--on-error", "continue", "source", "fetch", "--deps", "none", *elements, *beyond)
    (OUT / "asked.json").write_text(json.dumps({"run": name, "elements": elements, "beyond": beyond}))


def host_cpu():
    """Seconds of every CPU since boot, idle and steal apart; guest time is in user already."""
    user, nice, system, idle, iowait, irq, softirq, steal = map(int, Path("/proc/stat").read_text().split()[1:9])
    tick = os.sysconf("SC_CLK_TCK")
    return {"busy": (user + nice + system + irq + softirq) / tick, "idle": (idle + iowait) / tick, "steal": steal / tick}


def measured(label, argv, **kwargs):
    """One command's exit code, seconds and the peak of its largest process, as a line of commands.jsonl."""
    began, cpu = time.time(), host_cpu()
    before = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    code = subprocess.run(argv, **kwargs).returncode
    after = host_cpu()
    row = {"label": label, "exit": code, "seconds": round(time.time() - began, 1), "began": round(began)}
    row["host_cpu_s"] = {key: round(after[key] - cpu[key], 1) for key in cpu}
    peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    row["peak_kb"] = peak if peak > before else None  # a high-water mark: null is "no more than an earlier command"
    with (OUT / "commands.jsonl").open("a") as rows:
        rows.write(json.dumps(row) + "\n")
    print(json.dumps(row), flush=True)
    return code


def build(project, name):
    this, elements = asked(name)
    left = int(float(os.environ["STOP_AT"]) - time.time())
    build_command = ["bst", "--no-interactive", "--on-error", "continue", "--builders", str(this["builders"])]
    build_command += ["--max-jobs", "4", "build", "--ignore-project-artifact-remotes", "--ignore-project-source-remotes"]
    snapshot = ["bga", "snapshot", "--no-progress", "--jobserver", this["jobserver"], "--", *build_command, *elements]
    # --foreground: the signal is bga's alone, as a Ctrl-C it passes on itself.
    code = measured(
        "snapshot", ["timeout", "--foreground", "-s", "INT", "-k", "1500", str(left), *snapshot], cwd=project
    )
    print(f"{name}: bga snapshot left {code}")


def read(project):
    out = OUT.resolve()
    for label, *argv in (
        ("list", "snapshot", "--list"),
        ("analyze", "analyze", "@last"),
        ("correlate", "correlate", "@last"),
        ("export", "view", "@last", "--export", str(out / "page.html")),
        ("sweep", "sweep", "@last"),
        ("timeline", "timeline", "@last", "-o", str(out / "timeline.gz")),
    ):
        with (out / f"{label}.txt").open("w") as text:
            measured(label, ["bga", *argv], cwd=project, stdout=text, stderr=subprocess.STDOUT)


def pack(project, name):
    """The newest snapshot without its raw trace, which only the artifact holds, and what `read` printed."""
    found = io.BytesIO()
    with tarfile.open(fileobj=found, mode="w:xz") as tar:
        for path in sorted(OUT.iterdir()):
            if path.suffix not in (".html", ".gz"):
                tar.add(path, f"{name}/{path.name}")
        stamps = sorted(path for path in Path(project, ".bga/runs").iterdir() if path.is_dir())
        for path in sorted(stamps[-1].rglob("*")) if stamps else ():
            size = path.stat().st_size
            print(f"{size:12} {path}")
            if path.is_file() and path.suffix != ".gz":
                tar.add(path, f"{name}/snapshot/{path.relative_to(stamps[-1])}")
    text = base64.b64encode(found.getvalue()).decode()
    for at in range(0, len(text), 3000):
        print("WHOLE:" + text[at : at + 3000])


def unpack(*args):
    *logs, out = args
    for log in logs:
        text = "".join(re.findall(r"WHOLE:([A-Za-z0-9+/=]+)", Path(log).read_text()))
        with tarfile.open(fileobj=io.BytesIO(base64.b64decode(text))) as tar:
            tar.extractall(out, filter="data")


if __name__ == "__main__":
    steps = {step.__name__: step for step in (prepare, build, read, pack, unpack)}
    steps[sys.argv[1]](*sys.argv[2:])
