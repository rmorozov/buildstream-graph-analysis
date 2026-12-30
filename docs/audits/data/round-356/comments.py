"""What the comment of each judged build of rounds 344, 348 and 352 says, by the kit's own command (UX-4280, UX-4301, UX-4380, UX-4381).

comments.py BUNDLES      BUNDLES as `../round-352/verdicts.py` takes it; PYTHONPATH picks the `bga`; 1 min on four cores
"""

import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "round-352"))
import verdicts

#: What each planted slowdown runs: a loop of `sha256sum`, or a flag of the compiler.
PLANTED = {"slow": {"sha256sum"}, "flags": {"cc1", "cc1plus"}}


def read(build, past):
    code, text = verdicts.judge(build, past)
    normal, by_cpu = not build.slowed, "the CPU time that those" in text
    kind = f"{'normal' if normal else 'slowed'} {build.type}s"
    apart = "built different elements, and" in text or "did not build the same elements" in text
    said = Counter({f"{kind}: judged": 1, f"{kind}: exit {code}": 1})
    said[f"{kind}: judged by CPU time, says there is no Plane 2 capture"] = by_cpu and "No Plane 2 capture" in text
    said[f"{kind}: lists as moved what the baseline did not build"] = apart and "moved onto the path" in text
    clock = "By the clock alone" in text
    said[f"{kind}: names an element by the clock"] = clock
    if build.slowed in ("wait", "serial"):
        said["a wait or a lost -j: builds"], said["a wait or a lost -j: named by the clock"] = 1, clock
    told = re.search(r"^What used the added CPU time: (.*)$", text, re.M)
    named = len(re.findall(r"^(?:Slower|Much more CPU time).*$", text, re.M)) and min(
        3, len(re.findall(r"\(x[\d.]+\)|s or less", re.search(r"^(?:Slower|Much more CPU time)(.*)$", text, re.M)[1]))
    )
    said[f"{kind}: elements named by CPU time"] = named
    for one in re.findall(r"in `[^`]+` [^`]*`([^`]+)`", told[1]) if told else ():
        said[f"{kind}: elements whose program is said"] += 1
        said[f"{kind}: and it is the planted one"] += one in PLANTED.get(build.slowed, ())
    said[f"{kind}: names one that usually took 2 s or less"] = "usually 2 s or less" in text
    return +said


def main(bundles):
    builds = {n: verdicts.read(Path(bundles), n) for n in (344, 348, 352)}
    early = [b for n in (344, 348) for b in builds[n] if not b.slowed and not b.probe]
    todo = []
    for number, read_in in builds.items():
        past = early if number == 352 else [b for b in read_in if b.wave == "history"]
        todo += [(b, [o for o in past if o.type == b.type]) for b in read_in if b.wave == "reviews" and not b.probe]
    with ThreadPoolExecutor(4) as pool:
        total = sum(pool.map(lambda ask: read(*ask), todo), Counter())
    for said, n in sorted(total.items()):
        print(f"{n:4}  {said}")


if __name__ == "__main__":
    main(*sys.argv[1:])
