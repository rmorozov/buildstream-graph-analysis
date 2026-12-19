"""UX-2216/UX-2215: read `graviton_arms.sh patched`'s three arms on two examples, and each build's slot seconds outside its sandbox.

Per example and arm, the medians over repeats: the giant's peak work width, cores busy (host busy CPU over wall),
the wall, and the share of builder-slot seconds outside `Running commands` - a build job's span (`START` to the
`SUCCESS` of its log line) less its `Running commands` span, both read from bst's `%{wallclock-us}` stamp. The
slot is reserved before the job's first message and released after its last, so the share is a lower bound.
A build whose log carries no stamp, or a `patched` arm whose stderr lacks the patch's live line, is refused.

    python3 -m tools.patched_arms OUT
"""

import json
import pathlib
import re
import statistics
import sys

ARMS = ("off", "auto", "patched")
EXAMPLES = ("giant", "mixed")
_BUILD = re.compile(r"^(\S+) wall ([\d.]+)s .*? cpu ([\d.]+)s .*?giant-peak (\S+)")
_LINE = re.compile(
    r"^\S+ \[(\d\d):(\d\d):(\d\d)\.(\d{6})\]\[[^\]]*\]\[[^\]]*\]\[\s*build:(\S+?)\s*\] (START|SUCCESS|FAILURE)\s+(.*)$"
)
LIVE = "bga: bst-patch: jobserver live"


def _clock(m):
    return int(m[0]) * 3600 + int(m[1]) * 60 + int(m[2]) + int(m[3]) / 1e6


def held(log_text):
    """Per element `(slot_s, sandbox_s)`, and the stamped line count; a clock that runs back past noon wrapped midnight."""
    open_, spans, last, day, stamped = {}, {}, None, 0.0, 0
    for line in log_text.splitlines():
        m = _LINE.match(line)
        if not m:
            continue
        stamped += 1
        t = _clock(m.groups()[:4]) + day
        if last is not None and t < last - 43200:
            day += 86400
            t += 86400
        last = t
        element, action, message = m.group(5), m.group(6), m.group(7).strip()
        kind = "sandbox" if message == "Running commands" else "slot" if message.endswith(".log") else None
        if kind is None:
            continue
        if action == "START":
            open_[(element, kind)] = t
        elif (element, kind) in open_:
            row = spans.setdefault(element, {"slot": 0.0, "sandbox": 0.0})
            row[kind] += t - open_.pop((element, kind))
    return {e: (r["slot"], r["sandbox"]) for e, r in spans.items()}, stamped


def read(out):
    out = pathlib.Path(out)
    problems, builds, seen = [], [], {}
    for line in (out / "builds.txt").read_text().splitlines():
        m = _BUILD.match(line)
        if not m:
            continue
        arm, wall, cpu, peak = m.group(1), float(m.group(2)), float(m.group(3)), m.group(4)
        seen[arm] = seen.get(arm, 0) + 1
        i = seen[arm]
        log = (out / f"{arm}-{i}.log").read_text(errors="replace") if (out / f"{arm}-{i}.log").exists() else ""
        spans, stamped = held(log)
        if not stamped:
            problems.append(f"{arm}-{i}: no build line carries bst's wallclock stamp")
        if arm.endswith("-patched") and LIVE not in log:
            problems.append(f"{arm}-{i}: no `{LIVE}` line, so the arm ran stock bst")
        slot = sum(s for s, _ in spans.values())
        sandbox = sum(b for _, b in spans.values())
        report = out / f"{arm}-{i}.json"
        r = json.loads(report.read_text()) if report.exists() else {}
        holds = ((r.get("jobserver_holds") or {}).get("by_tool") or {}).get("bst-scheduler") or {}
        builds.append(
            {
                "arm": arm,
                "repeat": i,
                "wall_s": wall,
                "cores_busy": round(cpu / wall, 2) if wall else None,
                "giant_peak": int(peak) if peak.isdigit() else None,
                "max_concurrency": r.get("max_concurrency"),
                "slot_s": round(slot, 3),
                "outside_s": round(slot - sandbox, 3),
                "outside_share": round((slot - sandbox) / slot, 4) if slot else None,
                "elements": len(spans),
                "scheduler_holds": holds.get("holds"),
                "conservation": (r.get("jobserver_pool") or {}).get("conservation"),
            }
        )
    return {"builds": builds, "rows": _rows(builds), "problems": problems}


def _median(values):
    values = [v for v in values if v is not None]
    return round(statistics.median(values), 4) if values else None


def _rows(builds):
    rows = []
    for e in EXAMPLES:
        for a in ARMS:
            got = [b for b in builds if b["arm"] == f"{e}-{a}"]
            if got:
                rows.append(
                    {"example": e, "arm": a, "n": len(got)}
                    | {
                        k: _median([b[k] for b in got])
                        for k in ("giant_peak", "cores_busy", "wall_s", "outside_share", "outside_s")
                    }
                )
    return rows


def render(reading):
    out = [f"{'example':<7} {'arm':<8} {'n':>1} {'peak':>5} {'busy':>5} {'wall s':>7} {'outside':>8} {'out s':>7}"]
    for r in reading["rows"]:
        share = "-" if r["outside_share"] is None else f"{r['outside_share'] * 100:.1f}%"
        out.append(
            f"{r['example']:<7} {r['arm']:<8} {r['n']:>1} {r['giant_peak'] or '?':>5} {r['cores_busy'] or '?':>5}"
            f" {r['wall_s'] or '?':>7} {share:>8} {r['outside_s'] if r['outside_s'] is not None else '?':>7}"
        )
        out_line = f"peak {r['giant_peak']} busy {r['cores_busy']} wall {r['wall_s']}s outside {share}"
        out.append(f"::notice title=patched {r['example']} {r['arm']}::{out_line}")
    out.extend(f"NOT A READING: {p}" for p in reading["problems"])
    return "\n".join(out)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: python3 -m tools.patched_arms OUT", file=sys.stderr)
        return 2
    reading = read(argv[0])
    print(render(reading))
    (pathlib.Path(argv[0]) / "patched.json").write_text(json.dumps(reading, indent=1, sort_keys=True))
    return 1 if reading["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
