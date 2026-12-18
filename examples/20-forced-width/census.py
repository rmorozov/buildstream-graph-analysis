#!/usr/bin/env python3
"""UX-1858: the pools a build minted, by class, gate off beside gate on - the residue the gate leaves, priced.

    census.py OFF_REPORT ON_REPORT      two `native-report.json`s of one ref (real-project-capture.yml, `gate` off, then on)

A class is `(reason, minter program, width)`, the width numeric, unlimited or unknown (`jobserver_escapes` in the
report). Each cell is the pools' count and the CPU-seconds of their descendants; a row whose CPU was not measured
for every descendant (`descendant_cpu_us` None, or `descendant_cpu_measured` short of `descendants`) is counted as partial and left out of the sum. Exit 2 when either report read no
escapes or has no `cache_key_set`, or the two differ (two refs are not a before and after).
"""

import json
import os
import sys

NOT_PRICED = "not priced: threads inside one process (lld, ThinLTO) mint no pool, so no row names them"


def _class(row):
    argv = str(row.get("cmd") or "").split()
    program = "unread" if row.get("argv") == "unread" or not argv else os.path.basename(argv[0])
    width = row.get("width")
    kind = "numeric" if isinstance(width, int) else "unlimited" if width == "unlimited" else "unknown"
    return (str(row.get("reason")), program, kind)


def classes(escapes):
    """`{class: {"pools": n, "cpu_us": priced sum, "partial": rows left out}}`."""
    out = {}
    for rows in (escapes or {}).values():
        for row in rows:
            cell = out.setdefault(_class(row), {"pools": 0, "cpu_us": 0, "partial": 0})
            cell["pools"] += 1
            if row.get("descendant_cpu_us") is None or row.get("descendant_cpu_measured") != row.get("descendants"):
                cell["partial"] += 1
            else:
                cell["cpu_us"] += row["descendant_cpu_us"]
    return out


def _cell(cell):
    if not cell:
        return "0 pools, 0.0 CPU-s"
    partial = f" ({cell['partial']} partial, left out)" if cell["partial"] else ""
    return f"{cell['pools']} pools, {cell['cpu_us'] / 1e6:.1f} CPU-s{partial}"


def _total(table):
    return {key: sum(cell[key] for cell in table.values()) for key in ("pools", "cpu_us", "partial")}


def census(off, on):
    """`(exit code, lines)` for two reports."""
    refusals = [
        f"{name} report read no escapes (no START carried jsauth=)"
        for name, report in (("gate off", off), ("gate on", on))
        if not isinstance(report.get("jobserver_escapes"), dict)
    ]
    shas = [(report.get("cache_key_set") or {}).get("sha256") for report in (off, on)]
    if not (shas[0] and shas[1]):
        refusals.append("no ref to compare: a report has no cache_key_set sha256")
    elif shas[0] != shas[1]:
        refusals.append(
            f"the cache key sets differ ({shas[0][:12]} and {shas[1][:12]}): two refs, not a before and after"
        )
    if refusals:
        return 2, ["no census: " + "; ".join(refusals)]
    table_off, table_on = classes(off["jobserver_escapes"]), classes(on["jobserver_escapes"])
    lines = [f"{'reason':<26} {'minter':<14} {'width':<10} gate off -> gate on"]
    for key in sorted(set(table_off) | set(table_on)):
        lines.append(
            f"{key[0]:<26} {key[1]:<14} {key[2]:<10} {_cell(table_off.get(key))} -> {_cell(table_on.get(key))}"
        )
    lines.append(f"{'total':<52} {_cell(_total(table_off))} -> {_cell(_total(table_on))}")
    lines.append(f"residue (gate on, priced): {_cell(_total(table_on))}")
    lines.append(NOT_PRICED)
    return 0, lines


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    reports = []
    for path in argv:
        with open(path, encoding="utf-8") as handle:
            reports.append(json.load(handle))
    code, lines = census(*reports)
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
