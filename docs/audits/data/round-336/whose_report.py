"""UX-1680: every published freedesktop-sdk capture's run against every one's Plane 2 report.

usage: python3 whose_report.py DIR   (from the repository's root, DIR filled by fetch_captures.sh)
"""

import collections
import os
import sys

sys.path.insert(0, os.getcwd())
from bga import plane2

root = sys.argv[1]
dirs = [os.path.join(root, name) for name in sorted(os.listdir(root))]
own = collections.Counter("used" if plane2.published_report(d + "/run")[1] is None else "not used" for d in dirs)
built = [plane2._build_seconds(d + "/run") for d in dirs]
reports = [plane2.read_report(d + "/native-report.json") for d in dirs]
other = collections.Counter(
    "used" if plane2._another_run(report, run) is None else "refused"
    for i, run in enumerate(built)
    for j, report in enumerate(reports)
    if i != j
)
print(f"{len(dirs)} captures; own report {dict(own)}; another run's report {dict(other)}")
