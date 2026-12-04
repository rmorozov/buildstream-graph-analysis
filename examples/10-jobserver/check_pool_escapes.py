#!/usr/bin/env python3
"""UX-1542: the pool-escape step's own check.

`escapes.bst` captured under `--jobserver auto --jobserver-subpool off` names `escape-argv.bst` at width 8
and `escape-makefile.bst` at an unknown width; 10's own auto capture names neither plain make
(`mod-a.bst`, `mod-b.bst`); `bga analyze` publishes `pool-escape` over both escape elements. Under the
default subpool (UX-1543) the argv `-j8` is relayed inside the pool, and only the Makefile's width escapes.

Usage: check_pool_escapes.py <plane2-escapes.json> <plane2-auto.json> <analyze-escapes.json> <plane2-relayed.json>
"""

import json
import sys

WANT = {"escape-argv.bst": [8], "escape-makefile.bst": [None]}
PLAIN = ("mod-a.bst", "mod-b.bst")


def _escapes(path):
    with open(path, encoding="utf-8") as handle:
        escapes = json.load(handle).get("jobserver_escapes")
    if not isinstance(escapes, dict):
        sys.exit(f"{path}: jobserver_escapes is {escapes!r} - no START carried jsauth=, nothing was read")
    return escapes


def _named(escapes, element):
    return [row for name, rows in escapes.items() if name.endswith(element) for row in rows]


def main(argv):
    escapes_path, auto_path, analyze_path, relayed_path = argv[1:5]
    escapes, auto, relayed = _escapes(escapes_path), _escapes(auto_path), _escapes(relayed_path)
    failures = []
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
