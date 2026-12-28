#!/usr/bin/env python3
"""UX-1132: each new shape's designed property, read off its capture.

    two-giants   PLANE2 TRACE A B    both wider than one job, BUILD spans overlap
    wide-chain   PLANE2 E1 E2 ...    every chain element wider than one job
    memory-giant PLANE2 E FLOOR_MB   the element's peak RSS per job >= FLOOR_MB
    late-peak    TRACE_LOG E K       what ends after E's last cc1 peaks >= K x its largest cc1
    killed-bst   TRACE_LOG LEDGER    UX-2220: cc1s at once <= the ceiling, none ending after bst's refund
    farm-loans   LEDGER ACTIONS N WIDTH ARM  UX-2278: every loan closed, > 2 x WIDTH and <= N in use, none the farm never
                 ran, and at most 2 x WIDTH compilers on this host (ARM: farm.py's own line)

Prints one line (the step's `::notice::`) and exits 1 when the property
does not hold. A committed module, not a `run:` one-liner (`UX-354`).
"""

import gzip
import json
import os
import sys
import time


def _plane2(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _width(report, element):
    rows = [r for r in report.get("per_element_parallelism") or [] if r.get("element") == element]
    return rows[0].get("peak_work_concurrency") if rows else None


def _build_span(trace_path, element):
    """`(start_us, end_us)` of the element's BUILD task in Plane 1."""
    with open(trace_path, encoding="utf-8") as handle:
        spans = json.load(handle).get("spans") or []
    for span in spans:
        uid, kind = (span.get("task_key") or "").split("|")[:2]
        if kind == "BUILD" and (uid == element or uid.endswith(":" + element)):
            return span["ts_us"], span["ts_us"] + span["dur_us"]
    return None


def two_giants(plane2, trace, first, second):
    report = _plane2(plane2)
    widths = {e: _width(report, e) for e in (first, second)}
    spans = {e: _build_span(trace, e) for e in (first, second)}
    overlap_s = None
    if all(spans.values()):
        overlap_s = (min(spans[first][1], spans[second][1]) - max(spans[first][0], spans[second][0])) / 1e6
    ok = all((w or 0) > 1 for w in widths.values()) and overlap_s is not None and overlap_s > 0
    line = " ".join(f"{e}:width={w}" for e, w in widths.items()) + f" overlap={overlap_s}s"
    return ok, line


def wide_chain(plane2, *elements):
    report = _plane2(plane2)
    widths = {e: _width(report, e) for e in elements}
    ok = bool(widths) and all((w or 0) > 1 for w in widths.values())
    return ok, " ".join(f"{e}:width={w}" for e, w in widths.items())


def memory_giant(plane2, element, floor_mb):
    report = _plane2(plane2)
    entry = ((report.get("peak_memory") or {}).get("per_element") or {}).get(element) or {}
    peak_kb = entry.get("peak_rss_kb")
    memory = (report.get("jobserver_pool") or {}).get("memory") or {}
    peak_mb = None if peak_kb is None else round(peak_kb / 1024)
    ok = peak_mb is not None and peak_mb >= float(floor_mb)
    line = (
        f"{element}:peak_rss_per_job={peak_mb}MB floor={floor_mb}MB width={_width(report, element)} "
        f"psi_memory_withdraws={memory.get('psi_memory_withdraws')} psi_memory={memory.get('psi_memory_present')}"
    )
    return ok, line


def _ends(trace_log, element):
    """`(ts, maxrss_kb, binary)` per hook END line of `element` (UX-1284)."""
    opener = gzip.open if trace_log.endswith(".gz") else open
    rows = []
    with opener(trace_log, "rt", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if not line.startswith("END "):
                continue
            head, _, cmd = line.rstrip("\n").partition(" cmd=")
            fields = dict(token.split("=", 1) for token in head.split(" ")[1:] if "=" in token)
            if fields.get("element") != element or "maxrss_kb" not in fields:
                continue
            rows.append((float(fields["ts"]), int(fields["maxrss_kb"]), os.path.basename(cmd.split(" ", 1)[0])))
    return rows


def late_peak(trace_log, element, k):
    rows = _ends(trace_log, element)
    compiles = [r for r in rows if r[2] in ("cc1", "cc1plus")]
    last_cc1 = max((r[0] for r in compiles), default=None)
    late = [r for r in rows if last_cc1 is not None and r[0] > last_cc1]
    cc1_kb = max((r[1] for r in compiles), default=0)
    peak = max(late, key=lambda r: r[1], default=(0, 0, "-"))
    ok = cc1_kb > 0 and peak[1] >= float(k) * cc1_kb
    ratio = round(peak[1] / cc1_kb, 2) if cc1_kb else None
    line = f"{element}:cc1_peak={cc1_kb // 1024}MB late_peak={peak[1] // 1024}MB({peak[2]}) ratio={ratio} k={k}"
    return ok, line


def _cc1_spans(trace_log, wall):
    """`(start, end)` on the wall clock per cc1 with both lines, and `{(inv, pid): start}` of those with no END (a TERM)."""
    spans, started = [], {}
    with open(trace_log, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            word, _, rest = line.partition(" ")
            head, _, cmd = rest.rstrip("\n").partition(" cmd=")
            if word not in ("START", "END") or os.path.basename(cmd.split(" ", 1)[0]) not in ("cc1", "cc1plus"):
                continue
            fields = dict(token.split("=", 1) for token in head.split(" ") if "=" in token)
            key = (fields.get("inv"), fields["pid"])  # a pid is per sandbox namespace; the invocation tells them apart
            if word == "START":
                started[key] = float(fields["ts"]) + wall
            elif key in started:
                spans.append((started.pop(key), float(fields["ts"]) + wall))
    return spans, started


def killed_bst(trace_log, ledger, wall=None):
    wall = time.time() - time.monotonic() if wall is None else float(wall)  # the hook's ts is CLOCK_MONOTONIC
    spans, silent = _cc1_spans(trace_log, wall)
    with open(ledger, encoding="utf-8") as handle:
        rows = [json.loads(row) for row in handle if row.strip()]
    ceiling = [row for row in rows if row.get("event") == "final"][-1].get("ceiling")
    refunds = [row["t"] for row in rows if row.get("event") == "leaked" and row.get("tool") == "bst-scheduler"]
    starts = [start for start, _ in spans] + list(silent.values())  # no END: running to the end, as far as known
    events = sorted([(start, 1) for start in starts] + [(end, -1) for _, end in spans])
    running = top = 0
    for _, step in events:
        running += step
        top = max(top, running)
    last = max([end for _, end in spans] + list(silent.values()), default=None)  # an unfinished cc1 ran at its START
    gap = None if not refunds or last is None else min(refunds) - last
    ok = bool(spans) and ceiling is not None and top <= ceiling and (gap is None or gap >= 0)
    shown = None if gap is None else round(gap, 2)  # rounded for the line only, never for the verdict
    line = f"cc1s {len(spans)} (no END {len(silent)}) most_overlapping={top} ceiling={ceiling} refund_after_last_cc1={shown}s"
    return ok, line


#: the lender reads its two clocks apart, so a hand-back can read this much late
_HANDOVER_S = 0.05


def farm_loans(ledger, actions, n, width, arm):
    with open(ledger, encoding="utf-8") as handle:
        rows = [json.loads(row) for row in handle if row.strip()]
    with open(actions, encoding="utf-8") as handle:
        ran = handle.read().split()  # the farm's runner's own file, one word an action: `run` or `failed`
    with open(arm, encoding="utf-8") as handle:
        here = json.JSONDecoder().raw_decode(handle.read().partition(" ")[2])[0].get("compilers here", 0)
    lent = {row["loan"]: row["t"] for row in rows if row.get("event") == "lent"}
    closed = [row for row in rows if row.get("event") in ("returned", "forgiven")]
    paired = sorted(row["loan"] for row in closed) == sorted(lent)
    events = []
    for row in closed:
        if row["loan"] in lent:  # in use from the loan to the client's hand-back, not to the row that paid it
            end = row["t"] - row.get("waited_s", 0.0) - _HANDOVER_S
            events += [(lent[row["loan"]], 1), (end, -1)]
    running = top = 0
    for _, step in sorted(events):
        running += step
        top = max(top, running)
    final = ([row for row in rows if row.get("event") == "final"] or [{}])[-1]
    home = final.get("balanced") is True and final.get("loans") == 0 and final.get("extra") == 0
    here_most = 2 * int(width)  # an arm that lends nothing keeps under it: the pool, and each make's own job
    ok = home and paired and here_most < top <= int(n) and len(lent) <= len(ran) and 0 < here <= here_most
    ok = ok and "failed" in ran
    shown = " ".join(f"{key}={final.get(key)}" for key in ("balanced", "loans", "extra"))
    line = (
        f"lent={len(lent)} closed={len(closed)} paired={paired} actions={len(ran)} failed={ran.count('failed')} "
        f"most_in_use={top} compilers_here={here} width={width} n={n} final: {shown}"
    )
    return ok, line


CHECKS = {
    "two-giants": two_giants,
    "wide-chain": wide_chain,
    "memory-giant": memory_giant,
    "late-peak": late_peak,
    "killed-bst": killed_bst,
    "farm-loans": farm_loans,
}


def main(argv):
    if len(argv) < 3 or argv[1] not in CHECKS:
        print(__doc__, file=sys.stderr)
        return 2
    ok, line = CHECKS[argv[1]](*argv[2:])
    print(("OK " if ok else "FAIL ") + argv[1] + ": " + line)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
