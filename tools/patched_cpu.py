"""UX-2370: where `graviton_arms.sh patchedcpu`'s arms spend host CPU - inside the elements, or outside them.

`sample FILE` polls every process's own utime+stime (keyed by pid and start time) until SIGTERM, then writes the
CPU seconds per command name; a process older than the sampler counts from its first sample, and one shorter
than the 0.2 s period is missed, so it is a lower bound. `read OUT` takes per arm the medians over repeats of:
host busy CPU, the elements' traced CPU (Plane 2's `binary_cost[*].measured_cpu_us`), their difference (bst,
casd, the sandbox launchers, bga), the traced CPU by binary summed over elements, the sampled CPU by command,
and each element's traced CPU. A build with no capture, an element with no measured CPU, or a `patched` arm
whose log lacks the patch's live line, is refused.

    python3 -m tools.patched_cpu sample FILE
    python3 -m tools.patched_cpu read OUT
"""

import json
import os
import pathlib
import re
import signal
import statistics
import sys
import time

ARMS = ("off", "off8", "auto", "auto8", "patched")
LIVE = "bga: bst-patch: jobserver live"
_BUILD = re.compile(r"^mixed-(\S+) wall ([\d.]+)s .*? cpu ([\d.]+)s ")
_TICK = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100


def stat_cpu(text):
    """`(comm, start_ticks, cpu_ticks)` from one /proc/<pid>/stat; comm may hold spaces and parentheses."""
    head, _, tail = text.rpartition(")")
    f = tail.split()
    return head.partition("(")[2], int(f[19]), int(f[11]) + int(f[12])


def account(seen, t0):
    """CPU seconds per command from `{(pid, start): (comm, first_cpu, last_cpu)}`; a process started before the
    sampler (start ticks below `t0`) counts only what it spent after its first sample."""
    by = {}
    for (_, start), (comm, first, last) in seen.items():
        by[comm] = by.get(comm, 0.0) + (last - (first if start < t0 else 0)) / _TICK
    return {k: round(v, 2) for k, v in by.items()}


def sample(path, period=0.2):
    seen, stop = {}, []
    signal.signal(signal.SIGTERM, lambda *_: stop.append(1))
    me = os.getpid()
    t0 = stat_cpu(pathlib.Path("/proc/self/stat").read_text())[1]
    while not stop:
        for pid in os.listdir("/proc"):
            if not pid.isdigit() or int(pid) == me:
                continue
            try:
                comm, start, cpu = stat_cpu(pathlib.Path(f"/proc/{pid}/stat").read_text())
            except (OSError, ValueError, IndexError):
                continue
            first = seen.get((pid, start), (comm, cpu, cpu))[1]
            seen[(pid, start)] = (comm, first, cpu)
        time.sleep(period)
    pathlib.Path(path).write_text(json.dumps(account(seen, t0), sort_keys=True))


def _median(values):
    values = [v for v in values if v is not None]
    return round(statistics.median(values), 2) if values else None


def read(out):
    out = pathlib.Path(out)
    builds, problems, seen = [], [], {}
    for line in (out / "builds.txt").read_text().splitlines():
        m = _BUILD.match(line)
        if not m or m.group(1) not in ARMS:
            continue
        arm = m.group(1)
        seen[arm] = seen.get(arm, 0) + 1
        i = seen[arm]
        report = out / f"mixed-{arm}-{i}.json"
        if not report.exists():
            problems.append(f"mixed-{arm}-{i}: no capture")
            continue
        cost = json.loads(report.read_text()).get("binary_cost") or {}
        elements = {e: (c.get("measured_cpu_us") or 0) / 1e6 for e, c in cost.items() if c.get("available")}
        if unmeasured := sorted(e for e, c in cost.items() if not c.get("available")):
            problems.append(f"mixed-{arm}-{i}: no measured CPU for {', '.join(unmeasured)}, so outside would hold it")
        binaries = {}
        for c in cost.values():
            for b in c.get("by_cpu") or []:
                binaries[b["binary"]] = binaries.get(b["binary"], 0.0) + (b.get("cpu_us") or 0) / 1e6
        log = out / f"mixed-{arm}-{i}.log"
        if arm == "patched" and LIVE not in (log.read_text(errors="replace") if log.exists() else ""):
            problems.append(f"mixed-{arm}-{i}: no `{LIVE}` line, so the arm ran stock bst")
        procs = out / f"mixed-{arm}-{i}.procs.json"
        host, traced = float(m.group(3)), sum(elements.values())
        builds.append(
            {
                "arm": arm,
                "wall_s": float(m.group(2)),
                "host_s": host,
                "traced_s": round(traced, 2),
                "outside_s": round(host - traced, 2),
                "elements": elements,
                "binaries": binaries,
                "procs": json.loads(procs.read_text()) if procs.exists() else {},
            }
        )
    return {"rows": _rows(builds), "problems": problems}


def _rows(builds):
    rows = []
    for a in ARMS:
        got = [b for b in builds if b["arm"] == a]
        if not got:
            continue
        row = {"arm": a, "n": len(got)} | {
            k: _median([b[k] for b in got]) for k in ("wall_s", "host_s", "traced_s", "outside_s")
        }
        for key in ("elements", "binaries", "procs"):
            names = sorted({n for b in got for n in b[key]})
            row[key] = {n: _median([b[key].get(n, 0.0) for b in got]) for n in names}
        rows.append(row)
    return rows


def _top(d, k=6):
    return ",".join(f"{n}:{v:.1f}" for n, v in sorted(d.items(), key=lambda kv: -kv[1])[:k])


def render(reading):
    rows = reading["rows"]
    out = [
        f"{'arm':<8} {'n':>1} {'wall s':>7} {'host s':>7} {'traced':>7} {'outside':>8}  top traced binaries | top sampled commands"
    ]
    for r in rows:
        out.append(
            f"{r['arm']:<8} {r['n']:>1} {r['wall_s']:>7} {r['host_s']:>7} {r['traced_s']:>7} {r['outside_s']:>8}"
            f"  {_top(r['binaries'])} | {_top(r['procs'])}"
        )
        out.append(
            f"::notice title=patchedcpu {r['arm']}::host {r['host_s']}s traced {r['traced_s']}s outside {r['outside_s']}s"
            f" wall {r['wall_s']}s | bin {_top(r['binaries'], 4)} | proc {_top(r['procs'], 5)}"
        )
    base = next((r for r in rows if r["arm"] == "off"), None)
    for r in rows:
        if base is None or r is base:
            continue
        for key in ("elements", "binaries", "procs"):
            names = set(base[key]) | set(r[key])
            delta = {n: (r[key].get(n) or 0) - (base[key].get(n) or 0) for n in names}
            top = sorted(delta.items(), key=lambda kv: -abs(kv[1]))[:8]
            line = ",".join(f"{n.replace('.bst', '')}:{v:+.1f}" for n, v in top)
            out.append(f"{r['arm']} - off by {key}: {line}")
            if key != "elements":
                out.append(f"::notice title=patchedcpu {r['arm']}-off {key}::{line}")
    out.extend(f"NOT A READING: {p}" for p in reading["problems"])
    return "\n".join(out)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) == 2 and argv[0] == "sample":
        sample(argv[1])
        return 0
    if len(argv) != 2 or argv[0] != "read":
        print("usage: python3 -m tools.patched_cpu sample FILE | read OUT", file=sys.stderr)
        return 2
    reading = read(argv[1])
    print(render(reading))
    (pathlib.Path(argv[1]) / "patchedcpu.json").write_text(json.dumps(reading, indent=1, sort_keys=True))
    return 1 if reading["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
