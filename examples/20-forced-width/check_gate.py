#!/usr/bin/env python3
"""UX-1858: what the jobserver's gate bought, read as the jobs' own peak; cores busy is reported beside it.

    check_gate.py ARMS_DIR [--gated ARM] [--ungated ARM] [--repeats N]   arms.sh's `on-N/` and `off-N/` captures
    check_gate.py --fingerprint                                          this host's nproc, CPU model, kernel (JSON)

Per repeat, from each arm's own files: the most `burn` processes alive at once per element (the hook's START/END in
`trace.log`, never Plane 1's `peak_concurrency`) and `jobserver_pool` in `plane2.json` (never an argument): the
ceiling, the seed and `pool_max`. An element escapes when its ungated peak is above the ceiling; gated, it holds when
its peak is at most max(seed, pool_max) + 1, the tokens the pool held plus make's implicit slot. Cores-busy p95 and
max, the control ticks whose `busy_cores` exceeded the capacity and the PSI max are printed, never gated: a pool held
at its seed keeps the cores as busy as the escape does.
Exit 0: every repeat has an escaping element and each one's gated peak is within the bound. Exit 1 names the
repeat, element and peak. Exit 2 (no contrast): fewer than `--repeats` pairs, fewer than MIN_SAMPLES host samples in
an arm, no element escaping ungated (named, with its make version), elements or pools differing or unlabelled, a pool
value unread, or arms from different hosts.
"""

import gzip
import json
import math
import os
import re
import sys

MIN_SAMPLES = 20
MIN_REPEATS = 3
#: the element name the hook writes when no `BST_TRACE_ELEMENT` was set: a job we cannot place.
UNLABELLED = "unknown"
_FIELD = re.compile(r"\b(pid|ts|element|start|argv)=(\S+)")
_HEX = re.compile(r"\\x([0-9a-f]{2})")
_MAKE = re.compile(r"GNU Make (\d+(?:\.\d+)*)")


def _lines(path):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8", errors="replace") as handle:
        yield from handle


def _words(cmd, framed):
    words = cmd.split(" ")
    return [_HEX.sub(lambda m: chr(int(m.group(1), 16)), word) for word in words] if framed else cmd.split()


def read_trace(path):
    """`(jobs, versions, last)`: `{element: [(start, end|None)]}` of `sh -c <loop> burn <name>` jobs, the make
    version each element noted in a `burn-version` word, and the log's last timestamp.

    A job is keyed `(pid, start)`: a reused pid is another job, and an END read before its START closes it."""
    jobs, versions, open_, ended, last = {}, {}, {}, {}, 0.0
    for line in _lines(path):
        if line[:6] not in ("START ", "END pi") or not line.endswith("\n"):
            continue
        head, _, cmd = line.rstrip("\n").partition(" cmd=")
        fields = dict(_FIELD.findall(head))
        try:
            ts, key = float(fields["ts"]), (fields.get("pid"), fields.get("start"))
        except (KeyError, ValueError):
            continue
        last = max(last, ts)
        if line[0] == "E":
            if key in open_:
                element, index = open_.pop(key)
                jobs[element][index] = (jobs[element][index][0], ts)
            else:
                ended[key] = ts
            continue
        words = _words(cmd, fields.get("argv") in ("whole", "cut"))
        element = fields.get("element", UNLABELLED)
        if len(words) >= 4 and words[1] == "-c" and words[3] == "burn" and key not in open_:
            jobs.setdefault(element, []).append((ts, ended.pop(key, None)))
            if key not in ended and jobs[element][-1][1] is None:
                open_[key] = (element, len(jobs[element]) - 1)
        elif len(words) >= 5 and words[1] == "-c" and words[3] == "burn-version":
            found = _MAKE.search(words[4])
            versions[element] = found.group(1) if found else words[4]
    return jobs, versions, last


def peaks(jobs, last):
    """`{element: most jobs alive at once}`; a job with no END is alive to the log's last line."""
    out = {}
    for element, spans in jobs.items():
        edges = sorted(
            [(start, 1) for start, _ in spans] + [(last if end is None else end, -1) for _, end in spans],
            key=lambda edge: (edge[0], edge[1]),
        )  # an END before a START at one instant
        alive = top = 0
        for _, step in edges:
            alive += step
            top = max(top, alive)
        out[element] = top
    return out


def _jsonl(path):
    rows = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue  # a truncated last line
    return rows


def p95(values):
    """Nearest rank: the smallest value with at least 95% of the series at or under it."""
    ranked = sorted(values)
    return ranked[max(0, math.ceil(0.95 * len(ranked)) - 1)] if ranked else None


def fingerprint():
    model = ""
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as handle:
            for line in handle:
                key, _, value = line.partition(":")
                if key.strip() in ("model name", "Model") and value.strip():
                    model = value.strip()
                    break
                if key.strip() == "CPU part" and not model:
                    model = "arm part " + value.strip()
    except OSError:
        pass
    return {"nproc": len(os.sched_getaffinity(0)), "cpu_model": model or None, "kernel": os.uname().release}


def read_arm(path):
    """One capture's readings, or `{"refusal": why}` when a file the reading stands on is absent."""
    files = {
        name: os.path.join(path, name)
        for name in (
            "trace.log",
            "plane2.json",
            "plane2.json.jobserver_ledger.jsonl",
            "host-samples.jsonl",
            "host.json",
        )
    }
    missing = [name for name, file in files.items() if not os.path.exists(file)]
    if missing:
        return {"refusal": f"{path}: no {', '.join(missing)}"}
    with open(files["plane2.json"], encoding="utf-8") as handle:
        report = json.load(handle)
    with open(files["host.json"], encoding="utf-8") as handle:
        host = json.load(handle)
    pool = report.get("jobserver_pool") or {}
    named = {key: pool.get(key) for key in ("ceiling", "seed", "pool_max")}
    if not all(isinstance(value, int) and not isinstance(value, bool) for value in named.values()):
        return {"refusal": f"{path}: jobserver_pool names no integer ceiling, seed and pool_max: {named}"}
    capacity = pool.get("capacity")
    jobs, versions, last = read_trace(files["trace.log"])
    burn = [span for spans in jobs.values() for span in spans]
    if not burn:
        return {"refusal": f"{path}: no burn job in trace.log"}
    window = (min(start for start, _ in burn), max(last if end is None else end for _, end in burn))
    header, samples = {}, []
    for row in _jsonl(files["host-samples.jsonl"]):
        if row.get("schema"):
            header = row
        elif row.get("cpu_busy_cores") is not None and window[0] <= row.get("t", -1) <= window[1]:
            samples.append(row)
    anchor = (header.get("wall_at_start"), header.get("monotonic_at_start"))
    if None in anchor:
        return {"refusal": f"{path}: host-samples.jsonl has no wall/monotonic anchor to read the ledger against"}
    ticks = [
        row
        for row in _jsonl(files["plane2.json.jobserver_ledger.jsonl"])
        if "action" in row and "t_us" in row and window[0] <= row["t_us"] / 1e6 - anchor[0] + anchor[1] <= window[1]
    ]
    psi = [row["psi_some10"] for row in ticks if row.get("psi_some10") is not None]
    busy = [row["cpu_busy_cores"] for row in samples]
    return {
        "path": path,
        "ceiling": named["ceiling"],
        "seed": named["seed"],
        "pool_max": named["pool_max"],
        "bound": max(named["seed"], named["pool_max"]) + 1,
        "capacity": capacity,
        "peaks": peaks(jobs, last),
        "versions": versions,
        "samples": len(samples),
        "p95": p95(busy),
        "max": max(busy, default=None),
        "busy_over": sum(
            isinstance(capacity, int) and row.get("busy_cores") is not None and row["busy_cores"] > capacity
            for row in ticks
        ),
        "ticks": len(ticks),
        "psi": max(psi) if psi else "absent",
        "host": (
            host.get("nproc"),
            host.get("cpu_model"),
            host.get("kernel"),
            max((s.get("cores") or 0 for s in samples), default=0),
        ),
    }


def _arms(root, name):
    """`[(repeat, readings)]` for `root/<name>-N`, in repeat order."""
    found = []
    for entry in sorted(os.listdir(root)):
        number = entry[len(name) + 1 :] if entry.startswith(name + "-") else ""
        if number.isdigit():
            found.append((int(number), read_arm(os.path.join(root, entry))))
    return sorted(found, key=lambda pair: pair[0])


def _escaping(arm):
    return sorted(element for element, peak in arm["peaks"].items() if peak > arm["ceiling"])


def _refusals(pairs, ungated, gated, repeats):
    """What leaves the arms without a contrast; every reason, not the first."""
    out = [arm["refusal"] for _, arm in ungated + gated if "refusal" in arm]
    if out:
        return out
    if not pairs:
        return ["no repeat has both a gated and an ungated arm"]
    if min(len(ungated), len(gated), len(pairs)) < repeats:
        return [f"{len(ungated)} ungated and {len(gated)} gated arms, {len(pairs)} paired: {repeats} repeats wanted"]
    for number, (u, g) in pairs:
        if len({u["host"], g["host"]}) > 1:
            out.append(f"repeat {number}: arms from different hosts {u['host']} and {g['host']}")
        if (u["ceiling"], u["capacity"]) != (g["ceiling"], g["capacity"]):
            out.append(
                f"repeat {number}: pools differ, ungated {(u['ceiling'], u['capacity'])} gated {(g['ceiling'], g['capacity'])}"
            )
        if set(u["peaks"]) != set(g["peaks"]) or UNLABELLED in u["peaks"] or UNLABELLED in g["peaks"]:
            out.append(
                f"repeat {number}: elements differ or are unlabelled, ungated {sorted(u['peaks'])} gated {sorted(g['peaks'])}"
            )
        for label, arm in (("ungated", u), ("gated", g)):
            if arm["samples"] < MIN_SAMPLES:
                out.append(f"repeat {number}: {label} has {arm['samples']} host samples, under {MIN_SAMPLES}")
        if not _escaping(u):
            left = [(e, u["versions"].get(e)) for e in sorted(u["peaks"])]
            out.append(
                f"repeat {number}: no element escapes ungated (ceiling {u['ceiling']}, peaks {u['peaks']}, make {left})"
            )
    return out


def _failures(pairs):
    out = []
    for number, (u, g) in pairs:
        for element in _escaping(u):
            if g["peaks"][element] > g["bound"]:
                out.append(
                    f"repeat {number}: {element} peak {g['peaks'][element]} over max(seed, pool_max) + 1 = {g['bound']}"
                )
    return out


def _num(value):
    return "-" if value is None else f"{value:.2f}"


def _share(arm):
    return (
        f"{arm['busy_over']}/{arm['ticks']} ({100 * arm['busy_over'] / arm['ticks']:.0f}%)" if arm["ticks"] else "0/0"
    )


def _report(pairs):
    lines = []
    for number, (u, g) in pairs:
        left = sorted(e for e in u["peaks"] if e not in _escaping(u))
        lines.append(
            f"repeat {number}: ceiling {u['ceiling']}, gated bound {g['bound']} (seed {g['seed']}, pool_max {g['pool_max']}) "
            f"host {u['host'][0]} cpus; job peak ungated {u['peaks']} gated {g['peaks']}; cores busy p95 "
            f"{_num(u['p95'])} -> {_num(g['p95'])} max {_num(u['max'])} -> {_num(g['max'])}; "
            f"over capacity {_share(u)} -> {_share(g)}; psi max {u['psi']} -> {g['psi']}"
            + (f"; left out, peak within the ceiling: {[(e, u['versions'].get(e)) for e in left]}" if left else "")
        )
    return lines


def check(root, gated_name="on", ungated_name="off", repeats=MIN_REPEATS):
    """`(exit code, lines)` for the arms under `root`."""
    ungated, gated = _arms(root, ungated_name), _arms(root, gated_name)
    by_gated = dict(gated)
    pairs = [(n, (u, by_gated[n])) for n, u in ungated if n in by_gated]
    lines = _report([p for p in pairs if "refusal" not in p[1][0] and "refusal" not in p[1][1]])
    refused = _refusals(pairs, ungated, gated, repeats)
    if refused:
        return 2, lines + ["no contrast: " + "; ".join(refused)]
    failed = _failures(pairs)
    if failed:
        return 1, lines + ["FAIL gate: " + "; ".join(failed)]
    return 0, lines + [
        f"OK gate: {len(pairs)} repeats, every escaping element's gated peak within max(seed, pool_max) + 1 on each"
    ]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["--fingerprint"]:
        print(json.dumps(fingerprint(), sort_keys=True))
        return 0
    names = {"--gated": "on", "--ungated": "off", "--repeats": MIN_REPEATS}
    rest = []
    while argv:
        arg = argv.pop(0)
        if arg in names and argv:
            names[arg] = argv.pop(0)
        else:
            rest.append(arg)
    if len(rest) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    code, lines = check(rest[0], names["--gated"], names["--ungated"], int(names["--repeats"]))
    print("\n".join(lines), flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
