"""Where `bga compare --elements-from-class` puts its limit, and what fewer builds cost (UX-4143). `python3 limit.py`, 40 s.

`element_times.json` holds each finished build of round 344: seconds x 10^6 per element of 2 s or more, the history and the reviews.
The limit is read off the history alone, each build judged by the others; the reviews are printed after it.
"""

import json
import random
import sys
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3]))
from bga import by_element  # noqa: E402

DATA = json.loads((HERE / "element_times.json").read_text())
PAST, REVIEWS = DATA["history"], DATA["reviews"]
NORMAL = [name for name in REVIEWS if "slow" not in name]
SLOWED = [name for name in REVIEWS if name.endswith(("slow50", "slow100"))]


def over(judged):
    judged = list(judged)
    return sum(map(by_element.failed, judged)) / len(judged)


def ratio(own, others):
    return by_element.judge(own, others)["ratio"]


def without(name, among=PAST):
    return [times for other, times in among.items() if other != name]


print("history, each judged by the other 14:", *sorted(f"{ratio(own, without(n)):.3f}" for n, own in PAST.items()))
for name, own in REVIEWS.items():
    found = by_element.judge(own, list(PAST.values()))
    said = found["withheld"] or f"x{found['ratio']:.2f} {'FAIL' if by_element.failed(found) else 'pass'}"
    print(f"{name:22} {found['judged_n']:3} of {found['built_n']:3}  {said}")

print("\nbuilds   history over    normal reviews over    slowed by 50% or more over   (150 draws)")
rnd = random.Random(2)
with mock.patch.object(by_element, "MIN_BUILDS", 1):
    for size in (3, 5, 10, 14):
        rows = [[], [], []]
        for _ in range(150):
            drawn = rnd.sample(sorted(PAST), size)
            past = [PAST[name] for name in drawn]
            rows[0] += [by_element.judge(PAST[name], past) for name in PAST if name not in drawn]
            rows[1] += [by_element.judge(REVIEWS[name], past) for name in NORMAL]
            rows[2] += [by_element.judge(REVIEWS[name], past) for name in SLOWED]
        print(f"{size:6}   {over(rows[0]):12.1%}   {over(rows[1]):20.1%}   {over(rows[2]):27.1%}")

named = [any(r["stands_out"] for r in by_element.judge(PAST[n], without(n))["elements"]) for n in PAST]
print(f"\nan element stands out in {sum(named)} of {len(PAST)} history builds", end=", ")
found = [by_element.judge(REVIEWS[n], list(PAST.values())) for n in NORMAL]
print(f"{sum(any(r['stands_out'] for r in one['elements']) for one in found)} of {len(NORMAL)} normal reviews")
planted = caught = 0
for name in NORMAL:
    for uid, us in REVIEWS[name].items():
        judged = by_element.judge({**REVIEWS[name], uid: us * 2}, list(PAST.values()))
        planted += 1
        caught += any(row["element_uid"] == uid and row["stands_out"] for row in judged["elements"])
print(f"one element planted at twice its time stands out in {caught} of {planted} cases")
twice = [by_element.judge({u: us * 2 for u, us in REVIEWS[n].items()}, list(PAST.values())) for n in NORMAL]
print(f"every element at twice its time fails {sum(map(by_element.failed, twice))} of {len(NORMAL)}")
