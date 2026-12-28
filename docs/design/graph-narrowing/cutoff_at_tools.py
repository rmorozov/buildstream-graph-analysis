"""Where a build tool's cutoff would have to sit: at the tools, or at what build-depends on them.

    python3 docs/design/graph-narrowing/cutoff_at_tools.py CHECKOUT SINCE
"""

import re
import sys

from bga.churn import history
from bga.move_replay import Replayer, State

TOOL = re.compile(
    r"(^|/)(buildsystem-|buildsystem-python-)?(python3|pkg-config|rsync|cmake|meson|git-minimal|bpftool)"
    r"(-stage1|-minimal|-build)?\.bst$"
)

churn = history(sys.argv[1], sys.argv[2])
replayer = Replayer(churn.replay, churn.judged, {}, 0, 0.0)
today = replayer.read(State())
tools = {row["name"] for row in churn.document["elements"] if TOOL.search(row["name"])}
users = {pair[1] for pair, halves in replayer.halves.items() if halves[0] and pair[0] in tools}
for what, names in (("tools", tools), ("what build-depends on one", users)):
    saved = replayer.saved(today, State(stable=frozenset(names)))["builds"]
    print(f"{len(names):4} {what}: {saved:,} of {today.builds:,} builds ({saved / today.builds:.1%})")
