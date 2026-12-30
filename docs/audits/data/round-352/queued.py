"""Each element that the comment names by the clock: had it work to do and no CPU for it? (UX-4301)

    queued.py BUNDLES VERDICTS      VERDICTS is what `verdicts.py` printed

build, slowed or normal, element, x its usual time, wall s, CPU s, seconds its processes stood ready for a CPU for each second they had one,
elements built beside it on average.
"""

import re
import sys
from pathlib import Path

import verdicts


def reading(build, uid):
    spans = [(s["task_key"].split("|")[0], s["ts_us"], s["ts_us"] + s["dur_us"]) for s in build.spans]
    own = [(start, end) for name, start, end in spans if name == uid]
    beside = sum(max(0, min(b, d) - max(a, c)) for a, b in own for name, c, d in spans if name != uid)
    wall = sum(end - start for start, end in own)
    took = verdicts.inside(build.path, "capture/plane2.json")["cpu_time"]["per_element"][uid]
    return [
        round(wall / 1e6),
        round(took["cpu_us"] / 1e6),
        f"{took['runq_us'] / took['cpu_us']:.2f}",
        f"{beside / wall:.1f}",
    ]


def main(bundles, printed):
    rows = [line.split("\t") for line in Path(printed).read_text().splitlines()]
    builds = {(b.round, b.name): b for n in {int(r[0]) for r in rows} for b in verdicts.read(Path(bundles), n)}
    for row in rows:
        for said in row[13].split(" / "):
            for name, ratio in re.findall(r"([^\s,]+) (x[\d.]+)", said) if said.startswith("clock") else ():
                build = builds[int(row[0]), row[1]]
                uid = next(u for s in build.spans if (u := s["task_key"].split("|")[0]).endswith(f"/{name}.bst"))
                print(row[1], row[2], name, ratio, *reading(build, uid), sep="\t")


if __name__ == "__main__":
    main(*sys.argv[1:])
