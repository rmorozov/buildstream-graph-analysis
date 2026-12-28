"""How much of the ceiling at the build tools' users is left once outputs were compared.

    python3 docs/design/graph-narrowing/cutoff_share.py CHECKOUT SINCE FILE BASELINE CANDIDATE [FILE BASELINE CANDIDATE ...]

FILE is what each pair of runs moved. An element counts as seen when a pair re-keyed it through its dependencies
alone, and as held when its output came out identical; an output that was not read is neither. An unseen element is
drawn at the rate of its kind, or of all seen where fewer than FEW of its kind were. Two readings: every element that
moved once always moves, and an element moves only for commits that touch the FILE it moved for.
"""

import json
import random
import subprocess
import sys
from collections import Counter

from cutoff_at_tools import churn, replayer, today, users  # prints the two ceilings

from bga.move_replay import Replayer, State

DRAWS = 40
FEW = 3
kinds = churn.replay.project.elements
users = sorted(users)


def spared(names, within=replayer):
    return within.saved(within.read(State()), State(stable=frozenset(names)))["builds"]


def pairs():
    """`{file: {element: held}}`, each pair as `bga cutoff` reads it."""
    found: dict = {}
    unread = set()
    for file, baseline, candidate in zip(sys.argv[3::3], sys.argv[4::3], sys.argv[5::3]):
        read = subprocess.run(
            ["bga", "cutoff", baseline, candidate, "-f", "json"], check=True, capture_output=True, text=True
        )
        rows = found.setdefault(file, {})
        for row in json.loads(read.stdout)["cutoff"]["elements"]:
            if row["element"] not in users:
                continue
            if row["verdict"] == "unknown":
                unread.add(row["element"])
            elif row["cause"] == "dependency":
                rows[row["element"]] = rows.get(row["element"], True) and row["verdict"] == "identical"
    print(f"re-keyed but not read, left out: {len(unread)} {sorted(unread)}")
    return found


def pooled(parts):
    seen: dict = {}
    for rows in parts:
        for name, held in rows.items():
            seen[name] = seen.get(name, True) and held
    return seen


def draw(seen):
    """One guess at which users hold."""
    rates = {}
    for kind in {kinds[n] for n in users}:
        alike = [held for name, held in seen.items() if kinds[name] == kind]
        alike = alike if len(alike) >= FEW else list(seen.values())
        rates[kind] = sum(alike) / len(alike)
    return [n for n in users if (seen[n] if n in seen else random.random() < rates[kinds[n]])]


def told(what, builds):
    low, middle, high = builds[1], builds[len(builds) // 2], builds[-2]
    print(f"{what} {middle / today.builds:.1%} ({low / today.builds:.1%} to {high / today.builds:.1%}, {DRAWS} draws)")


by_file = pairs()
seen = pooled(by_file.values())
print(f"{len(seen)} of {len(users)} users seen, {sum(seen.values())} held; moved: {[n for n in seen if not seen[n]]}")
for what, names in (("all users:", users), ("seen:", seen), ("held:", [n for n in seen if seen[n]])):
    print(f"  {what:10} {dict(Counter(kinds[n] for n in names).most_common())}")
print(
    f"the seen that held, alone: {spared([n for n in seen if seen[n]]) / today.builds:.1%} of {spared(seen) / today.builds:.1%}"
)
random.seed(1)
told("a mover always moves:              ", sorted(spared(draw(seen)) for _ in range(DRAWS)))

parts, left = [], list(churn.judged)
for file, rows in by_file.items():
    parts.append((rows, [c for c in left if file in c[1]]))
    left = [c for c in left if file not in c[1]]
# A library's update stands for every commit no pair moved the file of.
library = pooled(
    rows for file, rows in by_file.items() if file.startswith("elements/components/") and "/_private/" not in file
)
parts.append((library, left))
windows = [(rows, Replayer(churn.replay, commits, {}, 0, 0.0)) for rows, commits in parts]
told("a mover moves for its own update:  ", sorted(sum(spared(draw(r), w) for r, w in windows) for _ in range(DRAWS)))
