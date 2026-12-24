"""How much of the ceiling at the build tools' users is left once outputs were compared.

    python3 docs/design/graph-narrowing/cutoff_share.py CHECKOUT SINCE BASELINE CANDIDATE [BASELINE CANDIDATE ...]

Each pair is two runs `bga cutoff` reads. An element counts as seen when a pair re-keyed it through its dependencies
alone, and as held when its output came out identical in every pair that did.
"""

import json
import random
import subprocess
import sys
from collections import Counter

from cutoff_at_tools import churn, replayer, today, users  # prints the two ceilings

from bga.move_replay import State

DRAWS = 40
kinds = churn.replay.project.elements
users = sorted(users)


def share(names):
    return replayer.saved(today, State(stable=frozenset(names)))["builds"] / today.builds


held: dict = {}
for baseline, candidate in zip(sys.argv[3::2], sys.argv[4::2]):
    read = subprocess.run(
        ["bga", "cutoff", baseline, candidate, "-f", "json"], check=True, capture_output=True, text=True
    )
    for row in json.loads(read.stdout)["cutoff"]["elements"]:
        if row["element"] in kinds and row["cause"] == "dependency":
            held[row["element"]] = held.get(row["element"], True) and row["verdict"] == "identical"
seen = {name: held[name] for name in users if name in held}
rate = sum(seen.values()) / len(seen)
print(f"{len(users)} users, {len(seen)} seen, {sum(seen.values())} held; moved: {[n for n in seen if not seen[n]]}")
print("kinds of all users:", dict(Counter(kinds[n] for n in users).most_common()))
print("kinds seen:        ", dict(Counter(kinds[n] for n in seen).most_common()))
print(f"ceiling, all users:              {share(users):.1%}")
print(f"the seen ones that held, alone:  {share([n for n in seen if seen[n]]):.1%} (of {share(seen):.1%})")
print(f"all but the seen that moved:     {share([n for n in users if seen.get(n, True)]):.1%}")
random.seed(1)
drawn = sorted(share([n for n in users if (seen[n] if n in seen else random.random() < rate)]) for _ in range(DRAWS))
print(f"unseen held at the seen rate:    {drawn[DRAWS // 2]:.1%} ({drawn[1]:.1%} to {drawn[-2]:.1%}, {DRAWS} draws)")
