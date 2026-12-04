#!/usr/bin/env python3
"""UX-1523: what the audit did to two wrapper holders in one real bwrap sandbox.

Reads the capture's jobserver ledger and invocation record. A refund is owned
once and only by a dead holder: exactly one `leaked` row, naming the holder
that never released, none for the one that released after the audit had looked
at it for 3 intervals, and a final row that balances. Every wrapper row must
carry a pid namespace other than this process's, or the join it checks is vacuous.
A killed holder that acquired no token is owed nothing: the example's failure, not the audit's.
"""

import json
import os
import sys

#: `tools.jobserver.controller.JOBSERVER_AUDIT_INTERVAL_S`, held equal by the unit guard.
AUDIT_INTERVAL_S = 1.0
LIVE_INTERVALS = 3


def _key(row):
    return (row.get("pid"), str(row.get("inv") or ""), str(row.get("pidns") or ""))


def _holders(rows, runner_pidns, invocations):
    """`(acquires, released, problems)`: the wrapper's acquire rows, the keys with a release row."""
    acquires = [row for row in rows if row.get("event") == "acquire" and row.get("pid") is not None]
    released = {_key(row): row for row in rows if row.get("event") == "release"}
    problems = []
    if len(acquires) != 2:
        problems.append(f"expected 2 wrapper acquire rows, saw {len(acquires)}")
    for row in acquires:
        if not row.get("pidns") or row["pidns"] == runner_pidns:
            problems.append(f"pid {row['pid']} has pidns {row.get('pidns')!r}, the runner's own: the join is vacuous")
        if str(row.get("inv") or "") not in invocations:
            problems.append(f"pid {row['pid']} names invocation {row.get('inv')!r}, no sandbox the capture recorded")
    return acquires, released, problems


def _verdict(rows, acquires, released):
    """What the audit did, against the holders `_holders` found."""
    live = [row for row in acquires if _key(row) in released]
    dead = [row for row in acquires if _key(row) not in released]
    if len(live) != 1 or len(dead) != 1:
        return [f"expected one holder released and one never, saw {len(live)} and {len(dead)}"]
    problems = []
    kept = released[_key(live[0])]
    if kept["t"] - live[0]["t"] < LIVE_INTERVALS * AUDIT_INTERVAL_S:
        problems.append(
            f"the live holder was held {kept['t'] - live[0]['t']:.1f}s, under {LIVE_INTERVALS} audit intervals"
        )
    leaked = [row for row in rows if row.get("event") == "leaked"]
    if not dead[0].get("tokens"):
        problems.append(
            f"the killed holder {_key(dead[0])} acquired no token: no refund was owed, so the example set up no leak"
        )
    elif [_key(row) for row in leaked] != [_key(dead[0])]:
        problems.append(f"expected one leaked row for {_key(dead[0])}, saw {[_key(row) for row in leaked]}")
    elif leaked[0]["t"] >= kept["t"]:
        problems.append("the refund came after the live holder released: no audit saw both alive at once")
    elif leaked[0].get("tokens") != dead[0].get("tokens"):
        problems.append(f"refunded {leaked[0].get('tokens')} of the {dead[0].get('tokens')} the dead holder held")
    finals = [row for row in rows if row.get("event") == "final"]
    final = finals[-1] if finals else {}
    if final.get("balanced") is not True or final.get("outstanding") != 0:
        problems.append(f"final row must balance with nothing outstanding: {json.dumps(final, sort_keys=True)}")
    return problems


def check(rows, invocations, runner_pidns):
    """The problems with this ledger; `[]` reads as the audit having done what a refund owes."""
    acquires, released, problems = _holders(rows, runner_pidns, invocations)
    return problems or _verdict(rows, acquires, released)


def summary(rows, runner_pidns):
    acquires = [row for row in rows if row.get("event") == "acquire" and row.get("pid") is not None]
    leaked = [row for row in rows if row.get("event") == "leaked"]
    finals = [row for row in rows if row.get("event") == "final"]
    return (
        f"wrapper rows {len(acquires)} in pidns {sorted({row.get('pidns') for row in acquires})} (runner {runner_pidns}); "
        f"leaked {[(row.get('pid'), row.get('tokens')) for row in leaked]}; "
        f"final balanced={finals[-1].get('balanced') if finals else None}"
    )


_FINAL_FIELDS = ("source", "pool", "vault", "lent", "debt", "holders", "outstanding", "surplus", "refills", "unknown")


def details(rows):
    """What a failure needs to name its path: every non-tick row, then the pool controller's ticks counted by action."""
    ticks = [row for row in rows if "action" in row]
    start = min([row["t_us"] / 1e6 for row in ticks if "t_us" in row] + [row["t"] for row in rows if "t" in row] or [0])
    lines = []
    for row in rows:
        if "action" in row:
            continue
        line = (
            f"  t+{row.get('t', start) - start:.2f}s {row.get('event')} pid={row.get('pid')} tokens={row.get('tokens')}"
        )
        line += f" inv={row.get('inv')}" if row.get("inv") else ""
        if row.get("event") == "final":
            line += " " + json.dumps({key: row.get(key) for key in _FINAL_FIELDS}, sort_keys=True)
        lines.append(line)
    actions = {}
    for row in ticks:
        key = row["action"] if row["action"] in ("hold", "add") else f"{row['action']} ({row.get('reason')})"
        actions[key] = actions.get(key, 0) + 1
    lines.append(f"  pool ticks: {json.dumps(actions, sort_keys=True)}")
    return lines


def _jsonl(path):
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    rows = _jsonl(argv[0])
    invocations = {str(row.get("invocation_id")) for row in _jsonl(argv[1])}
    runner = os.readlink("/proc/self/ns/pid")
    print(summary(rows, runner), flush=True)
    problems = check(rows, invocations, runner)
    if problems:
        print("UX-1523: " + "; ".join(problems), flush=True)
        print("\n".join(details(rows)), flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
