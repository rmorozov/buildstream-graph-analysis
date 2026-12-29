"""Each built element against its own earlier times, not the build's total against other totals (UX-4143).

    by_element.py OUT

OUT is what `rehearsal.py unpack` wrote. A machine's speed is the median ratio of its elements to the usual time, over the history alone.
One line for each review: elements built (2 s or longer), those with a history, speed ratio, build work over what the history predicts, the furthest element.
"""

import json
import statistics
import sys
from pathlib import Path

SERIES = json.loads((Path(__file__).resolve().parent / "series.json").read_text())


def times(run):
    out = {}
    for span in json.loads((run / "trace.json").read_text())["spans"]:
        element, _, kind, _ = span["task_key"].rsplit("|", 3)
        if kind == "BUILD" and span["status"] == "SUCCESS":
            out[element] = out.get(element, 0) + span["dur_us"] / 1e6
    return {element: s for element, s in out.items() if s >= 2}


def usual(history):
    """The usual time of each element at speed 1, fitted with each run's speed until neither moves."""
    speed = dict.fromkeys(history, 1.0)
    for _ in range(20):
        seen = {}
        for name, own in history.items():
            for element, s in own.items():
                seen.setdefault(element, []).append(s / speed[name])
        middle = {element: statistics.median(all_s) for element, all_s in seen.items()}
        for name, own in history.items():
            shared = [s / middle[element] for element, s in own.items() if len(seen[element]) > 1]
            speed[name] = statistics.median(shared) if shared else speed[name]
    return middle


def main(out):
    runs = {
        wave: {j["name"]: Path(out) / j["name"] / "run" for j in SERIES[wave]}
        for wave in SERIES
        if wave in ("history", "reviews")
    }
    done = [j["name"] for j in SERIES["history"] if not j.get("fault")]
    middle = usual({name: times(runs["history"][name]) for name in done})
    for name, run in runs["reviews"].items():
        if not run.is_dir():
            continue
        built = times(run)
        known = {element: s for element, s in built.items() if element in middle}
        if len(known) < 3:
            print(name, len(built), len(known), "not judged", sep="\t")
            continue
        host = statistics.median(s / middle[element] for element, s in known.items())
        over = {element: s - host * middle[element] for element, s in known.items()}
        worst = max(over, key=over.get)
        ratio = sum(known.values()) / sum(host * middle[element] for element in known)
        print(name, len(built), len(known), f"{host:.2f}", f"{ratio:.3f}", f"{worst} {over[worst]:+.0f} s", sep="\t")


main(sys.argv[1])
