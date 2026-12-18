#!/usr/bin/env python3
"""UX-1542: the pool-escape step's own check.

Gate off (`BST_TRACE_JSGATE=off`), `escapes.bst` captured under `--jobserver auto --jobserver-subpool off` names
`escape-argv.bst` at width 8 and `escape-makefile.bst` at an unknown width; 10's own auto capture names neither plain
make (`mod-a.bst`, `mod-b.bst`); `bga analyze` publishes `pool-escape` over both escape elements. Gate off under the
default subpool (UX-1543) the argv `-j8` is relayed inside the pool, and only the Makefile's width escapes. Gate on
(UX-1856), the gate feeds both makes from the pool: neither is named.

Usage: check_pool_escapes.py <plane2-escapes.json> <plane2-auto.json> <analyze-escapes.json> <plane2-relayed.json>
       <plane2-gated.json>
"""

import json
import sys

WANT = {"escape-argv.bst": [8], "escape-makefile.bst": [None]}
PLAIN = ("mod-a.bst", "mod-b.bst")


def _load(path):
    with open(path, encoding="utf-8") as handle:
        report = json.load(handle)
    if not isinstance(report.get("jobserver_escapes"), dict):
        sys.exit(f"{path}: jobserver_escapes is {report.get('jobserver_escapes')!r} - no START carried jsauth=")
    return report


def _gate(report):
    return (report.get("jobserver_gate") or {}).get("gate")


def _named(escapes, element):
    return [row for name, rows in escapes.items() if name.endswith(element) for row in rows]


def main(argv):
    escapes_path, auto_path, analyze_path, relayed_path, gated_path = argv[1:6]
    reports = {path: _load(path) for path in (escapes_path, auto_path, relayed_path, gated_path)}
    escapes, auto, relayed, gated = (reports[p]["jobserver_escapes"] for p in reports)
    failures = []
    for path in (escapes_path, relayed_path):
        if _gate(reports[path]) == "staged":
            failures.append(f"{path}: the gate was staged in a gate-off capture")
    if _gate(reports[gated_path]) != "staged":
        failures.append(f"{gated_path}: gate {_gate(reports[gated_path])!r}, want 'staged'")
    for element in WANT:
        if _named(gated, element):
            failures.append(f"{element}: gated, named {_named(gated, element)}, want none")
    for element, want in (("escape-argv.bst", False), ("escape-makefile.bst", True)):
        if bool(_named(relayed, element)) != want:
            failures.append(f"{element}: under the default subpool named {_named(relayed, element)}, want named={want}")
    for element, widths in WANT.items():
        got = sorted({row["width"] for row in _named(escapes, element)}, key=str)
        print(f"{element}: widths {got}")
        if got != widths:
            failures.append(f"{element}: widths {got}, want {widths}")
    for element in PLAIN:
        if _named(auto, element):
            failures.append(f"{element}: a plain make named a pool escape: {_named(auto, element)}")
    print(f"auto capture escapes: {json.dumps(auto, sort_keys=True)[:400]}")
    with open(analyze_path, encoding="utf-8") as handle:
        found = [f for f in json.load(handle).get("findings", []) if f.get("id") == "pool-escape"]
    named = [element for f in found for element in f.get("elements", [])]
    if not all(any(name.endswith(element) for name in named) for element in WANT):
        failures.append(f"pool-escape finding names {named}, want both of {sorted(WANT)}")
    for failure in failures:
        print(f"check_pool_escapes: {failure}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
