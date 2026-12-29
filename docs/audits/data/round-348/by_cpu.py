"""The element rule of UX-4143 fed with wall seconds, as it is, and with CPU seconds (UX-4221). `python3 by_cpu.py`, 2 s.

For each class of both series: the history, each build judged by the others; then the builds judged by that history.
Last, a build's machine speed over the median of its CPU model's: what is left to see when every element is slower.
"""

import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3]))
from bga import by_element

BUILDS = json.loads((HERE / "element_times.json").read_text())


def times(build, column):
    return {uid: int(took[column] * 1e6) for uid, took in build["run"].items() if took[column] is not None}


def ratio(build, past, column):
    return by_element.judge(times(build, column), [times(other, column) for other in past])["ratio"]


def said(pairs):
    return " ".join(
        f"{name + ' ' if name else ''}{x:.3f}" for name, x in sorted((p for p in pairs if p[1]), key=lambda p: p[1])
    )


for series, kind in ((1, "review"), (2, "review"), (2, "night")):
    ours = [b for b in BUILDS if (b["series"], b["type"]) == (series, kind)]
    past, judged = ([b for b in ours if (b["wave"] == "history") is old] for old in (True, False))
    for column, label in enumerate(("wall", "CPU")):
        print(f"\nseries {series}, {kind}, {label}")
        print("  history ", said([("", ratio(b, [o for o in past if o is not b], column)) for b in past]))
        print("  unslowed", said([("", ratio(b, past, column)) for b in judged if not b["slowed"]]))
        print("  slowed  ", said([(b["name"], ratio(b, past, column)) for b in judged if b["slowed"]]))

print("\nmachine speed over the median of its CPU model, models with 3 or more history builds")
for series in (1, 2):
    past, judged = (
        [b for b in BUILDS if b["series"] == series and (b["wave"] == "history") is old] for old in (True, False)
    )
    for column, label in enumerate(("wall", "CPU")):
        history = [times(b, column) for b in past]
        speeds = {}
        for build, speed in zip(past, by_element.usual([by_element._long(own) for own in history])[1]):
            speeds.setdefault(build["model"], []).append(speed)
        speeds = {model: found for model, found in speeds.items() if len(found) >= 3}
        own = [x / statistics.median(found) for found in speeds.values() for x in found]
        print(f"series {series} {label}\n  history ", " ".join(f"{x:.2f}" for x in sorted(own)))
        for slowed in (False, True):
            here = [b for b in judged if bool(b["slowed"]) is slowed and b["model"] in speeds]
            found = [(b, by_element.judge(times(b, column), history)["host_ratio"]) for b in here]
            shown = sorted((x / statistics.median(speeds[b["model"]]), b["name"]) for b, x in found if x)
            print(
                "  slowed  " if slowed else "  unslowed",
                " ".join(f"{name} {x:.2f}" if slowed else f"{x:.2f}" for x, name in shown),
            )
