"""What the small tier takes on one records commit, by where RECORD_FLOOR_S stands, and how much of it is new files.

git fetch origin records && python3 docs/audits/data/round-378/tier_lines.py RECORDS_SHA SINCE
"""

import json
import pathlib
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[4]
sys.path[:0] = [str(REPO), str(REPO / "tests")]
import tiers


def git(*args):
    return subprocess.run(["git", *args], cwd=REPO, check=True, capture_output=True, text=True).stdout


seconds = json.loads(git("show", f"{sys.argv[1]}:tests/ci_reference.json"))["files"]
added = {*git("log", f"--since={sys.argv[2]}", "--diff-filter=A", "--name-only", "--format=", "--", "tests").split()}
print("line     small tier    from new files    files it takes out")
for tiers.RECORD_FLOOR_S in (5.0, 2.0, 1.0):
    unlisted = {n: s for n, s in seconds.items() if tiers.tier_of(n, {}) == "small" and (REPO / n).is_file()}
    small = {n: s for n, s in unlisted.items() if tiers.tier_of(n, seconds) == "small"}
    new = sum(s for n, s in small.items() if n in added)
    out = len(unlisted) - len(small)
    print(f"{tiers.RECORD_FLOOR_S:g} s      {sum(small.values()):3.0f} s         {new:2.0f} s              {out}")
