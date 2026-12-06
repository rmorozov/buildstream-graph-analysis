#!/usr/bin/env python3
"""UX-1970: recc's action-cache counters, read out of `bst artifact log giant.bst`.

    check_recc.py cold LOG [NEIGHBOUR_LOG]   hits 0, misses == units
    check_recc.py warm LOG COLD_LOG          hits == the cold misses, misses 0

`giant.bst` ends by printing recc's statsd file, one block per invocation, so
the log carries `recc.action_cache_hit:1|c` or `..._miss:1|c` per compile. The
units are the log's own `Building C object` lines. Exit 1 on any disagreement.
"""

import re
import sys

COUNTER = re.compile(r"^recc\.action_cache_(hit|miss):(\d+)\|c$", re.M)
UNIT = re.compile(r"Building C object ")


def counts(text: str) -> dict:
    """`hits`, `misses` (sums of the counters) and `units` (compiles the build printed)."""
    out = {"hit": 0, "miss": 0}
    for kind, value in COUNTER.findall(text):
        out[kind] += int(value)
    return {"hits": out["hit"], "misses": out["miss"], "units": len(UNIT.findall(text))}


def check_cold(text: str, neighbour: str = None) -> list:
    """The disagreements of a cold build's log, empty when it reads as one."""
    got = counts(text)
    bad = []
    if got["units"] == 0:
        bad.append("the log names no compiled unit")
    if got["hits"] != 0:
        bad.append(f"cold hits {got['hits']}, want 0")
    if got["misses"] != got["units"]:
        bad.append(f"cold misses {got['misses']}, want {got['units']} (one per unit)")
    if neighbour is not None and COUNTER.search(neighbour):
        bad.append("the neighbour's log carries recc counters")
    return bad


def check_warm(text: str, cold_text: str) -> list:
    """The disagreements of a warm build's log against the cold one's."""
    got, cold = counts(text), counts(cold_text)
    bad = []
    if cold["misses"] == 0:
        bad.append("the cold log has no misses to be hit")
    if got["hits"] != cold["misses"]:
        bad.append(f"warm hits {got['hits']}, want the cold misses {cold['misses']}")
    if got["misses"] != 0:
        bad.append(f"warm misses {got['misses']}, want 0")
    return bad


def _read(path: str) -> str:
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) < 2 or argv[0] not in ("cold", "warm"):
        print(__doc__, file=sys.stderr)
        return 2
    mode, text = argv[0], _read(argv[1])
    if mode == "cold":
        bad = check_cold(text, _read(argv[2]) if len(argv) > 2 else None)
    else:
        if len(argv) < 3:
            print(__doc__, file=sys.stderr)
            return 2
        bad = check_warm(text, _read(argv[2]))
    got = counts(text)
    print(f"{mode}: hits={got['hits']} misses={got['misses']} units={got['units']}")
    for line in bad:
        print(f"FAIL {line}", file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
