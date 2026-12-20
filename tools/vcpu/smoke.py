#!/usr/bin/env python3
"""UX-2286: the scenario lab on one small topology, on a host with real bst - CI's smoke.

    python3 -m tools.vcpu.smoke --source examples/05-cmake-cpp-toolchain/files/toolchain --work DIR [--bst bst]

Stages the model toolchain (with the pinned ninja) under DIR once, generates a two-element chain, runs the lab at
N 4 and 13 on arms off and auto (seed 1), then the cost table without acct. Prints one `::notice::` line: each
checker's reading per N and arm, the runs refused, and the cost table's `unattributed` count. Exit 1 when any checker
reads `fail`; a refused or unjudged run is printed, never a pass and never a red. No wall time is read.
"""

import argparse
import hashlib
import json
import os
import pathlib
import sys

from tools.vcpu import checks, costs, lab, stage, topology

PARAMS = {"family": "chain", "depth": 2, "units": "4", "unit_s": "0.5,0.1"}
CORES, ARMS = [4, 13], ["off", "auto"]


def notice(doc: dict) -> tuple:
    """(the notice line, failed): readings per N:arm and checker, refusals, unattributed records."""
    failed, parts = False, []
    for key, row in doc.get("verdicts", {}).items():
        cells = [f"{c} {r['reading']}" for c, r in row.items() if isinstance(r, dict) and "reading" in r]
        failed |= any(r.get("failed", 0) for r in row.values() if isinstance(r, dict))
        parts.append(f"{key}: " + "; ".join(cells))
    refused = [r["id"] for r in doc["runs"] if r.get("verdict") == "refused"]
    lost = sum(
        r["tool_costs"]["unattributed"]["count"] for r in doc["runs"] if "unattributed" in r.get("tool_costs", {})
    )
    parts += [f"refused {len(refused)} of {len(doc['runs'])}: {refused}", f"unattributed {lost}"]
    return "::notice title=UX-2286 lab smoke::" + " | ".join(parts), failed


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tools.vcpu.smoke", description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--source", required=True, help="examples/05's staged toolchain")
    ap.add_argument("--work", required=True)
    ap.add_argument("--bst", default="bst")
    a = ap.parse_args(argv)
    work = pathlib.Path(a.work)
    tc = work / "tc"
    if not tc.exists():
        work.mkdir(parents=True, exist_ok=True)
        stage.clone(a.source, str(tc))
        stage.stage_ninja(str(tc))
        stage.stage(str(tc))
    manifest = (tc / stage.MANIFEST).read_bytes()
    topo = topology.build(PARAMS, 1, hashlib.sha256(manifest).hexdigest())
    root = topology.write(topo, work / "topos", str(tc))
    specs = lab.expand(topo, CORES, ARMS, [1], 1)
    lab.drive(costs.AccountedLab(str(root), str(work / "out"), bst=a.bst), specs)
    out = work / "out" / topo["name"]
    costs.annotate(out)
    doc = json.loads((out / "lab.json").read_text(encoding="utf-8"))
    print(checks.render(doc))
    line, failed = notice(doc)
    print(line, flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONPATH", str(lab.REPO))
    sys.exit(main())
